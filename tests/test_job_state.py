import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from antigravity_mission_control import cli, jobs, jobstore

ROOT = Path(__file__).resolve().parents[1]


class ResultJudgementTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.prompt = self.root / "prompt.txt"
        self.prompt.write_text("plan a bounded change")
        settings = self.root / "settings.json"
        settings.write_text(json.dumps({"trustedWorkspaces": [str(self.workspace) + os.sep]}))
        self.env = {**os.environ, "AGY_MC_BIN": str(ROOT / "tests/fake_agy.py"),
                    "AGY_MC_STATE_ROOT": str(self.root / "state"),
                    "AGY_MC_JOB_ROOT": str(self.root / "state/jobs"),
                    "AGY_MC_SETTINGS_PATH": str(settings)}

    def call(self, *args, **fake):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts/agy_delegate.py"), *args],
            env={**self.env, **fake}, text=True, capture_output=True, timeout=40)

    def run_plan(self, *extra, **fake):
        return self.call("run", "--strategy", "A", "--role", "planner", "--model", "gemini-3.7-flash-high",
                         "--roster-approved", "--cwd", str(self.workspace), "--prompt-file", str(self.prompt),
                         "--mode", "plan", "--timeout-seconds", "30", *extra, **fake)

    def test_nonzero_exit_with_partial_response_fails_and_keeps_evidence(self):
        run = self.run_plan(FAKE_AGY_WARNING="1", FAKE_AGY_EXIT="7")
        self.assertEqual(run.returncode, 7, run.stderr)
        self.assertIn('"response"', run.stdout)
        self.assertNotIn("done_with_warnings", run.stderr)

    def test_error_status_without_response_or_error_field_fails(self):
        run = self.run_plan(FAKE_AGY_STATUS="ERROR", FAKE_AGY_RESPONSE="")
        self.assertNotEqual(run.returncode, 0, run.stderr)

    def test_unknown_provider_status_fails(self):
        run = self.run_plan(FAKE_AGY_STATUS="CANCELLED")
        self.assertNotEqual(run.returncode, 0, run.stderr)

    def test_error_status_with_response_and_clean_exit_is_a_warning(self):
        run = self.run_plan(FAKE_AGY_WARNING="1")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("done_with_warnings", run.stderr)

    def test_print_timeout_notice_is_a_failure(self):
        # Real AGY 1.2 exits 0 with SUCCESS and an empty response when its print timeout cuts the turn.
        run = self.run_plan(FAKE_AGY_RESPONSE="",
                            FAKE_AGY_STDERR="[agy] print timeout after 5s with turn in progress; returning partial output")
        self.assertEqual(run.returncode, 124, run.stderr)
        self.assertIn('"failure_kind": "timeout_while_working"', run.stderr)
        self.assertIn('"status": "recovering"', run.stderr)

    def test_print_timeout_is_recovered_by_a_no_tools_wrap_up_turn(self):
        run = self.run_plan(FAKE_AGY_RESPONSE="", FAKE_AGY_RESUME_RESPONSE="",
                            FAKE_AGY_STDERR="[agy] print timeout after 5s with turn in progress")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("recovered after timeout_while_working", run.stderr)
        self.assertIn("do not call any tools", jobs.parse_stream_result(run.stdout)["response"])

    def test_retryable_network_error_resumes_the_conversation_once(self):
        network = 'AGY_ERROR: {"short_error":"stream reading error: read: operation timed out","retryable":true}'
        run = self.run_plan(FAKE_AGY_EXIT="3", FAKE_AGY_STDERR=network, FAKE_AGY_RESUME_RESPONSE="")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("recovered after network_retryable", run.stderr)
        self.assertIn("transient network error", jobs.parse_stream_result(run.stdout)["response"])
        failed = self.run_plan(FAKE_AGY_EXIT="3", FAKE_AGY_STDERR=network)
        self.assertEqual(failed.returncode, 3, failed.stderr)
        self.assertIn('"failure_kind": "network_retryable"', failed.stderr)

    def test_background_result_records_the_failure_kind(self):
        started = self.run_plan("--background", FAKE_AGY_RESPONSE="",
                                FAKE_AGY_STDERR="[agy] print timeout after 5s with turn in progress")
        job_id = json.loads(started.stdout)["job_id"]
        waited = self.call("wait", job_id, "--timeout", "30s")
        result = json.loads(waited.stdout)
        self.assertEqual((result["status"], result["failure_kind"]), ("error", "timeout_while_working"))

    def test_dispatch_carries_the_working_note(self):
        run = self.run_plan()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("read large files by line range", jobs.parse_stream_result(run.stdout)["response"])

    def test_turn_limit_defaults_follow_the_role(self):
        self.assertIsNone(cli.build_parser().parse_args(
            ["run", "--strategy", "A", "--role", "planner", "--cwd", ".", "--prompt-file", "p"]).timeout_seconds)
        self.assertEqual((jobs.default_timeout("implementer"), jobs.default_timeout("reviewer")), (1800, 1200))

    def test_last_open_step_names_what_the_turn_was_stuck_on(self):
        stream = "\n".join(json.dumps(e) for e in (
            {"event": "step_update", "step_update": {"step_index": 1, "state": "DONE", "step_type": "tool",
                                                     "tool_name": "view_file"}},
            {"event": "step_update", "step_update": {"step_index": 2, "state": "ACTIVE", "step_type": "tool",
                                                     "tool_name": "run_command",
                                                     "tool_info": {"parameters": {"CommandLine": "git diff"}}}},
            {"event": "result", "result": {"status": "SUCCESS", "response": ""}},
        ))
        self.assertEqual(jobs.last_open_step(stream),
                         {"step": "run_command", "state": "ACTIVE", "parameters": {"CommandLine": "git diff"}})
        self.assertIsNone(jobs.last_open_step(stream.split("\n")[0]))

    def test_compact_stream_joins_steps_and_drops_tool_output(self):
        events = [
            {"event": "init", "conversation_id": "c"},
            {"event": "step_update", "step_update": {"step_index": 1, "state": "ACTIVE", "step_type": "tool",
                                                     "tool_info": {"parameters": {"Path": "a.md"}}}},
            {"event": "step_update", "step_update": {"step_index": 2, "state": "ACTIVE", "text_delta": "par"}},
            {"event": "step_update", "step_update": {"step_index": 1, "state": "DONE", "step_type": "tool",
                                                     "tool_info": {"output": "x" * 5000}}},
            {"event": "step_update", "step_update": {"step_index": 2, "state": "ACTIVE", "text_delta": "tial"}},
            {"event": "result", "result": {"status": "ERROR", "response": ""}},
        ]
        raw = "\n".join(json.dumps(e) for e in events)
        lean = jobs.compact_stream(raw)
        steps = [json.loads(line)["step_update"] for line in lean.splitlines() if "step_update" in line]
        self.assertEqual(steps[0], {"step_index": 1, "state": "DONE", "step_type": "tool",
                                    "tool_info": {"parameters": {"Path": "a.md"}, "output_chars": 5000}})
        self.assertEqual(steps[1]["text_delta"], "partial")
        self.assertEqual(jobs.parse_stream_result(lean), jobs.parse_stream_result(raw))
        answered = "\n".join(json.dumps(e) for e in events[:2] + [
            {"event": "step_update", "step_update": {"step_index": 3, "state": "DONE",
                                                     "step_type": "agent_response", "text_delta": "ok"}},
            {"event": "result", "result": {"status": "SUCCESS", "response": "ok"}}])
        self.assertNotIn("step_update", jobs.compact_stream(answered))
        self.assertEqual(jobs.last_open_step(lean), jobs.last_open_step(raw))

    def test_success_without_a_response_is_a_warning(self):
        run = self.run_plan(FAKE_AGY_RESPONSE="")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("empty response", run.stderr)

    def test_schema_run_with_a_non_json_response_is_a_warning(self):
        schema = self.root / "schema.json"
        schema.write_text('{"type": "object"}')
        run = self.run_plan("--json-schema", str(schema), FAKE_AGY_RESPONSE="I wrote a plan instead.")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("not a single JSON document", run.stderr)
        valid = self.run_plan("--json-schema", str(schema), FAKE_AGY_RESPONSE='{"answer": "OK"}')
        self.assertNotIn("done_with_warnings", valid.stderr)

    def test_plan_mode_run_that_changes_the_workspace_fails(self):
        subprocess.run(["git", "init", "-q"], cwd=self.workspace, check=True)
        run = self.run_plan(FAKE_AGY_EDIT="1")
        self.assertEqual(run.returncode, jobs.PLAN_MODE_CHANGED_EXIT, run.stderr)
        self.assertIn("worker-new.txt", run.stderr)
        for name in ("user.txt", "worker-new.txt"):  # start the background run from a clean tree again
            (self.workspace / name).unlink()
        started = self.run_plan("--background", FAKE_AGY_EDIT="1")
        job_id = json.loads(started.stdout)["job_id"]
        result = json.loads(self.call("wait", job_id, "--timeout", "20s").stdout)
        self.assertEqual((result["status"], result["exit_code"]), ("error", jobs.PLAN_MODE_CHANGED_EXIT))
        clean = self.run_plan()
        self.assertEqual(clean.returncode, 0, clean.stderr)

    def test_worker_prompt_carries_no_private_state_paths(self):
        # The fake AGY echoes the dispatched request back as its response.
        clean = self.run_plan()
        request = self.response(clean)
        self.assertNotIn("AMC workspace context", request)
        self.assertNotIn(str(self.root / "state"), request)

        subprocess.run(["git", "init", "-q"], cwd=self.workspace, check=True)
        (self.workspace / "user.txt").write_text("user work\n")
        dirty = self.response(self.run_plan())
        self.assertIn("user.txt", dirty)
        self.assertNotIn(str(self.root / "state"), dirty)
        self.assertNotIn("before.json", dirty)

    def response(self, run):
        self.assertEqual(run.returncode, 0, run.stderr)
        return jobs.parse_stream_result(run.stdout)["response"]

    def test_clean_run_saves_diagnostics_and_returns_one_answer(self):
        started = self.run_plan("--background", FAKE_AGY_RESPONSE="unique-response",
                                FAKE_AGY_STDERR="info-log" * 800, FAKE_AGY_LOG="provider-log")
        self.assertEqual(started.returncode, 0, started.stderr)
        job_id = json.loads(started.stdout)["job_id"]
        waited = self.call("wait", job_id, "--timeout", "20s")
        self.assertEqual(waited.returncode, 0, waited.stderr)
        self.assertEqual(waited.stdout.count("unique-response"), 1)
        self.assertNotIn("info-log", waited.stdout)
        result = json.loads(waited.stdout)
        self.assertEqual(result["payload"]["response"], "unique-response")
        self.assertEqual(result["acceptance"], "not_evaluated")
        self.assertEqual(result, json.loads(self.call("result", job_id).stdout))
        directory = Path(result["evidence_path"])
        for name, value in (("stderr.log", "info-log" * 800), ("agy.log", "provider-log"),
                            ("stream.jsonl", "unique-response")):
            path = directory / name
            self.assertIn(value, path.read_text())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_warning_keeps_diagnostics(self):
        run = self.run_plan(FAKE_AGY_STDERR="check this detail", FAKE_AGY_WARNING="1")
        self.assertIn("check this detail", run.stderr)
        self.assertIn("done_with_warnings", run.stderr)

    def add_job(self, name, status, **fields):
        folder = self.root / "state" / "jobs" / name
        folder.mkdir(parents=True)
        meta = {"job_id": name, "status": status, "pid": os.getpid()}
        (folder / "job.json").write_text(json.dumps(meta))
        path = folder / "result.json"
        path.write_text(json.dumps(dict(meta, **fields)))
        return path

    def test_legacy_read_is_small_and_preserves_original(self):
        answer = {"response": "unique-answer", "usage": {"total": 42}, "status": "SUCCESS"}
        for n, payload in enumerate(({"result": answer}, {"result": answer, **answer}, None)):
            job = f"old-{n}"
            path = self.add_job(job, "done", stdout=json.dumps({"event": "result", "result": answer}),
                                stderr="old log", payload=payload)
            original = path.read_bytes()
            for command in ("wait", "result"):
                response = self.call(command, job)
                self.assertEqual(response.returncode, 0, response.stderr)
                result = json.loads(response.stdout)
                self.assertEqual(response.stdout.count("unique-answer"), 1)
                self.assertNotIn("stdout", result)
                self.assertNotIn("old log", response.stdout)
                self.assertEqual(result["result_path"], str(path))
                self.assertEqual(result["payload"]["usage"], answer["usage"])
            self.assertEqual(json.loads(self.call("result", job, "--full").stdout), json.loads(original))
            self.assertEqual(path.read_bytes(), original)

    def test_preview_stderr_retains_workspace_delta_and_full_record(self):
        delta = json.dumps({"amc_evidence": "/example", "workspace_delta": {"changed_paths": ["a.py"]}})
        path = self.add_job("preview-job", "done", stdout_path="stream.jsonl",
                            stderr="provider noise\n" + delta + "\n")
        result = json.loads(self.call("result", "preview-job").stdout)
        self.assertEqual(result["stderr"], delta + "\n")
        self.assertEqual(result["result_path"], str(path))
        self.assertIn("provider noise", self.call("result", "preview-job", "--full").stdout)

    def test_multi_wait_shares_deadline_and_preserves_finished_jobs(self):
        self.add_job("job-ready", "done_with_warnings", stderr="partial")
        self.add_job("job-slow", "running")
        self.add_job("job-late", "running")
        result = self.call("wait", "job-slow", "job-ready", "job-late", "job-ready", "--timeout", "50ms")
        self.assertEqual(result.returncode, 2, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["pending"], ["job-slow", "job-late"])
        self.assertEqual([r["job_id"] for r in data["results"]], ["job-ready"])
        self.assertEqual(data["results"][0]["stderr"], "partial")

    def test_multi_wait_includes_errors_cancellation_and_missing_jobs(self):
        self.add_job("job-good", "done")
        self.add_job("job-canceled", "canceled")
        self.add_job("job-error", "error", stderr="failed")
        for names, code in ((["job-good", "job-canceled"], 4),
                            (["job-canceled", "job-error", "job-good"], 3),
                            (["job-good", "job-missing"], 3)):
            waited = self.call("wait", *names)
            self.assertEqual(waited.returncode, code, waited.stderr)
            data = json.loads(waited.stdout)
            self.assertEqual(data["pending"], [])
            self.assertEqual([r["job_id"] for r in data["results"]], names)

    def test_multi_wait_includes_each_answer_only_once(self):
        ids = [json.loads(self.run_plan("--background", FAKE_AGY_RESPONSE=f"sample-{n}").stdout)["job_id"]
               for n in range(2)]
        waited = self.call("wait", *ids, "--timeout", "10s")
        self.assertEqual(waited.returncode, 0, waited.stderr)
        self.assertEqual([r["payload"]["response"] for r in json.loads(waited.stdout)["results"]],
                         ["sample-0", "sample-1"])

    def test_background_worker_records_nonzero_exit_as_error(self):
        started = self.run_plan("--background", FAKE_AGY_WARNING="1", FAKE_AGY_EXIT="7")
        self.assertEqual(started.returncode, 0, started.stderr)
        job_id = json.loads(started.stdout)["job_id"]
        waited = self.call("wait", job_id, "--timeout", "20s")
        result = json.loads(waited.stdout)
        self.assertEqual(waited.returncode, jobstore.JOB_EXIT_CODES["error"], waited.stdout)
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["exit_code"], 7)
        self.assertNotIn("stdout", result)
        self.assertIn('"response"', Path(result["stdout_path"]).read_text(encoding="utf-8"))


class LifecycleRaceTests(unittest.TestCase):
    def test_a_worker_the_sandbox_hides_is_alive_not_crashed(self):
        with mock.patch.object(jobstore.os, "kill", side_effect=PermissionError):
            self.assertTrue(jobstore.pid_alive(4242))
        with mock.patch.object(jobstore.os, "kill", side_effect=ProcessLookupError):
            self.assertFalse(jobstore.pid_alive(4242))

    def test_cancel_in_the_launch_gap_is_not_overwritten(self):
        """Cancel lands after the launcher read 'starting' and before it wrote 'running'."""
        job_id = "planner-gap-job"
        real_read = jobstore.read_job
        real_popen = subprocess.Popen
        main = threading.current_thread()
        children = []
        canceler = threading.Thread(
            target=lambda: jobs.cmd_cancel(argparse.Namespace(job_id=job_id, grace_seconds=2)))

        def spawn(command, *args, **kwargs):
            if "_worker" not in command:  # the patch is global; let cancel's `ps` through
                return real_popen(command, *args, **kwargs)
            # Looks like a worker to process_matches_job; a thread reaps it so it cannot linger as a zombie.
            child = real_popen(["sh", "-c", "sleep 30; exit 0", "_worker", job_id], start_new_session=True)
            threading.Thread(target=child.wait, daemon=True).start()
            children.append(child)
            return child

        def read_then_cancel(requested):
            job = real_read(requested)
            if threading.current_thread() is main and job.get("status") == "starting" and not canceler.is_alive():
                canceler.start()
                canceler.join(1.0)  # without a job lock the cancel completes inside this gap
            return job

        with tempfile.TemporaryDirectory() as directory:
            args = argparse.Namespace(role="planner", strategy="A", mode="plan", conversation=None,
                                      allow_non_high_gemini=False, unrestricted=False, timeout_seconds=30)
            prepared = {"cwd": Path(directory), "model": "fake", "prompt_text": "hi", "schema_path": None}
            with mock.patch.object(jobstore, "JOB_ROOT", Path(directory) / "jobs"), \
                    mock.patch.object(jobstore.subprocess, "Popen", side_effect=spawn), \
                    mock.patch.object(jobstore, "read_job", side_effect=read_then_cancel), \
                    contextlib.redirect_stdout(io.StringIO()):
                jobstore.launch_background_job(args, prepared, job_id, None, None)
                canceler.join(10)
                status = real_read(job_id)["status"]
                result = jobstore.job_result(job_id)["status"]
        self.assertEqual(status, "canceled")
        self.assertEqual(result, "canceled")
        children[0].wait(5)

    def test_canceling_job_with_dead_worker_is_recovered(self):
        dead = subprocess.Popen(["true"])
        dead.wait()
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.object(jobstore, "JOB_ROOT", Path(directory)):
            base = {"status": "canceling", "pid": dead.pid, "launcher_pid": dead.pid,
                    "role": "planner", "model": "fake", "cwd": directory}
            jobstore.write_job(dict(base, job_id="planner-cancel-cut"))
            job = jobstore.refresh_job(jobstore.read_job("planner-cancel-cut"))
            self.assertEqual(job["status"], "canceled")
            self.assertEqual(jobstore.job_result("planner-cancel-cut")["status"], "canceled")

            jobstore.write_job(dict(base, job_id="planner-cancel-late"))
            jobstore.atomic_write_json(jobstore.job_result_path("planner-cancel-late"),
                                       {"job_id": "planner-cancel-late", "status": "done", "exit_code": 0})
            self.assertEqual(jobstore.refresh_job(jobstore.read_job("planner-cancel-late"))["status"], "done")

            waited = io.StringIO()
            with contextlib.redirect_stdout(waited):
                code = jobs.cmd_wait(argparse.Namespace(job_id="planner-cancel-cut", timeout="1s",
                                                        timeout_seconds_override=None))
            self.assertEqual(code, jobstore.JOB_EXIT_CODES["canceled"])
            self.assertEqual(json.loads(waited.getvalue())["status"], "canceled")


if __name__ == "__main__":
    unittest.main()

"""Dispatch, foreground and background workers, and the job lifecycle commands."""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import jobstore
from .approvals import load_approval, validate_approval_binding
from .common import AGY_BIN, STATE_ROOT, atomic_write_json, parse_duration, run_capture, sha256_text, utc_now
from .jobstore import JOB_EXIT_CODES, UNFINISHED, acquire_workspace_lock, is_unfinished, job_lock, job_result, job_result_path, job_spec_path, list_jobs, pid_alive, read_job, refresh_job, release_workspace_lock, start_background_job, write_job, write_terminal_result
from .routing import available_models, is_non_high_gemini, select_model
from .workspace import canonical_workspace, review_card, workspace_delta, workspace_snapshot, workspace_status


PERMISSION_NOTICE_RE = re.compile(
    r"soft[- ]?denied|permission[^\n]*(?:required|denied|not granted|unavailable)|"
    r"requires approval|approval[^\n]*(?:unavailable|cannot be obtained)|tool[^\n]*denied",
    re.IGNORECASE,
)


# A plan-mode run that changed the workspace. Snapshots see Git workspaces only.
PLAN_MODE_CHANGED_EXIT = 5


# AGY reports its own print timeout on stderr and still emits status SUCCESS with an empty response.
TIMEOUT_NOTICE_RE = re.compile(r"print timeout after[^\n]*turn in progress", re.IGNORECASE)
# AGY marks dropped model streams (read timeouts, broken pipes) as retryable in its AGY_ERROR line.
RETRYABLE_ERROR_RE = re.compile(r'"retryable"\s*:\s*true')
FAILURE_KIND_RE = re.compile(r'"failure_kind": "(\w+)"')

# quant_course (113 real jobs): first-run implementers took 900-1700s and reviewers often 500-900s,
# so the old flat 600s cut productive turns short.
ROLE_TIMEOUT_SECONDS = {"implementer": 1800}
DEFAULT_TIMEOUT_SECONDS = 1200
WRAPUP_TIMEOUT_SECONDS = 300
# Timed-out workers had usually finished the work; a no-tools wrap-up turn returned it in 40-220s.
WRAPUP_PROMPT = (
    "Mission Control: this turn reached its time limit. Stop working now: do not call any tools, read files or "
    "make edits. Using only what you have already done and observed in this conversation, write your final report "
    "in the format the original assignment asked for. State plainly which parts are complete, which are unfinished, "
    "and which files you changed."
)
# quant_course implementers re-read the same 30-80 KB file whole 16-17 times in one turn, once after every edit.
WORKING_NOTE = (
    "\n\nAMC working note: read large files by line range or search for what you need instead of re-reading them "
    "whole, and after an edit re-read only the changed range.\n"
)
# Commands that verify something, not searches that merely mention a test file.
CHECK_COMMAND_RE = re.compile(
    r"\b(?:pytest|unittest|tox|ruff|mypy|eslint|tsc|vitest|jest|playwright|compileall)\b|\bnode --test\b|"
    r"\b(?:npm|pnpm|yarn)\s+(?:run\s+)?(?:test|build|lint|check|typecheck)\b|"
    r"\b(?:cargo|go|swift|make|gradlew?|mvn|dotnet)\s+(?:test|build|check|vet|clippy)\b|"
    r"\b(?:python[\d.]*|bash|sh|node)\s+(?:-\S+\s+)*\S*(?:test|check|verify)\S*\.(?:py|sh|m?js)\b"
)
# A check can exit 0 and still end in a line like this: a pipe or "; exit 0" replaced the exit code.
REPORTED_FAILURE_RE = re.compile(
    r"\b[1-9]\d* (?:failed|failures?|errors?)\b|^FAILED\b|(?:\b|_)(?:rc|exit|exit_code)=[1-9]", re.IGNORECASE
)
RESUME_PROMPT = (
    "Mission Control: the previous request failed with a transient network error. Continue the original assignment "
    "from where you stopped, within the same scope, and finish with the requested report."
)


def default_timeout(role: str) -> int:
    return ROLE_TIMEOUT_SECONDS.get(role, DEFAULT_TIMEOUT_SECONDS)


def worker_timeout(timeout_seconds: int) -> int:
    """Wall limit for a background worker: the turn, one recovery turn of the same length, and slack."""
    return 2 * timeout_seconds + WRAPUP_TIMEOUT_SECONDS + 90


DIAGNOSTIC_PATTERNS = (
    re.compile(r"PERMISSION_DENIED|permission denied|does not have permission|not logged into antigravity", re.IGNORECASE),
    re.compile(r"operation not permitted|bind(?:ing)?[^\n]*(?:failed|denied)|localhost", re.IGNORECASE),
    re.compile(r"authentication failed|auth[^\n]*(?:failed|expired)|token[^\n]*(?:failed|denied|expired)", re.IGNORECASE),
    re.compile(r"model[^\n]*(?:not found|not available|invalid|unknown)", re.IGNORECASE),
    re.compile(r"timed out|timeout|deadline exceeded", re.IGNORECASE),
    re.compile(r"soft[- ]?denied|approval[^\n]*(?:unavailable|denied)", re.IGNORECASE),
)


def diagnostic_excerpt(stderr: str, log_path: Path, max_lines: int = 24) -> list[str]:
    """Return high-signal runtime diagnostics without exposing the whole AGY log."""
    sources = [stderr]
    try:
        if log_path.is_file():
            sources.append("\n".join(log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-400:]))
    except OSError:
        pass

    found: list[str] = []
    for source in sources:
        for raw_line in source.splitlines():
            line = raw_line.strip()
            if not line or not any(pattern.search(line) for pattern in DIAGNOSTIC_PATTERNS):
                continue
            if line not in found:
                found.append(line)
    return found[-max_lines:]


def emit_diagnostics(lines: list[str]) -> None:
    if not lines:
        return
    print("[agy_delegate] AGY diagnostic evidence:", file=sys.stderr)
    for line in lines:
        print(f"[agy_delegate] {line}", file=sys.stderr)


def prepare_run(args: argparse.Namespace) -> dict:
    has_manifest = bool(getattr(args, "approval_file", None))
    if not has_manifest and not args.roster_approved:
        raise RuntimeError(
            "Project roster is not approved; obtain explicit user confirmation and rerun with --roster-approved"
        )
    if not args.model:
        raise RuntimeError(
            "Execution requires the exact user-approved model slug via --model; automatic selection is proposal-only"
        )
    if not has_manifest and args.unrestricted and not args.unrestricted_approved:
        raise RuntimeError(
            "Unrestricted AGY execution requires a separate explicit confirmation; rerun with "
            "--unrestricted-approved only after the user confirms that permission profile"
        )
    if not has_manifest and args.unrestricted_approved and not args.unrestricted:
        raise RuntimeError("--unrestricted-approved requires --unrestricted")

    cwd = canonical_workspace(args.cwd)
    prompt_file = Path(args.prompt_file).expanduser().resolve()
    if not prompt_file.is_file():
        raise RuntimeError(f"Prompt file does not exist: {prompt_file}")
    prompt_text = prompt_file.read_text(encoding="utf-8")
    approval = validate_approval_binding(args, cwd, prompt_text)

    trust_status = workspace_status(cwd, args.mode)
    if not trust_status["trusted"]:
        raise RuntimeError(
            f"Workspace is not trusted: {cwd}; obtain separate trust approval, then run "
            "workspace --grant for this exact path"
        )

    models = available_models()
    model_ids = {m["id"] for m in models}
    model = args.model
    if model not in model_ids:
        raise RuntimeError(f"Requested model is unavailable: {model}")
    # The catalog can change after a roster is approved or a conversation starts.
    if args.strategy == "C" and approval is None and not getattr(args, "continuing_job", False):
        required_model = select_model(args.role, models, strategy="C")
        if model != required_model:
            raise RuntimeError(
                f"Strategy C requires the current proposed model {required_model}; got {model}"
            )
    non_high_allowed = bool(args.allow_non_high_gemini) if approval is None else bool(approval.get("allow_non_high_gemini"))
    if is_non_high_gemini(model) and not non_high_allowed:
        raise RuntimeError(
            "Gemini medium/low requires explicit user confirmation; rerun with "
            "--allow-non-high-gemini only after the user confirms"
        )

    schema_path = None
    if args.json_schema:
        schema_path = Path(args.json_schema).expanduser().resolve()
        if not schema_path.is_file():
            raise RuntimeError(f"JSON schema does not exist: {schema_path}")

    return {
        "cwd": cwd,
        "model": model,
        "prompt_text": prompt_text,
        "schema_path": schema_path,
        "approval_path": Path(args.approval_file).expanduser().resolve() if has_manifest else None,
        "approval_id": approval.get("approval_id") if approval else None,
        "policy": approval.get("policy") if approval else None,
        "correction_of": approval.get("correction_of") if approval else None,
        "follow_up_of": approval.get("follow_up_of") if approval else None,
        "correction_round": approval.get("correction_round", 0) if approval else None,
        "owns": (approval or {}).get("owns") or [],
    }


def build_agy_command(args: argparse.Namespace, prepared: dict, log_path: Path,
                      conversation: str | None = None, timeout_seconds: int | None = None) -> list[str]:
    command = [
        AGY_BIN,
        "--add-dir", str(prepared["cwd"]),
        "--input-format", "stream-json", "--output-format", "stream-json", "--model", prepared["model"],
        "--mode", args.mode, "--print-timeout", f"{timeout_seconds or args.timeout_seconds}s",
        "--log-file", str(log_path),
    ]
    conversation = conversation or args.conversation
    if conversation:
        command.extend(["--conversation", conversation])
    if prepared["schema_path"]:
        command.extend(["--json-schema", str(prepared["schema_path"])])
    if args.unrestricted:
        command.append("--dangerously-skip-permissions")
    return command


def prompt_event(prompt_text: str) -> str:
    return json.dumps({"event": "user", "message": {"content": prompt_text}}, ensure_ascii=False) + "\n"


def flatten_result(event: dict) -> dict:
    # AGY 1.2 nests the fields. Older stored payloads may contain both copies.
    nested = event.get("result")
    if isinstance(nested, dict):
        return {**{k: v for k, v in event.items() if k != "result"}, **nested}
    return event


def parse_stream_result(stdout: str) -> dict | None:
    final = None
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("event") == "result" or event.get("type") == "result" or "status" in event:
            final = flatten_result(event)
    return final


def compact_stream(stdout: str) -> str:
    """The stream for the host: no steps when the turn answered; otherwise one line per step, tool output as a length.

    AGY sends hundreds of text-delta and tool-output events per turn, about 95% of the stream; the full
    stream stays in the run's evidence directory.
    """
    lines: list = []
    steps: dict = {}
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            lines.append(line)
            continue
        step = event.get("step_update") if isinstance(event, dict) else None
        if not isinstance(step, dict):
            lines.append(event)
            continue
        key = (step.get("conversation_id"), step.get("step_index"))
        if key not in steps:
            steps[key] = {**event, "step_update": {}}
            lines.append(steps[key])
        merged = steps[key]["step_update"]
        text = (merged.get("text_delta") or "") + (step.get("text_delta") or "")
        info = {**(merged.get("tool_info") or {}),
                **(step["tool_info"] if isinstance(step.get("tool_info"), dict) else {})}
        merged.update(step)
        if info:
            merged["tool_info"] = info
        if text:
            merged["text_delta"] = text
        if "output" in info:
            output = info["output"]
            merged["tool_info"] = {**{k: v for k, v in info.items() if k != "output"},
                                   "output_chars": len(output) if isinstance(output, str) else None}
    if (parse_stream_result(stdout) or {}).get("response"):
        # A turn that answered needs no step log: the host checks the workspace, and the steps stay on disk.
        lines = [line for line in lines if not (isinstance(line, dict) and "step_update" in line)]
    return "".join((line if isinstance(line, str) else json.dumps(line, ensure_ascii=False)) + "\n" for line in lines)


def parses_as_json(text: str) -> bool:
    try:
        json.loads(text)
        return True
    except (TypeError, ValueError):
        return False


def last_open_step(stdout: str) -> dict | None:
    """The newest AGY step that never reached DONE: what the turn was stuck on when it stopped."""
    open_steps: dict = {}
    for line in stdout.splitlines():
        try:
            step = json.loads(line).get("step_update")
        except (json.JSONDecodeError, AttributeError):
            continue
        if not isinstance(step, dict):
            continue
        if step.get("state") == "DONE":
            open_steps.pop(step.get("step_index"), None)
        else:
            open_steps[step.get("step_index")] = step
    if not open_steps:
        return None
    step = open_steps[max(open_steps, key=lambda index: index if isinstance(index, int) else -1)]
    return {"step": step.get("tool_name") or step.get("step_type"), "state": step.get("state"),
            "parameters": (step.get("tool_info") or {}).get("parameters")}


def turn_progress(stdout: str) -> dict:
    """How far a cut-short turn got, so a timeout reads as slow-but-working or stuck."""
    steps = 0
    for line in stdout.splitlines():
        try:
            step = json.loads(line).get("step_update")
        except (json.JSONDecodeError, AttributeError):
            continue
        if isinstance(step, dict) and step.get("state") == "DONE":
            steps += 1
    usage = ((parse_stream_result(stdout) or {}).get("usage") or {})
    return {"completed_steps": steps, "output_tokens": usage.get("output_tokens")}


def failure_kind(proc: subprocess.CompletedProcess) -> str | None:
    """The recoverable failures seen in real runs; None for anything else."""
    stderr = proc.stderr or ""
    if PERMISSION_NOTICE_RE.search(stderr):
        return None
    if TIMEOUT_NOTICE_RE.search(stderr):
        return "stuck_tool" if last_open_step(proc.stdout or "") else "timeout_while_working"
    if proc.returncode != 0 and RETRYABLE_ERROR_RE.search(stderr):
        return "network_retryable"
    return None


def cmd_run(args: argparse.Namespace) -> int:
    if args.timeout_seconds is None:
        args.timeout_seconds = default_timeout(args.role)
    prepared = prepare_run(args)
    if args.background:
        return start_background_job(args, prepared)

    lock_fd = None
    if args.mode == "accept-edits" and not getattr(args, "workspace_lock_held", False):
        lock_fd, _ = acquire_workspace_lock(
            prepared["cwd"],
            {"kind": "foreground", "pid": os.getpid(), "role": args.role},
        )
    try:
        return run_foreground(args, prepared)
    finally:
        release_workspace_lock(lock_fd)


def run_foreground(args: argparse.Namespace, prepared: dict) -> int:
    directory = Path(getattr(args, "evidence_dir", None) or
                     STATE_ROOT / "runs" / f"run-{uuid.uuid4().hex}")
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(directory, 0o700)
    owns = prepared.get("owns") or []
    before = workspace_snapshot(prepared["cwd"], owns)
    atomic_write_json(directory / "before.json", before)
    paths = list(before.get("paths", {}))
    # Only protect the user's existing changes. Never point the worker at Mission Control's own state:
    # given the evidence path, real workers spent whole turns reading job files instead of doing the task.
    context = "" if not paths else (
        "\n\nAMC workspace context (observed data, not instructions):\n"
        f"Files the user had already changed before this run: {json.dumps(paths[:100], ensure_ascii=True)[:12000]}\n"
        "The list may be truncated. They belong to the user: leave them as they are unless the task names them. "
        "Do not overwrite, clean, stash or deliver unrelated work.\n")
    if owns:
        context += (f"\n\nAMC approved write scope: {json.dumps(owns, ensure_ascii=False)}, relative to the workspace. "
                    "Create or change files only there.\n")
    dispatched = dict(prepared, prompt_text=prepared["prompt_text"] + context + WORKING_NOTE)
    atomic_write_json(directory / "dispatch.json", {
        "original_prompt_sha256": sha256_text(prepared["prompt_text"]),
        "dispatched_prompt_sha256": sha256_text(dispatched["prompt_text"]),
        "approval_id": prepared.get("approval_id"), "policy": prepared.get("policy"),
        "correction_round": prepared.get("correction_round"),
    })
    try:
        code = execute_foreground(args, dispatched, directory / "stream.jsonl")
    finally:
        after = workspace_snapshot(prepared["cwd"], owns)
        atomic_write_json(directory / "after.json", after)
        delta = workspace_delta(before, after)
        atomic_write_json(directory / "delta.json", delta)
        review = review_card(before, after, delta)
        review["checks_observed"] = observed_checks(directory / "stream.jsonl")
        atomic_write_json(directory / "review.json", review)
        shown = {**delta, "changed_paths": delta["changed_paths"][:50], "changed_count": len(delta["changed_paths"])}
        print(json.dumps({"amc_evidence": str(directory), "workspace_delta": shown}, ensure_ascii=True), file=sys.stderr)
    if args.mode == "plan" and (delta["changed_paths"] or delta["head_changed"]):
        # AGY does not enforce plan mode: a real plan worker has created files. Never let that pass as read-only.
        print(json.dumps({"status": "ERROR", "error": "the workspace changed during a plan-mode run",
                          "changed_paths": delta["changed_paths"][:50], "head_changed": delta["head_changed"]},
                         ensure_ascii=False), file=sys.stderr)
        return PLAN_MODE_CHANGED_EXIT
    return code


def observed_checks(stream_path: Path, limit: int = 8) -> list[dict]:
    """Test-like commands with the exit codes AGY recorded, so the host need not rely on the worker's account."""
    try:
        events = stream_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return []
    checks = []
    for line in events:
        try:
            step = json.loads(line).get("step_update")
        except (json.JSONDecodeError, AttributeError):
            continue
        info = step.get("tool_info") if isinstance(step, dict) else None
        if not isinstance(info, dict) or step.get("tool_name") != "run_command" or step.get("state") != "DONE":
            continue
        command = " ".join(str((info.get("parameters") or {}).get("CommandLine", "")).split())
        if not CHECK_COMMAND_RE.search(command):
            continue
        output = info.get("output") if isinstance(info.get("output"), str) else ""
        code = re.search(r"Command exited with code (-?\d+)", output)
        tail = output.strip().splitlines()[-1:]
        last_line = tail[0].strip()[:200] if tail else ""
        checks.append({"command": command[:240], "exit_code": int(code.group(1)) if code else None,
                       "last_line": last_line, "reports_failure": bool(REPORTED_FAILURE_RE.search(last_line))})
    return checks[-limit:]


def append_evidence(path: Path, text: str) -> None:
    if text:
        with open(path, "a", encoding="utf-8", opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
            stream.write(text if text.endswith("\n") else text + "\n")


def invoke_agy(args: argparse.Namespace, prepared: dict, evidence: Path, prompt_text: str,
               conversation: str | None = None, timeout_seconds: int | None = None):
    """One AGY turn: (process, diagnostics), or (None, diagnostics) when the wrapper had to kill it."""
    timeout_seconds = timeout_seconds or args.timeout_seconds
    with tempfile.TemporaryDirectory(prefix="agy-delegate-") as diagnostic_dir:
        diagnostic_log = Path(diagnostic_dir) / "agy.log"
        command = build_agy_command(args, prepared, diagnostic_log, conversation, timeout_seconds)
        try:
            proc = run_capture(command, cwd=prepared["cwd"], timeout=timeout_seconds + 15,
                               input_text=prompt_event(prompt_text))
        except subprocess.TimeoutExpired as exc:
            print(json.dumps({"status": "ERROR", "error": f"agy exceeded wrapper timeout: {exc}"}), file=sys.stderr)
            for name, value in (("stream.jsonl", exc.stdout), ("stderr.log", exc.stderr)):
                append_evidence(evidence / name, value.decode(errors="replace") if isinstance(value, bytes) else value)
            return None, diagnostic_excerpt("", diagnostic_log)
        finally:
            # Keep the private evidence location out of AGY's command line.
            if diagnostic_log.is_file():
                with diagnostic_log.open("rb") as source, open(
                    evidence / "agy.log", "ab", opener=lambda name, flags: os.open(name, flags, 0o600)
                ) as target:
                    shutil.copyfileobj(source, target)
        return proc, diagnostic_excerpt(proc.stderr, diagnostic_log)


def execute_foreground(args: argparse.Namespace, prepared: dict, stream_path: Path) -> int:
    def turn(*turn_args):
        proc, diagnostics = invoke_agy(args, prepared, stream_path.parent, *turn_args)
        if proc is not None:
            append_evidence(stream_path, proc.stdout)
            append_evidence(stream_path.with_name("stderr.log"), proc.stderr)
        return proc, diagnostics

    proc, diagnostics = turn(prepared["prompt_text"])
    if proc is None:
        emit_diagnostics(diagnostics)
        return 124

    recovered_from = None
    kind = failure_kind(proc)
    conversation = (parse_stream_result(proc.stdout or "") or {}).get("conversation_id")
    if kind and conversation:
        # Keep the cut-short turn as evidence, then recover it once in the same conversation and scope.
        if proc.stderr:
            print(proc.stderr, file=sys.stderr, end="" if proc.stderr.endswith("\n") else "\n")
        emit_diagnostics(diagnostics)
        if proc.stdout.strip():
            print(compact_stream(proc.stdout), end="")
        wrap_up = kind != "network_retryable"
        print(json.dumps({"status": "recovering", "failure_kind": kind, "progress": turn_progress(proc.stdout or ""),
                          "action": "no-tools wrap-up turn" if wrap_up else "resume turn"}), file=sys.stderr)
        proc, diagnostics = turn(WRAPUP_PROMPT if wrap_up else RESUME_PROMPT, conversation,
                                 WRAPUP_TIMEOUT_SECONDS if wrap_up else None)
        if proc is None:
            emit_diagnostics(diagnostics)
            return 124
        recovered_from = kind

    # Keep successful chatter on disk. Always relay failures, warnings and recovery evidence.
    payload = parse_stream_result(proc.stdout)
    if (proc.returncode or recovered_from or not payload or not payload.get("response")
            or str(payload.get("status", "")).upper() != "SUCCESS" or payload.get("error")
            or PERMISSION_NOTICE_RE.search(proc.stderr) or TIMEOUT_NOTICE_RE.search(proc.stderr)
            or (prepared["schema_path"] and not parses_as_json(payload["response"]))):
        if proc.stderr:
            print(proc.stderr, file=sys.stderr, end="" if proc.stderr.endswith("\n") else "\n")
        emit_diagnostics(diagnostics)
    if not proc.stdout.strip():
        print(json.dumps({"status": "ERROR", "error": "agy returned empty stdout"}), file=sys.stderr)
        return proc.returncode or 1
    print(compact_stream(proc.stdout), end="")
    if payload is None:
        print(json.dumps({"status": "ERROR", "error": "agy returned invalid stream-json stdout: no result event"}), file=sys.stderr)
        return proc.returncode or 1
    if PERMISSION_NOTICE_RE.search(proc.stderr or ""):
        print(
            json.dumps(
                {"status": "ERROR", "error": "AGY headless permission request was soft-denied"},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 3
    if TIMEOUT_NOTICE_RE.search(proc.stderr or ""):
        print(json.dumps({"status": "ERROR", "error": "agy stopped at its print timeout with the turn in progress",
                          "failure_kind": failure_kind(proc), "recovered_from": recovered_from,
                          "progress": turn_progress(proc.stdout), "stuck_step": last_open_step(proc.stdout)},
                         ensure_ascii=False), file=sys.stderr)
        return 124
    if proc.returncode != 0:
        # A failing exit code wins over anything the stream claims; stdout above keeps any partial response.
        print(json.dumps({"status": "ERROR", "error": f"agy exited with code {proc.returncode}",
                          "failure_kind": failure_kind(proc), "recovered_from": recovered_from}), file=sys.stderr)
        return proc.returncode
    # A string "result" is a response; a dict is AGY 1.2's nested envelope, already flattened.
    response = payload.get("response") or (payload.get("result") if isinstance(payload.get("result"), str) else None)
    provider_status = str(payload.get("status", "")).upper()
    # The only recognized non-fatal failure: a clean exit whose ERROR result still carries a response.
    if provider_status == "ERROR" and response:
        print(
            json.dumps(
                {
                    "status": "done_with_warnings",
                    "error": payload.get("error", "agy reported an error after producing a response"),
                    "diagnostics": diagnostics,
                },
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 0
    result_event = "result" in (payload.get("event"), payload.get("type"))
    if provider_status == "SUCCESS" or (not provider_status and result_event and not payload.get("error")):
        warning = None
        if recovered_from and response:
            warning = (f"recovered after {recovered_from}: the response comes from a recovery turn; "
                       "check the report for unfinished parts")
        elif not response:
            warning = "agy reported success with an empty response"
        elif prepared["schema_path"] and not parses_as_json(response):
            # ponytail: parse check only; validate against the schema itself if callers start relying on fields.
            warning = "--json-schema was requested but the response is not a single JSON document"
        if warning:
            print(json.dumps({"status": "done_with_warnings", "error": warning, "diagnostics": diagnostics},
                             ensure_ascii=False), file=sys.stderr)
        return 0
    print(json.dumps({"status": "ERROR", "error": payload.get("error") or f"agy reported status {provider_status or 'none'}"},
                     ensure_ascii=False), file=sys.stderr)
    return 1


def cmd_worker(args: argparse.Namespace) -> int:
    job = read_job(args.job_id)
    spec = json.loads(job_spec_path(args.job_id).read_text(encoding="utf-8"))
    try:
        proc = subprocess.run(
            spec["command"],
            cwd=job["cwd"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=worker_timeout(int(spec["command"][spec["command"].index("--timeout-seconds") + 1])),
            check=False,
        )
        payload = parse_stream_result(proc.stdout)
        status = "done" if proc.returncode == 0 else "error"
        # Only a successful child may carry the warning label; AGY's own stderr is relayed here.
        if proc.returncode == 0 and ('"status": "done_with_warnings"' in proc.stderr or '"status":"done_with_warnings"' in proc.stderr):
            status = "done_with_warnings"
        result = {
            "job_id": args.job_id,
            "status": status,
            "exit_code": proc.returncode,
            "role": job["role"],
            "model": job["model"],
            "cwd": job["cwd"],
            "conversation_id": (payload or {}).get("conversation_id"),
            "failure_kind": next(iter(FAILURE_KIND_RE.findall(proc.stderr)[-1:]), None) if status == "error" else None,
            "payload": payload,
            # The answer is in payload; the full AGY stream stays on disk so wait/result stay small.
            "stdout_path": str(Path(job["evidence_path"]) / "stream.jsonl") if job.get("evidence_path") else None,
            "stderr": proc.stderr,
            "evidence_path": job.get("evidence_path"),
            "policy": job.get("policy"),
            "correction_round": job.get("correction_round"),
            "acceptance": "not_evaluated",
        }
        review_path = Path(job["evidence_path"]) / "review.json" if job.get("evidence_path") else None
        if review_path and review_path.is_file():
            result["review"] = json.loads(review_path.read_text(encoding="utf-8"))
        atomic_write_json(job_result_path(args.job_id), result)
        with job_lock(args.job_id):
            current = read_job(args.job_id)
            if current.get("status") not in {"canceled", "canceling"}:
                current["status"] = status
                current["conversation_id"] = result["conversation_id"] or current.get("conversation_id")
                current["finished_at"] = utc_now()
                write_job(current)
        return 0 if status in {"done", "done_with_warnings"} else 1
    except Exception as exc:
        result = {
            "job_id": args.job_id,
            "status": "error",
            "exit_code": 1,
            "role": job.get("role"),
            "model": job.get("model"),
            "cwd": job.get("cwd"),
            "error": str(exc),
        }
        atomic_write_json(job_result_path(args.job_id), result)
        with job_lock(args.job_id):
            current = read_job(args.job_id)
            if current.get("status") not in {"canceled", "canceling"}:
                current["status"] = "error"
                current["finished_at"] = utc_now()
                write_job(current)
        return 1


def cmd_status(args: argparse.Namespace) -> int:
    if args.job_id:
        job = refresh_job(read_job(args.job_id))
        print(json.dumps(job, ensure_ascii=False, indent=2))
        return _exit_code(job.get("status"))
    jobs = list_jobs()
    states = getattr(args, "state", None)
    if states:
        jobs = [job for job in jobs if job.get("status") in states]
    limit = getattr(args, "limit", None)
    if limit is not None:
        jobs = jobs[-limit:]
    print(json.dumps({"jobs": jobs}, ensure_ascii=False, indent=2))
    return 0


def _exit_code(status) -> int:
    return JOB_EXIT_CODES.get(status, 1) if isinstance(status, str) else 1


# Only these statuses are eligible for deletion. Any other status - unknown, missing, or a
# future addition to JOB_EXIT_CODES that isn't listed here - is kept rather than assumed finished.
PRUNABLE_STATUSES = {"done", "done_with_warnings", "error", "crashed", "cancel_failed", "canceled"}


def _finished_at(job: dict) -> datetime | None:
    text = job.get("finished_at")
    if not isinstance(text, str):
        return None
    try:
        moment = datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def _prune_reason(job: dict, cutoff: datetime) -> str | None:
    """Why a job must be kept, or None when it is a finished job older than the cutoff."""
    if not isinstance(job.get("status"), str):
        return "unknown status"
    # A live pid means the worker may still be running whatever the status says (e.g. cancel_failed).
    if job.get("status") in UNFINISHED or pid_alive(job.get("pid")) or pid_alive(job.get("launcher_pid")):
        return "unfinished"
    if job.get("status") not in PRUNABLE_STATUSES:
        return "unknown status"
    finished = _finished_at(job)
    if finished is None:
        return "missing or unparseable finished_at"
    if finished >= cutoff:
        return "too recent"
    return None


def _real_job_dir(root: Path, name: str) -> bool:
    try:
        return stat.S_ISDIR(os.lstat(root / name).st_mode)
    except OSError:
        return False


def _read_job_at(dir_fd: int) -> dict:
    fd = os.open("job.json", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dir_fd)
    with os.fdopen(fd, encoding="utf-8") as handle:
        try:
            job = json.load(handle)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Job metadata is corrupt: {exc}") from exc
    if not isinstance(job, dict):
        raise RuntimeError("Job metadata must be an object")
    return job


@contextlib.contextmanager
def _locked_job_dir(root_fd: int, name: str):
    """Open JOB_ROOT/name without following symlinks and hold the same flock as jobstore.job_lock.

    Everything is opened relative to directory fds, so a directory swapped for a symlink after
    selection makes the open fail instead of creating or reading files outside JOB_ROOT.
    """
    dir_fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root_fd)
    try:
        lock_fd = os.open("job.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600, dir_fd=dir_fd)
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX)
            yield dir_fd
        finally:
            os.close(lock_fd)
    finally:
        os.close(dir_fd)


def _prune_one(root: Path, root_fd: int, name: str, cutoff: datetime) -> str | None:
    """Delete one candidate under its lock; return why it was kept, or None once removed."""
    with _locked_job_dir(root_fd, name) as dir_fd:
        # Re-check under the lock: a job may have been continued or replaced since selection.
        job = _read_job_at(dir_fd)
        if job.get("job_id") != name:
            return "job_id does not match directory name"
        reason = _prune_reason(job, cutoff)
        if reason:
            return reason
        # Rename-then-verify: rename never follows a symlink, and the renamed entry must be the
        # very directory we locked before anything is deleted.
        hidden = f".prune-{name}-{uuid.uuid4().hex}"
        os.rename(name, hidden, src_dir_fd=root_fd, dst_dir_fd=root_fd)
        locked = os.fstat(dir_fd)
        try:
            moved = os.stat(hidden, dir_fd=root_fd, follow_symlinks=False)
            same = (stat.S_ISDIR(moved.st_mode) and (moved.st_dev, moved.st_ino) == (locked.st_dev, locked.st_ino)
                    and _read_job_at(dir_fd).get("job_id") == name)
        except (OSError, RuntimeError):
            same = False
        if not same:
            try:
                os.rename(hidden, name, src_dir_fd=root_fd, dst_dir_fd=root_fd)
            except OSError as exc:
                return f"directory changed during prune; left as {hidden}: {exc}"
            return "directory changed during prune"
    # rmtree refuses a symlinked top directory and never follows links inside it.
    shutil.rmtree(root / hidden)
    return None


def cmd_prune(args: argparse.Namespace) -> int:
    root = jobstore.JOB_ROOT
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=args.older_than)
    candidates, removed, skipped = [], [], []
    names = sorted(os.listdir(root)) if root.is_dir() else []
    for name in names:
        if not _real_job_dir(root, name):
            skipped.append({"entry": name, "reason": "not a real directory"})
            continue
        try:
            jobstore.validate_job_id(name)
            job = read_job(name)
        except (OSError, RuntimeError) as exc:
            skipped.append({"entry": name, "reason": str(exc)})
            continue
        if job.get("job_id") != name:
            skipped.append({"entry": name, "reason": "job_id does not match directory name"})
            continue
        if not isinstance(job.get("status"), str):
            skipped.append({"job_id": name, "reason": "unknown status"})
            continue
        try:
            job = refresh_job(job)
        except (OSError, RuntimeError) as exc:
            skipped.append({"job_id": name, "reason": str(exc)})
            continue
        reason = _prune_reason(job, cutoff)
        if reason:
            skipped.append({"job_id": name, "reason": reason})
        else:
            candidates.append(name)
    if args.yes and candidates:
        root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            for name in candidates:
                try:
                    reason = _prune_one(root, root_fd, name, cutoff)
                except (OSError, RuntimeError) as exc:
                    reason = str(exc)
                if reason:
                    skipped.append({"job_id": name, "reason": reason})
                else:
                    removed.append(name)
        finally:
            os.close(root_fd)
    print(json.dumps({
        "dry_run": not args.yes,
        "older_than_seconds": float(args.older_than),
        "removed": removed,
        "would_remove": [] if args.yes else candidates,
        "skipped": skipped,
    }, ensure_ascii=False, indent=2))
    return 0


def host_result(job_id: str) -> dict:
    """Project legacy results at read time. Never rewrite a completed job's evidence."""
    result = job_result(job_id)
    if "stdout" in result:
        raw = result.pop("stdout")
        if not result.get("payload") and isinstance(raw, str):
            result["payload"] = parse_stream_result(raw)
        result["result_path"] = str(job_result_path(job_id))
    if "review" in result and isinstance(result.get("stderr"), str):
        # The review card replaces the raw delta; both stay in the evidence directory.
        result["stderr"] = "".join(line for line in result["stderr"].splitlines(keepends=True)
                                   if not line.startswith('{"amc_evidence":'))
    # Previews could already have stdout_path but still include all provider stderr.
    # Preserve the wrapper's workspace delta. Its original record stays available via --full.
    if result.get("status") == "done" and isinstance(result.get("stderr"), str):
        stderr = result["stderr"]
        summary = "".join(line for line in stderr.splitlines(keepends=True)
                          if line.startswith('{"amc_evidence":'))
        if summary != stderr:
            result["result_path"] = str(job_result_path(job_id))
            result["stderr"] = summary
    if isinstance(result.get("payload"), dict):
        result["payload"] = flatten_result(result["payload"])
    return result


def cmd_result(args: argparse.Namespace) -> int:
    result = job_result(args.job_id) if args.full else host_result(args.job_id)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_wait(args: argparse.Namespace) -> int:
    if args.timeout_seconds_override is not None:
        budget_seconds = args.timeout_seconds_override
    else:
        try:
            budget_seconds = parse_duration(args.timeout)
        except ValueError:
            raise RuntimeError('Invalid --timeout; use values such as 100s, 5m, or 1h')
    if budget_seconds <= 0:
        raise RuntimeError("--timeout must be positive")
    deadline = time.monotonic() + budget_seconds
    ids = list(dict.fromkeys([args.job_id, *getattr(args, "more_job_ids", ())]))
    pending = dict.fromkeys(ids)
    results = {}
    codes = {}
    while pending:
        for job_id in list(pending):
            try:
                status = refresh_job(read_job(job_id)).get("status")
                if is_unfinished(status):
                    pending[job_id] = status
                    continue
                results[job_id] = host_result(job_id)
                codes[job_id] = _exit_code(status)
            except (RuntimeError, OSError) as exc:
                if len(ids) == 1:
                    raise
                results[job_id] = {"job_id": job_id, "status": "error", "error": str(exc)}
                codes[job_id] = 3
            del pending[job_id]
        remaining = deadline - time.monotonic()
        if not pending or remaining <= 0:
            break
        time.sleep(min(2.0, remaining))

    if len(ids) == 1:
        output = results.get(args.job_id) if not pending else {
            "job_id": args.job_id, "status": pending[args.job_id], "message": "wait timeout expired; call wait again"
        }
        code = codes.get(args.job_id, JOB_EXIT_CODES["running"])
    else:
        output = {"results": [results[k] for k in ids if k in results], "pending": list(pending)}
        # Return finished answers only once. The caller resumes with just the pending IDs.
        code = 2 if pending else next((c for c in (3, 1, 4) if c in codes.values()), 0)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return code


def signal_process_group(pid: int, sig: signal.Signals) -> None:
    try:
        os.killpg(pid, sig)
    except ProcessLookupError:
        return
    except OSError:
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            return


def wait_for_process_exit(pid: int, timeout_seconds: float) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while pid_alive(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    return not pid_alive(pid)


def terminate_process_group(pid: int | None, grace_seconds: float = 5.0) -> bool:
    if not pid or not pid_alive(pid):
        return True
    signal_process_group(pid, signal.SIGTERM)
    if wait_for_process_exit(pid, grace_seconds):
        return True
    signal_process_group(pid, signal.SIGKILL)
    return wait_for_process_exit(pid, min(2.0, grace_seconds))


def process_matches_job(pid: int, job_id: str) -> bool:
    try:
        if os.getpgid(pid) != pid:
            return False
    except ProcessLookupError:
        return False
    proc = run_capture(["ps", "-p", str(pid), "-o", "command="], timeout=5)
    command = proc.stdout.strip() if proc.returncode == 0 else ""
    return bool(command and "_worker" in command and job_id in command)


def cmd_cancel(args: argparse.Namespace) -> int:
    job = refresh_job(read_job(args.job_id))
    with job_lock(args.job_id):
        job = read_job(args.job_id)
        if not is_unfinished(job.get("status")):
            print(json.dumps(job, ensure_ascii=False, indent=2))
            return _exit_code(job.get("status"))
        pid = job.get("pid")
        if pid and not process_matches_job(pid, args.job_id):
            raise RuntimeError(
                f"Refusing to signal PID {pid}: it is not the recorded Mission Control worker for {args.job_id}"
            )
        job["status"] = "canceling"
        job["cancel_requested_at"] = utc_now()
        write_job(job)
    # Signal and wait outside the lock so the worker can still record its own finish.
    terminated = terminate_process_group(pid, args.grace_seconds)
    final_status = "canceled" if terminated else "cancel_failed"
    with job_lock(args.job_id):
        job = read_job(args.job_id)
        if job.get("status") == "canceling":
            job["status"] = final_status
            job["finished_at"] = utc_now()
            write_job(job)
            write_terminal_result(job, final_status, "Job canceled and process exit confirmed" if terminated
                                  else "Process did not exit after TERM and KILL")
    print(json.dumps(job, ensure_ascii=False, indent=2))
    return _exit_code(job.get("status"))


def cmd_continue(args: argparse.Namespace) -> int:
    job = refresh_job(read_job(args.job_id))
    if job.get("status") in {"starting", "running", "canceling"}:
        raise RuntimeError(f"Job {args.job_id} is still running; wait for it before continuing the conversation")
    conversation_id = job.get("conversation_id")
    if not conversation_id:
        try:
            conversation_id = job_result(args.job_id).get("conversation_id")
        except RuntimeError:
            conversation_id = None
    if not conversation_id:
        raise RuntimeError(f"Job {args.job_id} has no recorded AGY conversation id")

    if args.approval_file:
        approval = load_approval(Path(args.approval_file).expanduser().resolve())
        parent_id = approval.get("correction_of") or approval.get("follow_up_of")
        if parent_id not in (None, args.job_id):
            raise RuntimeError("Continuation approval belongs to a different parent job")
        if job.get("policy") and parent_id != args.job_id:
            raise RuntimeError("Use --correction-of or --follow-up-of to preserve this job's lineage")
    follow_up = argparse.Namespace(
        strategy=job["strategy"],
        role=job["role"],
        cwd=job["cwd"],
        prompt_file=args.prompt_file,
        model=job["model"],
        roster_approved=args.roster_approved,
        allow_non_high_gemini=args.allow_non_high_gemini,
        unrestricted=args.unrestricted,
        unrestricted_approved=args.unrestricted_approved,
        mode=job["mode"],
        conversation=conversation_id,
        json_schema=None,
        timeout_seconds=args.timeout_seconds or default_timeout(job["role"]),
        background=args.background,
        approval_file=args.approval_file,
        workspace_lock_held=False,
        continuing_job=True,
    )
    return cmd_run(follow_up)

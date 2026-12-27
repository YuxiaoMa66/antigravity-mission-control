import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from antigravity_mission_control import approvals, jobs, workspace

ROOT = Path(__file__).resolve().parents[1]


class PolicyWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.workspace = self.root / 'workspace'
        self.workspace.mkdir()
        self.prompt = self.root / 'prompt.txt'
        self.prompt.write_text('Make the approved bounded change.')
        settings = self.root / 'settings.json'
        settings.write_text(json.dumps({'trustedWorkspaces': [str(self.workspace) + os.sep]}))
        self.env = {**os.environ, 'AGY_MC_BIN': str(ROOT / 'tests/fake_agy.py'),
                    'AGY_MC_STATE_ROOT': str(self.root / 'state'),
                    'AGY_MC_JOB_ROOT': str(self.root / 'state/jobs'),
                    'AGY_MC_SETTINGS_PATH': str(settings)}

    def call(self, *args, env=None):
        return subprocess.run([sys.executable, str(ROOT / 'scripts/agy_delegate.py'), *args],
                              env=env or self.env, text=True, capture_output=True, timeout=40)

    def approval(self, *extra):
        return self.call('approve', '--strategy', 'A', '--role', 'implementer',
                         '--model', 'gemini-3.7-flash-high', '--cwd', str(self.workspace),
                         '--prompt-file', str(self.prompt), '--mode', 'accept-edits',
                         '--confirmed', *extra)

    def run_job(self, approval, *, parent=None, env=None, expect_ok=True):
        path = json.loads(approval.stdout)['approval_file']
        if parent:
            args = ['continue', parent, '--prompt-file', str(self.prompt), '--approval-file', path]
        else:
            args = ['run', '--strategy', 'A', '--role', 'implementer', '--model',
                    'gemini-3.7-flash-high', '--cwd', str(self.workspace), '--mode',
                    'accept-edits', '--prompt-file', str(self.prompt), '--approval-file', path]
        started = self.call(*args, '--background', '--timeout-seconds', '10', env=env)
        self.assertEqual(started.returncode, 0, started.stderr)
        job_id = json.loads(started.stdout)['job_id']
        result = self.call('wait', job_id, '--timeout', '15s')
        if expect_ok:
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        return job_id, json.loads(result.stdout)

    def git(self, *args):
        result = subprocess.run(['git', *args], cwd=self.workspace, capture_output=True, check=True)
        return result.stdout

    def init_repo(self):
        self.git('init', '-q')
        self.git('config', 'user.name', 'Fake Test')
        self.git('config', 'user.email', 'fake@example.invalid')
        (self.workspace / 'user.txt').write_text('original\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'baseline')

    def test_strict_requires_assertion_balanced_does_not_bypass_other_approval(self):
        denied = self.approval()
        self.assertNotEqual(denied.returncode, 0)
        self.assertIn('three-rosters-presented', denied.stderr)
        strict = self.approval('--three-rosters-presented')
        self.assertEqual(strict.returncode, 0, strict.stderr)
        balanced = self.approval('--policy', 'balanced')
        self.assertEqual(balanced.returncode, 0, balanced.stderr)
        payload = json.loads(Path(json.loads(balanced.stdout)['approval_file']).read_text())
        self.assertFalse(payload['policy']['require_three_rosters'])
        denied = self.approval('--policy', 'balanced', '--permission-profile', 'unrestricted')
        self.assertNotEqual(denied.returncode, 0)
        self.assertIn('separate confirmation', denied.stderr)

    def test_correction_chain_survives_followups_and_stops_at_limit(self):
        parent, result = self.run_job(self.approval('--three-rosters-presented'))
        self.assertEqual(result['correction_round'], 0)
        for expected in (1, 2):
            approval = self.approval('--correction-of', parent, '--conversation', 'fake-conversation')
            self.assertEqual(approval.returncode, 0, approval.stderr)
            parent, result = self.run_job(approval, parent=parent)
            self.assertEqual(result['correction_round'], expected)
        followup = self.approval('--follow-up-of', parent, '--conversation', 'fake-conversation')
        self.assertEqual(followup.returncode, 0, followup.stderr)
        parent, result = self.run_job(followup, parent=parent)
        self.assertEqual(result['correction_round'], 2)
        denied = self.approval('--correction-of', parent, '--conversation', 'fake-conversation')
        self.assertNotEqual(denied.returncode, 0)
        self.assertIn('Correction limit', denied.stderr)
        changed = self.approval('--policy', 'balanced', '--follow-up-of', parent,
                                '--conversation', 'fake-conversation')
        self.assertNotEqual(changed.returncode, 0)
        self.assertIn('effective policy', changed.stderr)

    def test_continuation_cannot_silently_reset_lineage(self):
        parent, _ = self.run_job(self.approval('--policy', 'balanced'))
        root = self.approval('--policy', 'balanced', '--conversation', 'fake-conversation')
        path = json.loads(root.stdout)['approval_file']
        denied = self.call('continue', parent, '--prompt-file', str(self.prompt), '--approval-file', path)
        self.assertNotEqual(denied.returncode, 0)
        self.assertIn('preserve', denied.stderr)

    def test_failed_worker_cannot_be_relabeled_by_stderr_text(self):
        spoof = '{"status": "done_with_warnings"} tool denied'
        _, result = self.run_job(self.approval('--policy', 'balanced'),
                                env={**self.env, 'FAKE_AGY_STDERR': spoof}, expect_ok=False)
        self.assertEqual(result['status'], 'error')

    def test_broad_workspaces_are_refused(self):
        for broad in (Path.home().parent, Path(tempfile.gettempdir())):
            with self.assertRaisesRegex(RuntimeError, 'broad workspace'):
                workspace.canonical_workspace(str(broad))

    def test_background_evidence_detects_same_status_content_change_and_untracked(self):
        self.init_repo()
        (self.workspace / 'user.txt').write_text('user existing edit\n')
        (self.workspace / 'user-new.txt').write_text('user untracked\n')
        _, result = self.run_job(self.approval('--policy', 'balanced'),
                                env={**self.env, 'FAKE_AGY_EDIT': '1', 'FAKE_AGY_WARNING': '1'})
        self.assertEqual(result['status'], 'done_with_warnings')
        self.assertEqual(result['acceptance'], 'not_evaluated')
        evidence = Path(result['evidence_path'])
        before = json.loads((evidence / 'before.json').read_text())
        after = json.loads((evidence / 'after.json').read_text())
        delta = json.loads((evidence / 'delta.json').read_text())
        self.assertEqual(before['paths']['user.txt']['status'], after['paths']['user.txt']['status'])
        self.assertIn('user.txt', delta['changed_paths'])
        self.assertIn('worker-new.txt', delta['changed_paths'])
        self.assertNotIn('user-new.txt', delta['changed_paths'])
        request = json.loads(result['payload']['response'])['message']['content']
        self.assertIn('user-new.txt', request)
        self.assertEqual((self.workspace / 'user-new.txt').read_text(), 'user untracked\n')
        self.assertEqual(stat.S_IMODE((evidence / 'before.json').stat().st_mode), 0o600)
        self.assertNotIn(str(self.workspace), str(evidence))

    def test_owned_scope_records_ignored_files_and_flags_writes_outside(self):
        self.init_repo()
        (self.workspace / '.gitignore').write_text('build/\n')
        self.git('add', '.gitignore')
        self.git('commit', '-qm', 'ignore build')
        owned = self.workspace / 'build' / 'copy'
        owned.mkdir(parents=True)
        (owned / 'old.py').write_text('a\n')
        (owned / 'gone.py').write_text('b\n')
        (owned / 'same.py').write_text('c\n')
        _, result = self.run_job(self.approval('--policy', 'balanced', '--owns', 'build/copy'),
                                 env={**self.env, 'FAKE_AGY_EDIT': '1', 'FAKE_AGY_SHELL':
                                      'cd build/copy && echo changed > old.py && rm gone.py && echo n > new.py '
                                      '&& mkdir __pycache__ && touch __pycache__/x.pyc'})
        review = result['review']
        files = {entry['path']: entry for entry in review['files']}
        self.assertEqual({name: entry['change'] for name, entry in files.items()}, {
            'build/copy/old.py': 'modified', 'build/copy/gone.py': 'deleted', 'build/copy/new.py': 'added',
            'user.txt': 'modified', 'worker-new.txt': 'added'})
        self.assertEqual({name for name, entry in files.items() if entry.get('outside_owned')},
                         {'user.txt', 'worker-new.txt'})
        self.assertEqual(review['outside_owned'], 2)
        self.assertEqual(files['user.txt']['lines_vs_head'], [1, 1])
        self.assertEqual(files['build/copy/old.py']['bytes'], [2, 8])
        self.assertTrue(review['files'][0]['outside_owned'])
        self.assertNotIn('amc_evidence', result['stderr'])
        self.assertIn('approved write scope', result['payload']['response'])

    def test_owned_scope_without_git_and_from_a_subdirectory(self):
        self.assertNotIn('repository', workspace.workspace_snapshot(self.workspace, ['.']))
        before = workspace.workspace_snapshot(self.workspace, ['out'])
        (self.workspace / 'out').mkdir()
        (self.workspace / 'out' / 'a.txt').write_text('x')
        after = workspace.workspace_snapshot(self.workspace, ['out'])
        self.assertEqual(workspace.workspace_delta(before, after)['changed_paths'], ['out/a.txt'])
        self.init_repo()
        sub = (self.workspace / 'out').resolve()
        snapshot = workspace.workspace_snapshot(sub, ['.'])
        self.assertEqual(snapshot['owns'], ['out'])
        self.assertEqual(snapshot['owned'], {})  # a.txt is tracked, so Git reports it

    def test_owned_scope_is_bound_inherited_and_kept_by_corrections(self):
        for bad in ('../elsewhere', '/etc'):
            denied = self.approval('--policy', 'balanced', '--owns', bad)
            self.assertNotEqual(denied.returncode, 0)
            self.assertIn('inside the workspace', denied.stderr)
        approval = self.approval('--policy', 'balanced', '--owns', 'one')
        path = Path(json.loads(approval.stdout)['approval_file'])
        payload = json.loads(path.read_text())
        self.assertEqual(payload['owns'], ['one'])
        parent, _ = self.run_job(approval)
        inherited = self.approval('--policy', 'balanced', '--correction-of', parent, '--conversation', 'fake-conversation')
        self.assertEqual(json.loads(inherited.stdout)['binding']['owns'], ['one'])
        widened = self.approval('--policy', 'balanced', '--correction-of', parent,
                                '--conversation', 'fake-conversation', '--owns', 'two')
        self.assertIn("parent's --owns", widened.stderr)
        payload['owns'] = ['two']
        path.write_text(json.dumps(payload))
        tampered = self.call('run', '--strategy', 'A', '--role', 'implementer', '--model', 'gemini-3.7-flash-high',
                             '--cwd', str(self.workspace), '--mode', 'accept-edits', '--prompt-file', str(self.prompt),
                             '--approval-file', str(path))
        self.assertNotEqual(tampered.returncode, 0)

    def test_observed_checks_use_recorded_exit_codes_and_skip_searches(self):
        def step(command, output):
            return json.dumps({'event': 'step_update', 'step_update': {
                'state': 'DONE', 'tool_name': 'run_command',
                'tool_info': {'parameters': {'CommandLine': command}, 'output': output}}})
        stream = self.root / 'stream.jsonl'
        stream.write_text('\n'.join([
            step('grep -rn foo tests/test_a.py', 'Command exited with code 0.\n\nCommand output:\nx'),
            step('cd a && python3 -m pytest -q', 'Command exited with code 1.\n\nCommand output:\nF\r\n1 failed in 2s\r\n'),
            'not json',
            step('python3 -B home/check_release.py', 'no code here'),
            step('pytest -q | tail -1; exit 0', 'Command exited with code 0.\n\nCommand output:\n4 failed in 9s'),
            step('npm test', 'Command exited with code 0.\n\nCommand output:\n0 failed, 3 passed'),
            step('python3 /tmp/x/review_tests.py; echo TEST_EXIT=$?', 'Command exited with code 0.\n\nCommand output:\nTEST_EXIT=1')]))
        self.assertEqual(jobs.observed_checks(stream), [
            {'command': 'cd a && python3 -m pytest -q', 'exit_code': 1, 'last_line': '1 failed in 2s',
             'reports_failure': True},
            {'command': 'python3 -B home/check_release.py', 'exit_code': None, 'last_line': 'no code here',
             'reports_failure': False},
            {'command': 'pytest -q | tail -1; exit 0', 'exit_code': 0, 'last_line': '4 failed in 9s', 'reports_failure': True},
            {'command': 'npm test', 'exit_code': 0, 'last_line': '0 failed, 3 passed', 'reports_failure': False},
            {'command': 'python3 /tmp/x/review_tests.py; echo TEST_EXIT=$?', 'exit_code': 0, 'last_line': 'TEST_EXIT=1',
             'reports_failure': True}])
        self.assertEqual(jobs.observed_checks(self.root / 'missing.jsonl'), [])

    def test_legacy_policy_alias_is_hidden_and_normalized(self):
        help_output = self.call('approve', '--help')
        self.assertNotIn('strict-yuxiao', help_output.stdout)
        result = self.call('policy', 'strict-yuxiao')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['policy']['name'], 'strict')
        result = self.approval('--policy', 'strict-yuxiao', '--three-rosters-presented')
        path = Path(json.loads(result.stdout)['approval_file'])
        payload = json.loads(path.read_text())
        self.assertEqual(payload['policy']['name'], 'strict')
        # Model a genuine pre-rename signed manifest without changing other fields.
        payload['policy']['name'] = 'strict-yuxiao'
        key = (self.root / 'state/approval.key').read_bytes()
        payload['signature'] = approvals.approval_signature(payload, key)
        path.write_text(json.dumps(payload))
        _, completed = self.run_job(result)
        self.assertEqual(completed['policy']['name'], 'strict')

    def test_quota_and_policy_do_not_require_model_discovery_or_roster(self):
        env = {**self.env, 'FAKE_AGY_MODELS_ERROR': '1'}
        quota = self.call('usage', '--format', 'json', env=env)
        self.assertEqual(quota.returncode, 0, quota.stderr)
        policy = self.call('policy', 'balanced', env={**env, 'AGY_MC_BIN': '/missing-agy'})
        self.assertEqual(policy.returncode, 0, policy.stderr)
        self.assertFalse(json.loads(policy.stdout)['policy']['require_three_rosters'])

    def test_non_git_and_oversize_fingerprints_are_not_clean_claims(self):
        snapshot = workspace.workspace_snapshot(self.workspace)
        self.assertEqual(snapshot['status'], 'unknown')
        self.init_repo()
        (self.workspace / 'large.bin').write_bytes(b'x' * (8 * 1024 * 1024 + 1))
        snapshot = workspace.workspace_snapshot(self.workspace)
        self.assertEqual(snapshot['status'], 'partial')
        self.assertIn('skipped', snapshot['paths']['large.bin']['fingerprint'])

    def test_renames_newlines_staged_changes_and_external_diff_not_executed(self):
        self.init_repo()
        self.git('mv', 'user.txt', 'renamed\nfile.txt')
        (self.workspace / 'renamed\nfile.txt').write_text('staged and unstaged\n')
        marker = self.root / 'external-diff-ran'
        script = self.root / 'external-diff'
        script.write_text('#!/bin/sh\ntouch "' + str(marker) + '"\n')
        script.chmod(0o700)
        self.git('config', 'diff.external', str(script))
        snapshot = workspace.workspace_snapshot(self.workspace)
        self.assertEqual(snapshot['status'], 'ok', snapshot)
        self.assertIn('renamed\nfile.txt', snapshot['paths'])
        self.assertEqual(snapshot['paths']['renamed\nfile.txt']['original_path'], 'user.txt')
        self.assertIsNotNone(snapshot['staged_diff_sha256'])
        self.assertFalse(marker.exists())


if __name__ == '__main__':
    unittest.main()

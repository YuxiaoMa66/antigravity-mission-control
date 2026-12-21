# AGY runtime diagnostics

Use this reference before a first run in a new environment, after a wrapper error, or before deciding whether a retry is justified.

## Classify the failure

1. Confirm `command -v agy`, `agy --version`, and `agy models`. A model-list success does not prove that generation is authorized for the current account.
2. Inspect the wrapper's stderr. The private evidence directory holds provider stderr in `stderr.log` and the provider log in `agy.log` when available. Start with the relevant lines. Successful runs omit routine provider messages from the terminal. Do not rely on a generic `Agent execution terminated due to error` message when a log contains a more specific cause.
3. Distinguish the result shape:
   - `SUCCESS` with a response: worker produced output; inspect the workspace independently.
   - AGY printed `print timeout after ... with turn in progress`: the turn was cut short. The wrapper then runs one no-tools wrap-up turn in the same conversation (300 s) that asks the worker to report what it already did. A recovered run is `done_with_warnings` with `recovered after timeout_while_working` (or `stuck_tool`): the report may list unfinished parts, so check them. If the wrap-up also fails, the run fails with exit 124; the error's `failure_kind` is `timeout_while_working` (model still working; `progress` shows completed steps and output tokens) or `stuck_tool` (`stuck_step` names the tool step AGY was waiting on). Narrow the task, or retry once with a larger `--timeout-seconds`.
   - An AGY error marked `"retryable":true` (dropped model stream, broken pipe): the wrapper resumes the same conversation once. A recovered run is `done_with_warnings` with `recovered after network_retryable`; a second failure keeps AGY's exit code with `failure_kind: network_retryable`.
   - exit 5: the workspace changed during a `plan` run. AGY does not enforce plan mode, so treat the listed paths as unapproved edits: inspect them and tell the user before keeping or reverting anything.
   - a nonzero AGY exit code: worker failed, whatever the stream says; any partial response stays in the printed steps and in the full stream (`stream.jsonl` in the run's evidence directory; for a background job, `stdout_path`) as evidence only.
   - non-success with an empty response, or any status other than `SUCCESS` and `ERROR`: worker failed; do not claim partial completion.
   - `SUCCESS` with an empty response: `done_with_warnings`; nothing was delivered, so inspect the workspace and the diagnostics before reusing the run.
   - `ERROR` with a response and a zero exit code: `done_with_warnings`, the only non-fatal failure; deliver the response, surface the warning, and verify it independently.

The wrapper starts in standard permission handling. If the confirmed roster needs unrestricted tool access, obtain the separate explicit confirmation, create an approval with `--permission-profile unrestricted --unrestricted-confirmed`, then run with `--unrestricted --approval-file <manifest>`. Never infer this from workspace trust or silently fall back to unrestricted after a denial.

AGY 1.2 nests the outcome one level down: `{"event": "result", "result": {"status": ..., "conversation_id": ...}}`. The wrapper flattens it before judging, so `status` and `conversation_id` are read from either shape.

## Common classes

- `operation not permitted`, `bind`, hidden OAuth state, or a false authentication failure: the harness sandbox may be blocking AGY's localhost language server or credential access. If unrestricted execution has been separately approved, use the wrapper's explicit unrestricted profile; otherwise run the approved command outside that sandbox or ask the user for the specific access. Do not retry the same sandboxed command or add a blanket bypass implicitly.
- `403`, `PERMISSION_DENIED`, or a pre-invocation authorization failure: treat it as an account/service permission problem unless the diagnostic clearly identifies a local sandbox. Do not change the prompt or silently switch models. Ask the user to refresh/login or confirm model/service entitlement, then rerun the same approved roster only after the environment changes.
- Expired authentication: ask the user to complete the interactive AGY login flow. Do not expose tokens or copy credential files.
- Unknown or unavailable model: rerun `agy models`, stop, and reconfirm the affected roster entry before changing the model.
- Soft-denied tool permission after trust: treat the run as failed. The host agent may perform the safe in-scope check directly; do not infer that workspace trust authorizes unrelated commands.
- Timeout: the default turn limit is 1800 s for an implementer and 1200 s for other roles. When even the automatic wrap-up failed, inspect whether useful output or edits exist, then retry at most once with a larger timeout or a narrower task. Use the exact prior conversation id when a continuation is appropriate.
- Do not guess a cause the diagnostics do not name: AGY refreshes its short-lived login token by itself, so a token expiry time in the log is not by itself an authentication failure.

## Retry rule

Retry only when the diagnostic names a transient timeout or the user has corrected the named environment/authentication issue. Do not retry with a different role, model, permission profile, workspace, or scope without roster reconfirmation. Preserve the original error and the exact corrective condition in the final report.

# AGY job lifecycle

Use the job mode when a worker may run longer than the current turn, when several read-only workers should proceed independently, or when the user explicitly asks for background execution. Keep editing workers serial in one workspace; the wrapper rejects a second active `accept-edits` job for the same canonical workspace.

## Start

Add `--background` to an otherwise fully approved `run` command:

```bash
agy-mc run \
  --strategy A \
  --role planner \
  --model <approved-model> \
  --approval-file /private/approval.json \
  --cwd /absolute/path/to/project \
  --prompt-file /tmp/agy-prompt.txt \
  --mode plan \
  --background
```

The command returns JSON with `job_id`, role, model, workspace, result path, log path, approval identity, and a `collect` command whose timeout covers the worker's full limit. Without `--timeout-seconds`, the turn limit is 1800 s for an implementer and 1200 s for other roles. It still performs all normal preflight checks before queuing the worker. `--background` does not bypass signed approval validation, exact model validation, pre-existing exact workspace trust, or the separate unrestricted profile.

## Collect

Collect one job or a group of independent jobs in one command. The worker's answer is in `payload.response`; a `review` card lists changed files and observed checks ([how to read it](lean-host.md#accept)). Inspect `stdout_path` only for diagnostics. A legacy result may instead point to its original JSON via `result_path`.

```bash
agy-mc wait <job-id> --timeout 3990s
agy-mc wait <job-a> <job-b> --timeout 15m
```

A single ID returns the usual job object. Multiple distinct IDs share one deadline and return `results` in request order and a list of unfinished IDs in `pending`. Inspect all returned results, including errors. If any jobs are pending, exit 2 takes priority and the next wait takes **only those IDs**. Once all jobs finish, failures take priority over cancellation. Do not fetch a completed answer again. Use `result <job-id> --full` only to inspect the original stored JSON, which can include a large legacy stream.

Exit codes are machine-readable:

- `0` — completed, including `done_with_warnings`;
- `2` — still running when this wait budget expired; wait again for unfinished jobs only;
- `3` — worker error or crash;
- `4` — canceled;
- `1` — invalid or unknown job request.

Use `status` for a snapshot, `result` to reprint a terminal result, and `cancel` only when the user or the approved workflow calls for stopping the worker:

```bash
agy-mc status [<job-id>]
agy-mc status --limit 20 --state running --state canceling
agy-mc result <job-id>
agy-mc cancel <job-id>
agy-mc continue <job-id> \
  --prompt-file /tmp/agy-follow-up.txt \
  --approval-file /private/follow-up-approval.json
```

`status` with no job id lists every job; `--limit N` keeps only the N most recently started, and repeatable `--state` keeps only the named states.

`continue` reuses only the exact role, model, workspace, mode, and AGY conversation recorded by the selected completed job. A new prompt requires a new bound approval; alternatively call `run --conversation <exact-id> --approval-file <new-manifest>`. Job specs, logs, prompts, and result envelopes live under `${XDG_STATE_HOME:-~/.local/state}/antigravity-mission-control/jobs` by default, not in the target repository. Treat the result envelope as evidence to inspect, not as proof that acceptance criteria passed; the host agent still reads changed files and runs the relevant checks.

Editing runs use an OS-level non-blocking lock keyed by canonical workspace. Background workers inherit the lock descriptor, so simultaneous launchers cannot pass a scan race. `cancel` transitions through `canceling`, waits for TERM, escalates to KILL, and reports `canceled` only after confirmed exit; otherwise it records `cancel_failed`. Launch, cancel, worker completion and status refresh update a job under a short per-job lock, so a cancel cannot be overwritten by a late launcher. If the cancel command itself is interrupted, the next `status` or `wait` resolves `canceling` from the worker's exit: its own result if it wrote one, otherwise `canceled`.

## Prune

```bash
agy-mc prune --older-than 7d
agy-mc prune --older-than 7d --yes
```

`--older-than` takes a duration (`ms`, `s`, `m`, `h`, or `d`, e.g. `12h` or `7d`). Prune deletes only jobs whose status is `done`, `done_with_warnings`, `error`, `crashed`, `cancel_failed`, or `canceled` and whose `finished_at` is older than the cutoff. It keeps unfinished jobs, jobs with a live `pid` or `launcher_pid`, and jobs with an unknown, missing, or unparseable status or `finished_at`; it never follows symlinks. Without `--yes` it is a dry run that prints a JSON report of what it would remove; with `--yes` it prints what it removed and skipped.

## Workspace evidence

Each new run records private `before.json`, `after.json`, `delta.json` and `dispatch.json` outside the project. Background jobs expose `evidence_path`; foreground runs print `amc_evidence` on stderr. A canceled or killed run may have only its before snapshot. Git evidence includes HEAD, staged/unstaged diff hashes and fingerprints of changed paths, including untracked files. It does not store full file contents. Fingerprints are capped at 5000 paths, 8 MiB per file and 64 MiB total; omissions are labelled. With `approve --owns <path>`, snapshots also list files inside that scope that Git ignores, or every file there when the workspace has no Git repository. These are compared by size and modification time; `.git`, `__pycache__` and `node_modules` are left out, and a scope over 20000 files is skipped with a limitation. Each run saves the card as `review.json`. Concurrent writers and submodule contents require direct inspection. `acceptance: not_evaluated` remains true even when provider execution succeeds.

Use the collect command returned by the launcher (`agy-mc wait ...`), independent of the current working directory. A wait timeout is only an observation timeout. For continuation approvals and correction limits, read [approvals](approvals.md).

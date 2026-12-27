# Reference

[English](REFERENCE.md) · [简体中文](REFERENCE.zh-CN.md)

## Command map

| Command | Purpose |
|---|---|
| `doctor [--probe-latency]` | Verify AGY access and private state, list enabled MCP servers, and optionally measure a minimal headless turn |
| `models` | Discover exact current model IDs |
| `usage [--watch]` | Sanitized quota snapshot or live terminal view |
| `workspace` | Inspect or separately grant exact workspace trust |
| `approve` | Create a signed, expiring run approval |
| `select` | Produce proposal candidates for A/B/C rosters |
| `run` | Execute one foreground or background worker |
| `status [job-id] [--limit N] [--state S ...]`, `wait`, `result` | Observe and collect jobs |
| `cancel` | Confirmed TERM/KILL cancellation |
| `continue` | Continue one exact recorded conversation |
| `prune --older-than DURATION [--yes]` | Delete finished jobs older than a duration |
| `skill` | Install, update, inspect or recoverably uninstall the Skill (`--host auto\|codex\|claude\|all`) |

## Collect jobs

`agy-mc wait JOB_A JOB_B --timeout 15m` uses one shared deadline. One ID returns the usual object. Multiple distinct IDs return completed `results` in request order and unfinished IDs in `pending`. Exit 2 takes priority while any job is unfinished. Inspect the returned results and wait only for pending IDs. Once all jobs finish, failures (3) take priority over cancellation (4). Success and warnings return 0. Duplicate IDs are collected once.

Read `payload.response` for the answer. Routine successful provider diagnostics stay in the evidence directory in `stderr.log` and `agy.log` when present. Legacy results point to their original record via `result_path`. Use `agy-mc result JOB --full` to see the stored record including legacy stdout. Logs and streams can contain sensitive data.

## Job states and exit codes

| State | Exit | Meaning |
|---|---:|---|
| `starting`, `running`, `canceling` | 2 | Incomplete; observe again |
| `done`, `done_with_warnings` | 0 | Provider execution finished; acceptance still belongs to the host agent |
| `error`, `crashed`, `cancel_failed` | 3 | Infrastructure or execution failure |
| `canceled` | 4 | Process exit confirmed after caller cancellation |

Job evidence is stored outside target repositories. Results retain provider output and diagnostics and may contain sensitive project content.

`status` with no `job-id` lists all jobs, filtered by `--limit N` (the N most recently started) and `--state` (repeatable; keep only these states).

`prune --older-than DURATION` (a duration like `12h` or `7d`, in `ms`/`s`/`m`/`h`/`d`) deletes only jobs whose status is `done`, `done_with_warnings`, `error`, `crashed`, `cancel_failed`, or `canceled`, and whose `finished_at` is older than the cutoff. It keeps unfinished jobs, jobs with a live `pid` or `launcher_pid`, and jobs with an unknown, missing, or unparseable status or `finished_at`. Without `--yes` it is a dry run: it reports what it would remove without deleting anything.

## Workspace serialization

Foreground and background `accept-edits` runs acquire a non-blocking OS `flock` keyed by SHA-256 of the canonical workspace. A background launcher transfers the inherited file descriptor to its worker; the lock is released automatically when that worker exits. `plan` jobs do not take the edit lock. AGY does not enforce `plan` mode as read-only: real plan workers have created files. So Mission Control compares the Git snapshots after every `plan` run, and a run that changed the workspace fails with exit 5 and lists the changed paths. Non-Git workspaces have no snapshot and cannot be checked.

## Approval manifests

`approve` creates `agy-mc-approval.v1` with a machine-local HMAC-SHA256. It binds strategy, role, exact model, canonical workspace, prompt SHA-256, AGY mode, permission profile, non-high Gemini exception, conversation, write scope and expiration. Maximum validity is 24 hours.

The signing key is created at `${XDG_STATE_HOME:-~/.local/state}/antigravity-mission-control/approval.key` with mode `0600`. A manifest copied to another machine does not validate. This proves local integrity after creation; it does not prove that a human actually approved the command, so the durable project decision log remains authoritative.

## Environment overrides

| Variable | Purpose |
|---|---|
| `AGY_MC_BIN` | Exact AGY executable |
| `AGY_MC_SETTINGS_PATH` | AGY settings JSON |
| `AGY_MC_STATE_ROOT` | Mission Control state root |
| `AGY_MC_JOB_ROOT` | Job evidence root |
| `CODEX_HOME` | Codex home used for Skill deployment |
| `CLAUDE_CONFIG_DIR` | Claude Code config directory used for Skill deployment (default `~/.claude`) |
| `XDG_STATE_HOME` | Standard state parent |
| `NO_COLOR` | Disable npm terminal colors |

Legacy `AGY_ORCHESTRATOR_BIN` and `AGY_ORCHESTRATOR_JOB_ROOT` remain fallback aliases for migration.

## Quota schema

`agy-mc-usage.v1` returns `status`, `source`, `fetched_at`, normalized `groups`, and safe `errors`. Each bucket has `id`, `name`, `window`, `remaining_fraction`, `remaining_percent`, `reset_time`, and `disabled`. Errors never expose raw AGY stderr.

## Permission boundaries

Exact workspace trust is a separate `workspace --grant --trust-approved` operation. It refuses filesystem root, the home directory, and matching `deny` or `ask` rules. Unrestricted execution requires its own approval profile and is never inferred from trust.

## Policy, follow-ups and workspace evidence

`policy [strict|balanced]` reports the effective settings without calling AGY. New `approve` manifests bind the policy. Strict root approvals require `--three-rosters-presented`; balanced roots still require `--confirmed`, exact models and separate unrestricted authorization. Choose balanced only with the user's approval.

Use `approve --correction-of <job-id>` for corrections or `--follow-up-of <job-id>` for ordinary in-scope follow-ups, preserving the parent's exact assignment, policy and conversation. Corrections increment a recorded chain counter; a third correction is rejected. Follow-ups retain the count. A newly approved task is required when the scope changes. Flags record the caller's assertion, not proof of human approval; lineage does not enforce a global call budget. Legacy manifests/boolean runs remain uncounted for migration.

A run prints a short stream: the init and result events when the turn answered, otherwise one line per step with tool output reduced to its length. AGY's full event stream is saved as `stream.jsonl` in the run's evidence directory; background results point to it with `stdout_path`. Run evidence records private before/after Git snapshots, changed-path fingerprints and staged/unstaged diff hashes outside the project, with paths available in background job results and foreground stderr. The original signed prompt remains intact; observed context is appended and both prompt hashes are recorded. Missing/oversized evidence and snapshot timeouts are explicit limitations. A killed job can lack its after snapshot. Evidence is not a per-file sandbox or automatic ownership/acceptance proof. Provider success retains `acceptance: not_evaluated` in background results.

`approve --owns PATH` (repeatable, `accept-edits` only) declares the approved write scope inside `--cwd`. Snapshots then also cover files in that scope that Git ignores, compared by size and modification time; `.git`, `__pycache__` and `node_modules` are left out. The scope is told to the worker and is not a sandbox. Corrections keep it, and follow-ups inherit it unless given a new one.

Jobs return a `review` card, saved as `review.json`: `counts`, `files` (at most 40; `files_omitted` counts the rest), `outside_owned`, `head_changed`, `limitations`, and `checks_observed`, the last eight test-like commands with the exit code and last output line AGY recorded. A pipe or a trailing `exit 0` can hide a failure behind exit code 0; `reports_failure` marks last lines that name one.

See [approval workflow](../references/approvals.md) and [job lifecycle](../references/job-lifecycle.md) for exact commands and evidence limits.

# Changelog

## 1.1.0 - 2026-12-27

- Lean host mode (`references/lean-host.md`), optional and asked together with each new roster choice; standard stays the default. AGY explores, plans, edits and tests, and an independent AGY reviewer writes its own tests; the host sets the goal, waits once and accepts from the review card, key diffs and one or two decisive checks. In a small live test (three-stage task, five-file project, medium effort, two runs per arm on each host), lean mode used 37.0% less estimated host cost with Claude Code (Opus 5.6) and 37.8% less with Codex (`gpt-6.3-astra`) than the v1.0.1 default flow; single runs ranged from 30.9% to 43.3%. One expensive default run raised the Claude figure; against the cheaper default run it was 23.9%. AGY token use stayed within about 5%, and Codex runs took 13% longer. The rules were tuned on this same task, and the project was too small to show the effect of delegated exploration. [Measurements](docs/benchmarks/v1.1.0.json).
- `approve --owns PATH` binds the approved write scope into the manifest. Changes there are recorded even when Git ignores the path, and writes elsewhere are flagged. Before, work in an ignored folder could leave evidence with no changed paths.
- Jobs return a `review` card with changed files, evidence limits and the test commands AGY recorded with their exit codes. Checks that exit 0 but report a failure are marked. The card replaces the raw delta in the host's copy of stderr.
- The `collect` command from `run --background` covers the worker's full limit instead of 300 s. Claude Code host notes use a background wait, which resumes the session when the job ends.
- Fix: under a host sandbox that blocks signals between commands (Codex `workspace-write`), `wait` and `status` reported a running background job as `crashed` while its worker kept editing. A permission error now counts as a live process.
- Verified on 2026-12-27: `scripts/real_agy_check.py` from the working tree against AGY 1.6.4 with `gemini-helium-high`: one full run, 20/20.

## 1.0.1 - 2026-12-21

- Collecting a worker's answer no longer puts AGY's raw event stream into the host's context. Across 280 local jobs the stream was a median 179 KB, almost all of it text-delta and tool-output events.
  - `run` prints a short stream: init and result when the turn answered, otherwise one merged line per step with tool output reduced to its length. The full stream is saved as `stream.jsonl` in the run's evidence directory.
  - Background results carry one copy of the answer in `payload.response` and point to the stream with `stdout_path`. Older job files stay intact; `wait` and `result` project them the same way, and `result JOB --full` prints the stored record.
  - On a clean success, routine provider stderr and logs stay in private evidence (`stderr.log`, `agy.log`). Warnings and failures still surface diagnostics.
- A single `wait jobA jobB ...` collects several jobs against one deadline. On timeout, retry only the IDs in `pending`.
- Codex host notes say how to wait: one long wait matched to the shell deadline, no short polling loops.
- Measured on 2026-12-21 with Codex CLI 0.179.0 and AGY 1.6.1 (Gemini Helium High), estimated at OpenAI Standard rates; the measured 1.0.1 package hash matches this release's source:
  - [Live development comparison](docs/releases/v1.0.1.md#live-development-comparison): the result returned to the host fell from 47,292 to 4,736 bytes and mean estimated Codex credits from 6.53 to 4.18 per task (36%). All four implementations passed the same 25 checks. [Measurements](docs/benchmarks/v1.0.1.json).
  - [Three-stage development benchmark](docs/releases/v1.0.1.md#three-stage-development-benchmark), one AGY conversation per task: mean estimated Codex credits fell from 19.91 to 10.99 (44.8%) across two runs per version. All four passed the same stage checks. [Measurements](docs/benchmarks/v1.0.1-multiturn.json).
  - On the same three-stage task, [Codex working alone vs. v1.0.1](docs/releases/v1.0.1.md#codex-working-alone) averaged 14.29 vs. 10.99 estimated Codex credits: delegation saved 23.1% of host credits and took 51.5 seconds longer on average. Gemini usage is separate. [Measurements](docs/benchmarks/v1.0.1-vs-codex.json).
- Verified on 2026-12-21: `scripts/real_agy_check.py` from the release source against AGY 1.6.1 with `gemini-helium-high`: one full run, 19/19.

## 1.0.0 - 2026-12-21

- Execution moves to Gemini Helium, listed in AGY 1.5.29 as Hydrogen's successor: A, B scout and implementer, and C try Helium first, then Hydrogen, then Flash. B planning and review keep Neon, Carbon, Argon High.
- Execution routes accept slugs without a version number (`gemini-helium-high`); the Gemini High catch-all leaves Helium out of planning and review.
- Verified on 2026-12-21: `scripts/real_agy_check.py` from the release commit against AGY 1.5.29 with `gemini-helium-high`: one full run, 19/19.

## 0.9.2 - 2026-12-07

- Independent review stays on Gemini by default (separate conversation, different series under B); `--avoid-family` only on request or for high-stakes final acceptance. On 0.9.1 every review went to Claude, and one day of use emptied the Claude and GPT 5h quota window.
- The host checks `agy-mc usage` before proposing Claude or GPT: not at 0% or `unknown` in the 5h window, and only with explicit confirmation below 30% weekly.
- B no longer offers Claude Opus as a per-role alternative. Model selection code is unchanged.
- Verified on 2026-12-07: `scripts/real_agy_check.py` from the release commit against AGY 1.5.25 with `gemini-4-hydrogen-high`: one full run, 19/19.

## 0.9.1 - 2026-11-24

- B planning and review prefer Gemini 4 Neon High, then Carbon High, then Argon High; Argon, Gemini 3.8 Flash and GPT-OSS 120B leave AGY on 2026-11-30.
- A and B fallbacks to non-Hydrogen Gemini High use the same Neon, Carbon, Argon order instead of slug order.
- Orchestrator slugs are never proposed automatically.
- Verified on 2026-11-24: `scripts/real_agy_check.py` from the release commit against AGY 1.5.16 with `gemini-4-hydrogen-high`: one full run, 19/19. A foreground run with `gemini-4-neon-high` also passes.

## 0.9.0 - 2026-11-13

- Prefer Hydrogen over Flash across A, B and C wherever Flash previously led. Keep Argon High first for B planning and review.
- Use exact live slugs and numeric version ordering. Keep approved C jobs on their pinned model while that slug remains available.
- Accept explicit Gemini XHigh selections under standard roster approval.
- Verified after release, on 2026-11-15: `scripts/real_agy_check.py` from the release commit against AGY 1.5.9 with `gemini-4-hydrogen-high`: one full run, 19/19.

## 0.8.0rc1 - 2026-10-19

- Pre-release (npm `0.8.0-rc.1` under `next`); stable stays 0.7.0. `scripts/real_agy_check.py` against AGY 1.4.2 with `gemini-3.8-flash-high`: two consecutive full runs, 19/19 each; a foreground run with `gemini-4-argon-high` also passes.
- Change: non-Flash Gemini High (today `gemini-4-argon-high`) replaces Pro High in strategies A and B. On the AGY 1.4.2 catalog, v0.7.0 could not propose Argon and B proposed `claude-opus-5-5-low`, because the Claude 5.5 variants share one version number.
- Change: B planner and reviewer try non-Flash Gemini High, then Claude Opus, then Claude Sonnet; the routing reference asks the host to offer a per-role Argon/Opus choice when both are available. B scout now follows the implementer order (Flash first; Sonnet before Opus).
- Change: Claude `-low`/`-medium` variants are left out of automatic proposals; they can still be pinned.
- Fix: `scripts/real_agy_check.py --model` runs non-Flash-High models under strategy B instead of being refused by strategy C.

## 0.7.0 - 2026-10-13

- Stable release of 0.7.0rc1. On rc1, one project ran 47 real jobs with no failures and no timeouts. `scripts/real_agy_check.py` against AGY 1.3.4 with `gemini-3.8-flash-high`: two consecutive full runs, 19/19 each (an earlier run on a bad network was 18/19; see the release notes).
- New: every dispatch ends with a one-line working note asking the worker to read large files by line range and re-read only the changed range after an edit; rc1 implementers still re-read the same 30-80 KB file whole 16-17 times in one turn.
- Docs: role contracts ask for jobs that fit the turn limit; host notes say macOS pauses the turn timers while the Mac sleeps; the collaboration protocol says parallel jobs need their own budget.

## 0.7.0rc1 - 2026-10-09

- Pre-release (npm `0.7.0-rc.1` under `next`); stable stays 0.6.1. `scripts/real_agy_check.py` against AGY 1.3.2 with `gemini-3.8-flash-high`: 19/19.
- Change: the default turn limit is 1800 s for an implementer and 1200 s for other roles, instead of 600 s. In 113 real jobs on one project, all 17 AGY print timeouts used the 600 s default while the worker was still producing output; successful first-run implementers took 900-1700 s.
- New: when AGY's print timeout cuts a turn short, the wrapper runs one no-tools wrap-up turn in the same conversation and returns that report as `done_with_warnings`. In the same project, hosts did this by hand about 15 times and each wrap-up returned in 40-220 s.
- New: an AGY error marked `"retryable":true` (dropped stream, broken pipe) resumes the same conversation once.
- New: failed results carry `failure_kind` (`timeout_while_working`, `stuck_tool`, `network_retryable`), and timeout errors report `progress` (completed steps, output tokens).

## 0.6.1 - 2026-09-30

- Stable release. `agy-mc doctor` now tells you why AGY starts slowly. Job behavior, routing and the Skill workflow are unchanged. `scripts/real_agy_check.py` against AGY 1.2.14 with `gemini-3.8-flash-high`: two consecutive full runs, 19/19 each.
- New: `agy-mc doctor` lists enabled AGY MCP servers and `--probe-latency` measures one minimal Gemini Flash High turn. On AGY 1.2.14, a hung MCP server delayed a trivial headless call to 67 s from 5 s; `agy -p` waits for configured MCP servers to connect or time out.
- Verified on AGY 1.2.14: after the stuck MCP daemon was restarted a foreground run took 6.1 s instead of 65-69 s. An earlier full run while the daemon was stuck failed 5 scenarios: 4 were AGY exit 3 errors while the account was being switched, and one was a 60 s test timeout, now 120 s. No other AGY change between 1.2.9 and 1.2.14 affected Mission Control; `--json-schema` now rejects a schema whose root is not an object, and Mission Control passes the schema file through unchanged.

## 0.6.0 - 2026-09-23

- Stable release. Job listings and cleanup are easier to operate, and malformed status data no longer crashes commands. `scripts/real_agy_check.py` against AGY 1.2.9: full runs 18/19, 17/19, 17/19; all failures AGY-side (one print timeout, two 503 `UNAVAILABLE` responses), and each failing scenario passed on rerun.
- New: `agy-mc status --limit N` and repeatable `--state` filter the job list by recency and state.
- New: `agy-mc prune --older-than DURATION [--yes]` deletes finished jobs (`done`, `done_with_warnings`, `error`, `crashed`, `cancel_failed`, `canceled`) whose `finished_at` is older than the cutoff; it keeps unfinished jobs, jobs with a live pid, and jobs with an unknown or unparseable status or `finished_at`, never follows symlinks, and is a dry run unless `--yes` is given.
- New: `agy-mc wait --timeout` also accepts `d` (days), alongside `ms`, `s`, `m`, and `h`.
- Fix: model discovery waits up to 90 seconds, and usage snapshots default to 45 seconds, because AGY 1.2.9 can take about a minute to list models.
- Fix: a job whose `job.json` or `result.json` holds a malformed `status` (not a known status string, or a `result.json` that is not an object) crashed `agy-mc status`, `status <id>`, `wait`, `cancel` and `prune`. A stale job with such a result, or a `result.json` with no `status`, now resolves to `crashed`, a malformed status is never written into `job.json`, and every command that reads malformed job metadata reports it as an error.

## 0.5.0 - 2026-09-22

- Stable release (npm `0.5.0` on `latest`) of the module split and every fix from the v0.4.2 release candidates; rc3 was not published on its own. Runtime routing is unchanged.
- New: `scripts/real_agy_check.py`, an acceptance suite with 19 scenarios that runs the installed AGY CLI through Mission Control. It needs no fake, keeps job state in a temporary directory and removes the trust it grants. `docs/RELEASING.md` requires a clean run before a stable release. 19 of 19 pass against AGY 1.2.8 with `gemini-3.8-flash-high`.
- Change: `done_with_warnings` now also covers a `SUCCESS` with an empty response. A nonzero exit, an `ERROR` without a response, an unknown status and AGY's print timeout are failures.
- Fix: the workspace note appended to every worker prompt included the path of Mission Control's private evidence and asked the worker to inspect diffs. Real workers sometimes spent the whole turn reading job files and hit the timeout. The note is now sent only when the workspace has pre-existing changes, lists only those paths, and names no private path.
- Change: a `--json-schema` run whose response is not a single JSON document is `done_with_warnings`; a print-timeout error carries `stuck_step`, the tool step AGY was still waiting on.
- Fix: AGY does not enforce `plan` mode; a real plan worker created a file. A `plan` run whose Git snapshots differ now fails with exit 5 and lists the changed paths (previously a clean success, documented as read-only).
- Behavior note: jobs recorded before 0.5.0 carry `conversation_id: null` when they ran on AGY 1.2, so they cannot be continued. New jobs can.

## 0.4.2rc3 - 2026-09-22

- Release candidate, not published on its own: its changes ship in 0.5.0. Third candidate of the module split, with fixes from a review of rc2.
- Fix: a nonzero AGY exit code was reported as success when the stream carried an `ERROR` result with a partial response, and an `ERROR` result without a response or `error` field returned 0. A nonzero exit now always fails and keeps the partial response as evidence; only SUCCESS, or a result event with no status and no error, succeeds; `done_with_warnings` requires a clean exit and a response.
- Fix: launch, cancel, worker completion and `refresh_job` re-read and write `job.json` under a per-job `flock`, so a cancel between the launcher's read and write is no longer overwritten with `running`.
- Fix: a `canceling` job whose cancel command was interrupted after the worker exited stayed `canceling` forever. `refresh_job` now resolves it to the worker's own result, or to `canceled` with a result file.
- Fix: AGY 1.2 nests the result envelope (`{"event": "result", "result": {...}}`). `status` and `conversation_id` were read from the top level only, so a nested `ERROR` was judged a success and every real job recorded `conversation_id: null`, which made `agy-mc continue` unusable. The parser now flattens both shapes.
- Fix: AGY's print timeout cuts the turn but still reports `SUCCESS` with an empty response and exit 0; it is now a failure with exit 124. A `SUCCESS` with no response is reported as `done_with_warnings`.
- CI: lifecycle tests on macOS; npm tests on Node 18 and 20 with a packed-tarball install.

## 0.4.2rc2 - 2026-09-22

- Pre-release (npm `0.4.2-rc.2`, published under the `next` tag; `latest` stays on 0.4.1). Second candidate of the module split, with fixes from a review of rc1.
- Fix: a background worker whose run failed (for example a soft-denied permission, exit 3) was labeled `done_with_warnings` with exit 0 whenever the relayed AGY stderr contained that status text. The label now requires a successful exit.
- Fix: workspace trust, `approve` and `run` refused only `/` and HOME. Ancestors of HOME such as `/Users`, and the system temp roots, are now refused as broad workspaces.
- Fix: a job left in `starting` by a launcher that died before the worker started is now marked `crashed` instead of blocking `wait`; jobs record `launcher_pid`. A cancel that lands during launch is no longer overwritten with `running`, and the unrecorded worker is stopped.
- Change: `agy-mc skill uninstall` refuses a target without the `.agy-mc-install.json` marker unless `--force` is given, matching install and update. The npm bootstrapper checks every target before changing anything, so `uninstall --host all` can no longer remove one Skill and then stop with the runtime left behind; it forwards `--force`.
- Internal: remove split leftovers (dead `trust_added` branch, `parse_child_payload` alias, duplicate settings writer and usage error envelopes); `common.VERSION` now derives from `__version__`, and atomic JSON writes set the final mode before the rename.

## 0.4.2rc1 - 2026-09-21

- Pre-release (npm `0.4.2-rc.1`, published under the `next` tag; `latest` stays on 0.4.1). Split the 1938-line `antigravity_mission_control/cli.py` into `common`, `routing`, `workspace`, `jobstore`, `approvals`, `usage`, `skill` and `jobs` modules; `cli.py` keeps `doctor`, the argument parser and `main`. No behavior change: `--help` output is byte-identical and every definition is AST-equal to the original apart from the two places that name `cli.py` for worker launch.
- Background workers are still re-run by path, not with `-m`, because their working directory is the user's workspace and `-m` would put it first on `sys.path`. `cli.py` gains a `__package__` shim so its relative imports resolve when it runs as a script.
- Tests patch module state where it is read: `JOB_ROOT` lives only in `jobstore`, `SETTINGS_PATH` in `workspace` and `APPROVAL_KEY_PATH` in `approvals`.

## 0.4.1 - 2026-09-21

- Fix npm `uninstall`: with no managed Skill found it errored out and left the runtime behind (regression in v0.4.0); it now removes the runtime and CLI link again.
- Fix npm `status`: an unrelated host's config directory that is a symlink outside HOME no longer aborts it.
- Narrow the Claude Code allowlist advice in `references/host-notes.md` from `Bash(agy-mc *)` to read-only subcommands, because the broad rule would auto-approve `approve`, `run` and `workspace --grant`. Document that allow rules need every part of a `&&`/`;`/`|` chain to match, and that sandboxed state writes belong in `sandbox.filesystem.allowWrite`. Checked against the Claude Code permissions and sandbox documentation.
- Regression tests for both npm fixes. No routing, approval or worker-execution changes.

## 0.4.0 - 2026-09-21

- Run the Skill in Claude Code as well as Codex: one host-neutral Skill, deployed to `${CLAUDE_CONFIG_DIR:-~/.claude}/skills` or `${CODEX_HOME:-~/.codex}/skills`.
- Add `--host auto|codex|claude|all` to `agy-mc skill` and the npm bootstrapper. `auto` (default) targets every host whose config directory exists; existing Codex installs keep their paths, marker file and `CODEX_HOME` behavior.
- Add `CLAUDE_CONFIG_DIR`, per-host recoverable backups, and a per-host `status` listing. `agents/openai.yaml` is copied for Codex only.
- Rewrite Skill prose from "Codex" to "host agent" and add `references/host-notes.md` (roster choice with `AskUserQuestion`, `--background` plus bounded `wait`, minimal `Bash(agy-mc *)` allowlist).
- `agy-mc doctor` warns when an installed Skill is older than the CLI.
- No routing, approval or worker-execution changes.

## 0.3.1 - 2026-09-18

- Publish the coordinated GitHub tag, GitHub Release and npm package for the corrected stable handoff.
- Replace stale Git-source installation instructions with `npx antigravity-mission-control@latest install` and an explicit `@0.3.1` pin.
- Keep Codex as the acceptance authority and make that boundary explicit in the copy-ready agent prompt.
- Synchronize runtime versions, current release assets, bilingual documentation and release checks; no routing behavior changes.

## 0.3.0 - 2026-09-18

- Make A lightweight and Flash-first, with lower Flash intensity for low-risk roles and GPT models last.
- Make B quality-first while routing implementers to Gemini Flash before other providers; retain cross-family review when available.
- Make C reuse B's quality objective while routing every AGY role to the newest Gemini Flash High model.
- Keep exact-model approval and the separate non-High Gemini confirmation boundary.
- Refresh the repository visuals with a graphite, off-white and safety-orange operational control-board system.
- Update the terminal preview, interface plates, bilingual documentation and release cover to the v0.3.0 routing model.

## 0.2.0 - 2026-09-06

- Route quota and existing-job requests directly without starting a roster workflow.
- Bind effective strict/balanced policy to new signed approvals; require an A/B/C presentation assertion for strict root assignments.
- Preserve parent assignment and correction count across follow-ups; reject a third correction along a recorded chain.
- Capture private Git workspace baselines, changed-file fingerprints and diff hashes; inject bounded existing-change context and retain both prompt hashes.
- Keep provider completion separate from acceptance, and make collect commands independent of repository-relative launcher paths.
- Consolidate role contracts and document migration/enforcement limits; add isolated fake-AGY coverage.

## 0.1.0a4 - 2026-08-23

- Added a copy-ready Agent installation prompt to both READMEs.
- Explained the A recommended, B best-result and C Gemini Flash High routing strategies with use cases and tradeoffs.
- Added required roster-selection and roster-change confirmation formats to the collaboration protocol.
- Added two matching interface captures for selecting and revising a roster.
- Bound roster changes to explicit reconfirmation while preserving separate workspace-trust and unrestricted-permission approvals.

## 0.1.0a3 - 2026-08-23

- Made npm `install` idempotent when a managed Mission Control Skill already exists.
- Added an early unmanaged-target check so collisions cannot leave a partial Python runtime.
- Added regression coverage for both managed and unmanaged pre-existing Skill targets.
- Added four consistent interface captures for guided installation, live quota, bound approvals and background jobs.
- Expanded both READMEs with a truthful CLI interface gallery using sanitized examples.

## 0.1.0a2 - 2026-08-23

- Added an explicit `--install-agy` path backed by Google's official installer.
- Added interactive AGY detection and first-login guidance without reading OAuth state.
- Reworked the English and Chinese project pitch around a familiar Codex harness supervising fast AGY workers.
- Kept existing-AGY and new-AGY installation paths distinct for automation and auditability.

## 0.1.0a1 - 2026-08-23

- Renamed the project to Antigravity Mission Control.
- Added `agy-mc` packaging and retained the legacy script entrypoint.
- Added sanitized `usage` snapshots and real-time `--watch` mode.
- Moved worker prompts from process arguments to AGY stream-json stdin.
- Moved persistent job state out of shared temporary storage and enforced private permissions.
- Added runtime doctor, strict and balanced policy profiles, bilingual documentation, tests, and CI.
- Added HMAC-signed, expiring approval manifests bound to the exact run.
- Replaced scan-based edit serialization with an inherited OS-level atomic lock.
- Added TERM/KILL cancellation confirmation and fake-AGY lifecycle tests.
- Added recoverable Python Skill management and a dependency-free npm bootstrap.
- Added bilingual terminal UI, installation/reference/release documentation, logo, and terminal preview.
- Retained legacy approval assertions only as a documented Alpha migration path.

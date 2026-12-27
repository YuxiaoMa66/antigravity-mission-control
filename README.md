<p align="center"><img src="assets/logo/mission-control.svg" width="720" alt="Antigravity Mission Control"></p>

<p align="center"><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a></p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-4b5048" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Node.js-18%2B-6f756c" alt="Node.js 18+">
  <img src="https://img.shields.io/badge/AGY-tested_1.2.6-e6a15d" alt="AGY tested 1.2.6">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-8b9188" alt="MIT License"></a>
</p>

Policy-aware orchestration for the Antigravity CLI (`agy`): route work to exact models, bind approvals to the task, serialize editing workers, verify cancellation, and watch live quota. Your coding agent (Codex or Claude Code) remains responsible for acceptance.

<p align="center"><img src="assets/release-v1.1.0.svg" width="920" alt="Antigravity Mission Control v1.1.0 operational control board"></p>

> **v1.1.0** adds a lean host mode: AGY explores, plans, edits and tests, while the host sets the goal and accepts the result from a review card. See the [release notes](docs/releases/v1.1.0.md).
>
> Independent community project; not affiliated with Google or Antigravity.

## Hand this page to your agent

Paste the block below into Codex, Claude Code or another coding agent. GitHub adds a copy button to the code block.

```text
Open and read https://github.com/YuxiaoMa66/antigravity-mission-control before making changes.

1. Check whether `agy` is installed and signed in.
2. Show me the exact commands and target paths, then wait for my confirmation.
3. If AGY is ready, install the stable npm package with `npx antigravity-mission-control@latest install`; use `@1.1.0` when you need a pinned release. If AGY is missing, explain the official `--install-agy` option and ask for separate approval before using it.
4. Run `agy-mc doctor` and report the installed versions and paths.
5. Before delegating project work, show me the A/B/C roster choices with exact available model slugs and wait for my selection.

Treat workspace trust and unrestricted permissions as separate actions. Do not grant either one without my approval.

Keep yourself (the host agent) as the acceptance authority; AGY workers execute only within the approved scope.
```

The agent reads the same installation and security boundaries you see on this page, performs the checks, and reports the result. You do not need to translate the README into a chain of shell commands.

## See the flight deck

These illustrations show command excerpts and workflow summaries. Paths, IDs and quota values are examples, not live screenshots.

<table>
  <tr>
    <td width="50%"><img src="assets/interfaces/guided-install.svg" alt="Guided Mission Control installation showing exact targets"><br><sub><strong>Guided install.</strong> Exact targets and dependencies are shown before anything changes.</sub></td>
    <td width="50%"><img src="assets/interfaces/live-quota.svg" alt="Live quota terminal table with sanitized sample values"><br><sub><strong>Live quota.</strong> Watch model groups, windows, remaining quota and reset state.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/interfaces/bound-approval.svg" alt="Signed approval manifest in the terminal"><br><sub><strong>Bound approval.</strong> Model, role, workspace, prompt and expiry travel together.</sub></td>
    <td width="50%"><img src="assets/interfaces/background-job.svg" alt="Background worker status and wait commands"><br><sub><strong>Background control.</strong> Dispatch, inspect and collect durable jobs without confusing worker output with acceptance.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/interfaces/roster-selection.svg" alt="Agent conversation presenting A, B and C model rosters"><br><sub><strong>Roster selection.</strong> Compare complete roles, exact models and access before any worker starts.</sub></td>
    <td width="50%"><img src="assets/interfaces/roster-change.svg" alt="Agent conversation requesting confirmation for a roster change"><br><sub><strong>Change confirmation.</strong> See the approved value, proposal, reason and review impact before accepting a change.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/interfaces/workspace-evidence.svg" alt="Before and after workspace evidence"><br><sub><strong>Workspace evidence.</strong> Git baselines, changed-file fingerprints and explicit limitations.</sub></td>
    <td width="50%"><img src="assets/interfaces/correction-chain.svg" alt="Recorded correction count across follow-ups"><br><sub><strong>Correction history.</strong> Follow-ups retain the count; a third correction is rejected.</sub></td>
  </tr>
</table>

## Put the quota you already have to work

If your account includes a Google One AI plan or an eligible student offer, you may already have a year of Gemini access. That quota can sit idle while Antigravity's desktop client breaks your rhythm and its CLI never quite becomes home. Your coding agent has become muscle memory, but its allowance can vanish before lunch and a slow turn may take the scenic route. Helium is the default for fast execution.

Install Mission Control in the harness you already know, Codex or Claude Code. Let it act as product manager, supervising editor, and suspicious acceptance reviewer. Give the implementation tickets to Antigravity. The host agent defines scope, approves authority, inspects diffs, and runs the checks; AGY workers do the typing.

Bring your own eligible Google account and quota. Mission Control neither creates a subscription nor increases provider limits.

### What delegation costs your host agent

Handing work to AGY only saves host quota if collecting the result is cheap. Since v1.0.1, a collected job returns one copy of the answer; the full event stream and logs stay on disk. Measured with Codex on 2026-12-21:

| Per task, mean of two runs | v1.0.0 | v1.0.1 |
|---|---:|---:|
| Result returned to the host | 47,292 bytes | 4,736 bytes |
| Estimated Codex credits, one-stage task | 6.53 | 4.18 (−36%) |
| Estimated Codex credits, three-stage task | 19.91 | 10.99 (−45%) |

<p align="center"><img src="assets/charts/v1.0.1-lean-results.svg" width="920" alt="Host credits: 14.3 for Codex alone, 19.9 with v1.0.0, 11.0 with v1.0.1; result size 47.3 KB in v1.0.0, 4.7 KB in v1.0.1"></p>

On the same three-stage task, Codex working alone averaged 14.29 credits, so delegating through v1.0.1 used 23% fewer Codex credits and took about 50 seconds longer. These are small samples estimated at OpenAI Standard rates; they exclude Gemini usage and do not show actual subscription deductions. Details: [release notes](docs/releases/v1.0.1.md) and [measurements](docs/benchmarks/).

### Lean host mode

Lean mode is optional; standard is the default. Your agent asks which one to use when it presents a new roster, or you can ask for "lean mode" directly when its own quota matters most. AGY then explores and plans as well as implements, the host waits in one blocking call, and each job returns a review card: changed files, edits outside the approved scope, and the test commands AGY recorded with their exit codes. An independent AGY reviewer writes and runs its own tests. The host reads the riskiest diff and reruns one or two decisive checks. Roster choice, signed approvals and the editing lock stay the same.

<p align="center"><img src="assets/charts/v1.1.0-lean-mode.svg" width="920" alt="Estimated host cost: Claude Code $1.10 standard, $0.69 lean; Codex 26.8 credits standard, 16.6 lean"></p>

In a small live test (three-stage task, five-file project, medium effort, two runs per arm on each host), lean mode used 37.0% less estimated host cost with Claude Code (Opus 5.6) and 37.8% less with Codex (`gpt-6.3-astra`) than the v1.0.1 default flow; single runs ranged from 30.9% to 43.3%. One expensive default run raised the Claude figure; against the cheaper default run it was 23.9%. AGY token use stayed within about 5%, and Codex runs took 13% longer. The rules were tuned on this same task, and the project was too small to show the effect of delegated exploration. [Measurements](docs/benchmarks/v1.1.0.json).

### The control loop keeps the work on course

| Stage | Who owns it | Guardrail |
|---|---|---|
| Structure | Host agent | Converts the request into scope, constraints, acceptance criteria, and bounded roles |
| Choices | Host agent + you | Offers A/B/C model rosters and meaningful design alternatives; you select or revise the consequential choices |
| Execution | AGY workers | Plans and implements inside the approved objective without asking for permission on every harmless step |
| Supervision | Reviewer + host agent | Checks drift, evidence, tests, and delivery quality; the host agent accepts, corrects, or rejects the result |

The planner can choose its own route inside the approved objective. It surfaces alternatives when a choice changes scope, cost, reversibility, or product behavior. The reviewer receives the original brief and the real artifacts, so it can catch a polished answer that solved the wrong problem.

### What A, B and C mean

Mission Control discovers the current AGY model catalog before proposing a roster. Each proposal names the executor, exact model slug, role, filesystem scope and execution profile. You choose one before dispatch.

| Strategy | Team design | Best fit | Tradeoff |
|---|---|---|---|
| A: Lightweight | Prefers role-appropriate Helium effort with Hydrogen and Flash fallback. | Routine development, bounded changes and quota-aware work | Lower cost and latency, with fewer independent model passes |
| B: Quality-first | Prefers Neon High, then Carbon High, for planning and review; Claude Opus only on request. Prefers Helium High for scouting and implementation. | Ambiguous design, large changes, security-sensitive work and costly mistakes | More quota and time in exchange for deeper planning and independent checking |
| C: Quality-first Gemini High | Uses Helium High for every AGY role, with Hydrogen High and Flash High fallback. | Quality-focused Gemini work with consistent, fast routing | Review diversity comes from separate conversations and host verification because all AGY calls share one model family |

These strategies are routing rules, not permanent model lists or benchmark rankings. Mission Control reads `agy-mc models` at run time and pins the exact slug you approve. A and B may propose Helium, Hydrogen or Flash Medium or Low for lower-intensity work; actual approval still requires the separate non-High Gemini confirmation. C always uses High. A changed model, role, write scope or permission profile requires confirmation again.

The installed Skill uses the same field order shown in the roster selection and change-confirmation images above. A roster proposal ends with an explicit A/B/C choice. A modification pauses the affected entry and shows the approved value, proposed value, reason, scope impact and review-independence impact before asking again.

## Install

Already have AGY? Verify it, launch it once to finish Google sign-in, then install Mission Control:

```bash
agy --version
agy
npx antigravity-mission-control@latest install
```

No AGY yet? The installer can fetch Google's official installer first:

```bash
npx antigravity-mission-control@latest install --install-agy
```

Interactive installation asks before adding AGY when it is missing. Non-interactive installation requires the explicit `--install-agy` flag. After a fresh AGY install, run `agy` to complete Google sign-in. Mission Control never reads or copies that login state.

The bootstrapper shows every target before writing, creates a private managed Python environment, installs `agy-mc`, deploys the Skill to Codex and/or Claude Code (auto-detected, or choose with `--host`), and runs without shell interpolation. For CI or agents, add `--yes`; inspect first with `--dry-run`.

```bash
npx antigravity-mission-control@latest install --dry-run
npx antigravity-mission-control@latest install --yes
npx antigravity-mission-control@latest status
```

Direct Python installation is also supported:

```bash
python3 -m pip install "git+https://github.com/YuxiaoMa66/antigravity-mission-control.git@v1.1.0"
agy-mc skill install --host auto
agy-mc doctor
```

Full setup, upgrade, uninstall, local-source and PATH notes: [Installation guide](docs/INSTALL.md).

## What Mission Control adds

| Layer | Responsibility |
|---|---|
| Host Skill (Codex / Claude Code) | Roster choice, scope, permission boundaries, independent acceptance |
| `agy-mc` core | Model discovery, signed approvals, AGY transport, jobs, locks, evidence, quota |
| npm bootstrap | Managed Python environment, Skill deployment, update and recoverable uninstall |
| AGY | Executes the exact bounded worker assignment |

The npm layer is deliberately thin. The Python companion is the single behavioral implementation, so npm and direct Python installs cannot drift into different orchestration rules.

## Live quota

```bash
agy-mc usage
agy-mc usage --watch --interval 60
agy-mc usage --format json
```

The normalized `agy-mc-usage.v1` output includes model groups, quota windows, remaining percentage, reset time and disabled state. Missing data stays `unknown`; it is never rewritten as `0%`. Raw provider payloads, OAuth material and account identity are excluded.

## Bound approvals

After the user approves the exact roster and permission profile, create a short-lived manifest:

```bash
agy-mc approve \
  --policy strict --three-rosters-presented \
  --strategy A --role implementer --model gemini-3.8-flash-medium \
  --cwd /absolute/project --prompt-file /private/prompt.txt \
  --mode accept-edits --expires-minutes 60 \
  --non-high-gemini-confirmed --confirmed
```

Pass the returned file to `run`. The machine-local HMAC binds strategy, role, model, canonical workspace, prompt hash, mode, permission profile, conversation and expiration. Changing any bound field invalidates the run.

```bash
agy-mc run \
  --strategy A --role implementer --model gemini-3.8-flash-medium \
  --cwd /absolute/project --prompt-file /private/prompt.txt \
  --mode accept-edits --approval-file ~/.local/state/antigravity-mission-control/approvals/<id>.json
```

Legacy boolean approval flags remain for migration from earlier releases and are deprecated.

## Background jobs

Add `--background`, then use:

```bash
agy-mc status [job-id]
agy-mc status --limit 20 --state running --state canceling
agy-mc wait <job-id> --timeout 10m
agy-mc wait <job-a> <job-b> --timeout 15m
agy-mc result <job-id>
agy-mc cancel <job-id>
agy-mc continue <job-id> --prompt-file /private/follow-up.txt
agy-mc prune --older-than 7d
agy-mc prune --older-than 7d --yes
```

`wait` with several job IDs shares one deadline and returns finished results plus the IDs still `pending`; on exit 2, wait again for the pending IDs only. Read the answer from `payload.response`. The full event stream stays at `stdout_path`.

Editing jobs use an OS-level non-blocking lock per canonical workspace. `cancel` records `canceling`, waits after TERM, escalates to KILL if required, and reports `canceled` only after process exit is confirmed.

Listing all jobs with no `job-id` supports `--limit N` (most recently started N jobs) and `--state` (repeatable, keep only these states).

`prune --older-than DURATION` (`ms`/`s`/`m`/`h`/`d`, e.g. `12h` or `7d`) deletes finished jobs (`done`, `done_with_warnings`, `error`, `crashed`, `cancel_failed`, `canceled`) whose `finished_at` is older than the cutoff. It keeps unfinished jobs, jobs with a live pid, and jobs with an unknown or missing status or `finished_at`. Without `--yes` it is a dry run that reports what it would remove.

## Design principles

- Exact models are discovered from the current AGY session; no remembered slug is treated as truth.
- Workspace trust and unrestricted execution are separate user-approved mutations.
- Worker success is not task acceptance. the host agent checks the real diff, diagnostics and tests.
- Prompts travel over `stream-json` stdin, never in process arguments.
- State directories are `0700`; prompts, manifests, locks and results are `0600`.
- Installation and uninstall preserve recoverable backups.

See [Reference](docs/REFERENCE.md), [Security](SECURITY.md), [Contributing](CONTRIBUTING.md), and [Release process](docs/RELEASING.md).

## Validate

```bash
python3 -m unittest discover -s tests -v
npm test
npm pack --dry-run
python3 -m compileall -q antigravity_mission_control scripts tests
```

## License

MIT. See [NOTICE](NOTICE).

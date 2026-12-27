# Collaboration protocol

## Confirmation gate

For a new strict assignment, use read-only scope inspection, model discovery, and `agy-mc workspace --cwd <path>` to draft exactly three complete role/model rosters: A lightweight with role-specific Helium effort, B quality-first with Helium for execution and Neon for planning and review, and C with one Helium High model for every AGY role. Hydrogen, then Flash, is the fallback for the Helium routes. Include AGY and host-agent roles when useful. Present the executor, exact model, responsibility, and access for every role in each option, then wait for the user to select or revise one. The access cell must name both filesystem scope and execution profile. Standard permission handling is the default; unrestricted execution requires a concrete need and separate explicit confirmation. If the workspace is untrusted, disclose the exact trust mutation and request separate approval.

Approval is roster-specific. A replacement model, added role, executor change, broader write scope, or execution-profile change requires reconfirmation of the affected entry. After approval, create a short-lived `agy-mc approve` manifest and pin every AGY run to the approved slug. Roster approval alone never authorizes `--dangerously-skip-permissions`; an unrestricted manifest requires both `--permission-profile unrestricted` and the separate `--unrestricted-confirmed` assertion.

## Required roster interface

Use the following structure whenever the three-roster gate applies. Do not replace it with model names alone.

```text
Objective: <one sentence>
Catalog: <agy-mc models check time and model count>

### A: Lightweight
Intent: smallest adequate team and Helium at role-appropriate intensity, with Hydrogen and Flash fallback
| Role | Executor | Exact model | Responsibility | Filesystem scope | Execution profile |
| ...  | ...      | ...         | ...            | ...              | plan|accept-edits |
Tradeoff: <specific cost, latency and review-independence effect>

### B: Quality-first
Intent: strongest suitable planning and review, with Helium High first and Hydrogen and Flash as fallback for implementation
<same table and tradeoff fields>

### C: Quality-first Gemini High
Intent: keep B's quality objective and use the exact Helium High slug for every AGY call, with Hydrogen High and Flash High fallback
<same table and tradeoff fields>

Work mode: standard (default) or lean (saves host quota; usually somewhat slower, less host verification)

Reply with A, B or C plus the work mode, or name the entries you want changed. No worker has been dispatched.
```

Every role row must name both the filesystem scope and execution profile. Use `Host agent / current session` when the host agent owns a role. Mark omitted roles as omitted and explain who retains that responsibility. The tradeoff line must cover expected quota use, latency and reviewer independence without presenting routing heuristics as benchmark results.

## Work mode question

Ask for the work mode together with every new roster choice, or with the assignment confirmation under `balanced`, as a separate question in the same step:

- **Standard** (default; "标准模式")**:** the host plans, reads the changes and tests them itself.
- **Lean** (call it "节省额度模式" in Chinese)**:** saves the host agent's quota. AGY explores, plans, edits and tests, and a separate AGY reviewer writes its own tests; the host reads the riskiest diff and reruns one or two checks. Usually somewhat slower, and the host verifies less itself.

Skip the question when the user has already chosen a mode in this conversation or in their project instructions; state the mode in use instead. If the user answers only the roster, use standard. Lean mode needs an AGY reviewer, so give every roster a reviewer row and mark it "lean mode only" where standard mode would omit it. The mode never changes the approved models, write scope or permissions. When the user picks lean, continue with [lean host mode](lean-host.md).

## Required roster-change interface

Use this structure before changing any approved model, role, executor, ownership, filesystem scope or execution profile:

```text
Roster change requires confirmation
Approved strategy: <A|B|C|custom>

| Field | Approved | Proposed |
| Affected role | ... | ... |
| Executor | ... | ... |
| Exact model | ... | ... |
| Ownership | ... | ... |
| Filesystem scope | ... | ... |
| Execution profile | ... | ... |

Reason: <concrete evidence for the change>
Effect: <quota, latency, scope and review-independence impact>
Unchanged: <entries that remain approved>

Reply "approve change", "keep original", or provide another proposal. Work on the changed entry remains paused.
```

Reconfirm only the affected roster entry when the rest stays identical. A broader workspace, workspace trust mutation or unrestricted profile still needs its own approval even after the roster change is accepted. Preserve the original and revised roster in the decision log.

## Assignment contract

Compose prompts from [role contracts](role-prompts.md), the single source for shared fields and role-specific evidence requirements. Use [approvals](approvals.md) for manifest creation and follow-ups.

## Recommended sequence

1. The host agent establishes the minimal read-only baseline needed to define acceptance criteria and propose roles.
2. For strict, the host agent presents A/B/C with the work mode question and obtains both choices. With a user-selected balanced policy, confirm the exact proposed assignment without requiring three alternatives. Reuse unchanged prior decisions.
3. A confirmed planner is optional. Use one when the design is ambiguous or the code area is unfamiliar; require a plan with risks and verification points, not edits.
   The planner may choose its own steps inside the approved objective. Require explicit alternatives only when a choice changes scope, cost, reversibility, or product behavior.
4. The confirmed implementer owns named paths. The host agent inspects the actual resulting diff immediately after the run.
5. A confirmed reviewer is optional for meaningful risk. Give it the original objective, criteria, and actual diff/current files, not the implementer's conclusions. Require it to check both scope drift and completion quality.
6. The host agent triages reviewer findings against source evidence. Do not forward every speculative comment into a correction loop.
7. Corrections use `approve --correction-of`; ordinary in-scope follow-ups use `--follow-up-of`. Resume the exact job with `continue` and the new prompt-bound manifest. Both retain the policy and correction count; only changed approved choices need renewed confirmation.
8. The host agent runs final tests and checks repository cleanliness/scope before reporting completion.

For a long-running worker or independent read-only work, pass `--background` to the already-approved `run` command. Collect each returned job with its own `wait <job-id>` command; a wait timeout is not a worker failure and should be retried. `status`, `result`, and `cancel` are lifecycle operations, not substitutes for acceptance checks. Job prompts, logs, and result envelopes are kept outside the repository by default.

## Concurrency

Do not run multiple editing models in the same working tree. If parallel editing is valuable, create separate worktrees or isolated copies, give each one explicit ownership, and integrate deliberately. Parallel read-only runs may share a workspace.

Parallel jobs do not share a turn limit, but jobs launched together with the same limit also time out together. Give each parallel job the budget it would need on its own, and split work rather than squeezing a batch into the default.

The wrapper enforces this boundary for queued `accept-edits` jobs by rejecting a second active editor for the same canonical workspace. Do not work around that guard by broadening paths or launching a second wrapper process manually.

## Failure handling

- Nonzero exit or non-`SUCCESS` status: preserve the error, diagnose authentication/model/timeout separately, and retry once only when the cause is transient or corrected.
- Untrusted workspace: after separate trust approval, run `workspace --cwd <exact-path> --mode <mode> --grant --trust-approved`. Never broaden to its parent. If an explicit matching `deny` or `ask` exists, stop for manual resolution rather than overriding it.
- `SUCCESS` with no expected diff: treat as incomplete, inspect permission diagnostics, and send one precise correction.
- Soft-denied file access after trust: treat the run as failed and inspect project/shared/global permission rules. Soft-denied commands: have the host agent run the safe check directly; do not escalate to blanket approval.
- Conflicting model recommendations: the host agent resolves them using repository evidence, tests, and user priorities.
- Timeout: inspect whether useful edits exist before retrying. Avoid overlapping a timed-out worker with a new editor in the same tree.

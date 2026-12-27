# Lean host mode

Use when the user asks to save the host agent's quota ("lean mode", "节省额度模式") or picks lean in the work mode question. It changes who does the work. The roster choice, signed approvals, workspace trust, editing lock, independent review and correction limit stay as they are.

The host pays for its whole context on every call, and most for what it writes. So in this mode the host writes no test scripts, states the requirements once, and reads code only where a defect would be costly.

| Stage | Host agent | AGY |
| --- | --- | --- |
| Goal | Objective, boundaries, write scope, acceptance criteria | |
| Exploration and planning | | Reads the code and chooses its own steps |
| Execution and self-tests | | Implementer edits only the approved scope and runs the checks |
| Waiting | One blocking wait | |
| Independent tests | | Reviewer writes and runs its own tests in a separate conversation |
| Acceptance | Judges the cards, reads the riskiest diff, reruns one or two checks | |

This page is enough for a normal lean task. If the user has not chosen a roster yet, read [model routing](model-routing.md) and the roster interface in the [collaboration protocol](collaboration-protocol.md). Open the other references only when something fails.

## Assign

1. Learn only what you need to state the goal: the workspace path, its Git status and the user's constraints. Leave the source code to the workers.
2. Include every role this task may need (scout, implementer, reviewer) in the A/B/C choice, so one answer covers them.
3. Small or clear task: one implementer explores, plans, edits and tests in a single turn. Large or unclear task: first send a read-only scout and ask for at most 40 lines (findings, plan, risks, decisions needed), then let the implementer resume the scout's conversation with a new root manifest and the same `--conversation` on `approve` and `run`.
4. Write the user's requirements to one file, once and complete. Build each prompt from that file plus a few lines:
   - Implementer: role, workspace, "implement stage 1 only" or the like, checks to run, and a final reply of at most 25 lines with outcome, checks and a "Not verified" list, without restating the diff.
   - Later stages and corrections continue the same conversation, which already holds the requirements. Send only what is new, such as "Stage 1 is accepted. Implement stage 2 now."
5. Declare every path the worker may change with `--owns`, above all for folders that Git ignores.

```bash
agy-mc approve --strategy C --role implementer --model <slug> --cwd <workspace> --prompt-file <file> \
  --mode accept-edits --owns <path> --owns <path> --three-rosters-presented --confirmed --output <approval.json>
agy-mc run --strategy C --role implementer --model <slug> --cwd <workspace> --prompt-file <file> \
  --mode accept-edits --approval-file <approval.json> --background
```

For the next stage, replace `--three-rosters-presented` with `--follow-up-of <job-id> --conversation <id>` (or `--correction-of`) on `approve`, and start it with `agy-mc continue <job-id> --prompt-file <file> --approval-file <approval.json> --background`. Put the approve, run and wait commands of one job in a single shell call when the shell can block long enough, since every extra call resends the host's whole context.

## Wait

Run one `agy-mc wait` that covers the worker's full limit; `run --background` prints it as `collect`. While a job runs, do not check its status, read its files or repeat its work. [Host notes](host-notes.md) explain how each host waits without spending calls.

## Accept

`wait` returns the answer and a `review` card:

- `files`: changed paths, files outside the approved scope first, with lines against HEAD or byte sizes. `files_omitted` counts the rest; the full list is in `delta.json` under `evidence_path`.
- `outside_owned`: more than zero needs an explanation before acceptance. Another process editing the same workspace also counts, so check who wrote the file.
- `checks_observed`: test-like commands with the exit codes AGY recorded. `reports_failure` is true when the last output line names a failure, even with exit code 0. A failure may be an earlier attempt that was fixed, so look for a later passing run of the same check.
- `limitations`: what the evidence could not see.

**Between stages**, accept provisionally: compare the card and the "Not verified" list with the criteria and rerun the project's own test command. If both are clean, send the next stage.

**At the end of the deliverable**, run one independent review of the whole result. Review a stage on its own only if it will be used on real data or released before the end:

1. Send one independent reviewer in a new conversation, `--role reviewer --mode plan`, with the requirements file and this contract:

   ```text
   Role: reviewer, independent. Read-only: change nothing in the workspace.
   Write your own tests from the requirements, not from the existing tests. Create them in a new directory
   from `mktemp -d`, run them, then delete the directory. Cover each requirement and its failure cases,
   including concurrency and rollback where they apply.
   Final reply, at most 25 lines: verdict; confirmed defects with file:line and a one-line command that shows
   each; areas tested with pass and fail counts; one or two commands for the host to rerun that exercise the
   riskiest requirement; not verified.
   ```

   Do not include the implementer's report or your own opinion of the code.
2. Read the one part of the diff that carries the most risk (money, data loss, security, shared interfaces). Skip the rest and say so.
3. Rerun one or two decisive commands: the reviewer's suggestions or a direct call to the program. Use one-line commands. Do not write a test script; if a behavior needs one, ask the reviewer in a follow-up.
4. Check each reported defect against the requirements before sending it back with `--correction-of`. Drop findings that go beyond them. Do not fix the worker's code yourself.
5. Send all accepted defects back in one correction, then let the same reviewer retest them once in its own conversation. The budget is one full review and one retest per deliverable. If the retest still finds a real defect, tell the user what remains and ask before starting another round.

The workers' accounts never replace steps 2 and 3. If a card is missing, has limitations that matter, or contradicts the answer, inspect the workspace directly.

## Keep the session short

After each accepted batch, write a handoff file of at most 40 lines: goal, decisions, accepted jobs with ids, open items, next step. Start the next batch in a new session from that file. Tell the user when a session has grown long enough that a fresh one would be cheaper.

Report the verdict, what you read and reran yourself, what only the reviewer checked, and what remains unverified. Leave out the process history.

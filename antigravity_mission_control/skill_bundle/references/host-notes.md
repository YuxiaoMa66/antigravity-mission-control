# Host notes

- When jobs take about 60 s before the first token, run `agy-mc doctor --probe-latency`; AGY waits on hung MCP servers and ignores `agy mcp disable` in headless mode. A healthy probe takes under 10 s; above 20 s doctor names the enabled MCP servers. Do not restart anything on a healthy probe. If the slow server is `codebase-memory-mcp`, ask the user before running `pkill -f cbm-daemon-internal`: its daemon restarts on the next client, but the restart disconnects that user's other running sessions. Then run the probe again to confirm.

- Keep the Mac awake while jobs run. macOS pauses AGY's and Mission Control's timers during sleep, so a job started before the lid closes can run for hours past its turn limit, and the model stream breaks on wake ("The stream was interrupted"). Do not launch new jobs from a scheduled or overnight run on a laptop that may sleep.

Codex and Claude Code follow the same workflow in `SKILL.md`; only these mechanics differ. In this file "Claude" is the host, not an AGY worker model.

## Claude Code

- **Roster choice (strict):** write the full A/B/C role tables in your message first, then ask with `AskUserQuestion`: options A, B, C, plus the automatic "Other" for revisions. Option text is too short to carry a roster. Confirm any changed scope, permission profile or executor the same way; a separate decision such as workspace trust can ride in the same `AskUserQuestion` call as a second question, but never fold it into the roster choice.
- **Long jobs:** start the worker with `agy-mc run --background` (it detaches itself; do not also use the Bash tool's background mode), then collect with `agy-mc wait <job-id> --timeout 100s`. The Bash tool times out at 2 minutes by default, so keep each wait under that or raise the tool timeout; on exit code `2` wait again for unfinished jobs only.
- **Permissions:** Claude Code asks before a Bash command that no rule allows. To cut prompts for read-only lookups, suggest allow rules for `Bash(agy-mc usage *)`, `doctor`, `models`, `policy`, `select`, `status`, `result` and `wait` in the user's `.claude/settings.local.json`. Do not suggest `Bash(agy-mc *)`: it would also auto-approve `approve`, `run` and `workspace --grant`, the commands that carry the user's authorizations, and Claude Code's own prompt is a second gate for them. Run each `agy-mc` command as its own Bash call; a `&&`, `;` or `|` chain matches an allow rule only if every part is allowed. Never suggest allowing `agy` directly, bypassing permissions, or the `unrestricted` profile.
- **Sandbox:** job state lives under `${XDG_STATE_HOME:-~/.local/state}/antigravity-mission-control`, outside the project. When Claude Code's Bash sandbox is on, commands can write only the working directory, the session temp directory and added directories, so suggest adding exactly that state path to `sandbox.filesystem.allowWrite` rather than an unsandboxed retry. Report any other block and let the user decide.
- **Discovery:** the skill lives in `${CLAUDE_CONFIG_DIR:-~/.claude}/skills/antigravity-mission-control`. A running session usually lists a newly installed skill after a moment; if it does not, start a new Claude Code session.

## Codex

- **Roster choice (strict):** present the A/B/C tables in chat and wait for the user's reply.
- **Long jobs:** use `agy-mc run --background` and collect independent jobs together with `agy-mc wait JOB_A JOB_B --timeout 15m` when the shell allows it. Match the wait to the shell deadline. If the shell yields a session ID, resume that session with a long blocking wait before issuing another command. Where available, set the outer tool wait longer than the inner wait. On exit 2, inspect completed results and wait only for pending IDs. Avoid short polling, repeated status checks and re-reading completed results.
- **Discovery:** the skill lives in `${CODEX_HOME:-~/.codex}/skills/antigravity-mission-control`; invoke it as `$antigravity-mission-control`. Restart or refresh Codex after install or update.

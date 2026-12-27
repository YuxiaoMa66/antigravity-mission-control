"""Workspace trust settings and before/after change evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from .common import atomic_write_json, utc_now


SETTINGS_PATH = Path(
    os.environ.get(
        "AGY_MC_SETTINGS_PATH",
        str(Path.home() / ".gemini" / "antigravity-cli" / "settings.json"),
    )
).expanduser()


# Rebuilt by tools and never reviewed; listing them would bury the worker's own files.
UNTRACKED_NOISE = {".git", "__pycache__", "node_modules"}


def load_settings() -> dict:
    if not SETTINGS_PATH.exists():
        return {}
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Cannot parse AGY settings {SETTINGS_PATH}: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"AGY settings must contain a JSON object: {SETTINGS_PATH}")
    return data


def canonical_workspace(raw_path: str) -> Path:
    workspace = Path(raw_path).expanduser().resolve()
    if not workspace.is_dir():
        raise RuntimeError(f"Workspace does not exist: {workspace}")
    home = Path.home().resolve()
    broad = {home, *home.parents, Path(tempfile.gettempdir()).resolve(), Path("/tmp").resolve()}
    if workspace == Path(workspace.anchor) or workspace in broad:
        raise RuntimeError(f"Refusing to trust a broad workspace: {workspace}")
    return workspace


def workspace_is_trusted(workspace: Path, settings: dict) -> bool:
    workspace = workspace.expanduser().resolve()
    for raw in settings.get("trustedWorkspaces", []) or []:
        try:
            if Path(str(raw)).expanduser().resolve() == workspace:
                return True
        except OSError:
            continue
    return False


def matching_root_rule(settings: dict, list_name: str, workspace: Path, actions: tuple[str, ...]) -> str | None:
    workspace = workspace.expanduser().resolve()
    permissions = settings.get("permissions") or {}
    if not isinstance(permissions, dict):
        return None
    for rule in permissions.get(list_name, []) or []:
        match = re.fullmatch(r"([a-z_]+)\((.*)\)", str(rule).strip())
        if not match or match.group(1) not in actions:
            continue
        target = match.group(2).strip()
        if target == "*" or target in (".", "./"):
            return str(rule)
        path = Path(target).expanduser()
        if path.is_absolute():
            try:
                resolved = path.resolve()
                if resolved == workspace or resolved in workspace.parents:
                    return str(rule)
            except OSError:
                continue
    return None


def workspace_status(workspace: Path, mode: str = "plan") -> dict:
    workspace = workspace.expanduser().resolve()
    settings = load_settings()
    actions = ("read_file", "write_file") if mode == "accept-edits" else ("read_file",)
    return {
        "workspace": str(workspace),
        "trusted": workspace_is_trusted(workspace, settings),
        "blocking_deny": matching_root_rule(settings, "deny", workspace, actions),
        "blocking_ask": matching_root_rule(settings, "ask", workspace, actions),
        "settings": str(SETTINGS_PATH),
    }


def ensure_workspace_trusted(workspace: Path, mode: str, approved: bool) -> bool:
    workspace = workspace.expanduser().resolve()
    status = workspace_status(workspace, mode)
    if status["trusted"]:
        return False
    if status["blocking_deny"]:
        raise RuntimeError(f"Explicit permission deny blocks workspace trust: {status['blocking_deny']}")
    if status["blocking_ask"]:
        raise RuntimeError(f"Explicit permission ask requires manual resolution: {status['blocking_ask']}")
    if not approved:
        raise RuntimeError(
            f"Workspace is not trusted: {workspace}; rerun with --trust-approved only after the user approves trust for this exact path"
        )
    settings = load_settings()
    trusted = list(settings.get("trustedWorkspaces", []) or [])
    trusted.append(str(workspace) + os.sep)
    settings["trustedWorkspaces"] = trusted
    original_mode = SETTINGS_PATH.stat().st_mode & 0o777 if SETTINGS_PATH.exists() else 0o600
    atomic_write_json(SETTINGS_PATH, settings, original_mode)
    return True


def cmd_workspace(args: argparse.Namespace) -> int:
    workspace = canonical_workspace(args.cwd)
    if args.grant:
        changed = ensure_workspace_trusted(workspace, args.mode, args.trust_approved or args.roster_approved)
        result = workspace_status(workspace, args.mode)
        result["changed"] = changed
    else:
        result = workspace_status(workspace, args.mode)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def owned_paths(cwd: Path, raw_paths: list[str]) -> list[str]:
    """Approved write scope as workspace-relative paths. A path may not exist yet, but never leaves the workspace."""
    owns = []
    for raw in raw_paths:
        path = (cwd / Path(raw).expanduser()).resolve()
        if path != cwd and cwd not in path.parents:
            raise RuntimeError(f"--owns must stay inside the workspace: {raw}")
        owns.append(os.path.relpath(path, cwd))
    return sorted(set(owns))


def workspace_snapshot(cwd: Path, owns: list[str] | tuple = ()) -> dict:
    """Git evidence, plus the files Git does not report inside the approved write scope."""
    snapshot = git_snapshot(cwd)
    base = Path(snapshot.get("repository", cwd))

    def git(*args: str) -> bytes:
        proc = subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=cwd,
                              env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
                              capture_output=True, timeout=10, check=False)
        return b"" if proc.returncode else proc.stdout

    skip = set(snapshot.get("paths", {}))
    try:
        if "repository" in snapshot:
            rows = git("diff", "--numstat", "--no-renames", "--no-ext-diff", "--no-textconv", "-z", "HEAD", "--", ".")
            snapshot["lines_vs_head"] = {
                os.fsdecode(name): [int(added), int(removed)]
                for added, removed, name in (row.split(b"\t", 2) for row in rows.split(b"\0") if row) if added != b"-"}
            if owns:
                skip.update(map(os.fsdecode, git("ls-files", "-z", "--full-name", "--", *owns).split(b"\0")))
    except (OSError, subprocess.SubprocessError) as exc:
        snapshot["limitations"].append(f"Line counts or tracked-file list unavailable: {type(exc).__name__}")
    if not owns:
        return snapshot

    snapshot["owns"] = [os.path.relpath(cwd / name, base) for name in owns]
    snapshot["owned"] = owned = {}
    deadline = time.monotonic() + 10

    def unreadable(exc: OSError) -> None:
        snapshot["limitations"].append(f"Owned path unreadable: {exc.filename}")

    for name in owns:
        top = cwd / name
        walk = os.walk(top, onerror=unreadable) if top.is_dir() else [(str(top.parent), [], [top.name])]
        for folder, folders, files in walk:
            folders[:] = [item for item in folders if item not in UNTRACKED_NOISE]
            links = [item for item in folders if os.path.islink(os.path.join(folder, item))]
            for item in files + links:
                path = os.path.join(folder, item)
                key = os.path.relpath(path, base)
                if key in skip:
                    continue
                try:
                    info = os.lstat(path)
                except OSError:
                    continue
                # shortcut: size and mtime, not content; hash these files if a worker ever restores timestamps.
                owned[key] = {"size": info.st_size, "mtime_ns": info.st_mtime_ns}
            if len(owned) > 20000 or time.monotonic() > deadline:
                # A cut-off listing would show false additions and deletions, so drop it.
                snapshot["owned"] = None
                snapshot["limitations"].append("Owned path listing skipped: over 20000 files or 10 s")
                return snapshot
    return snapshot


def git_snapshot(cwd: Path) -> dict:
    """Read Git evidence without hooks, external diffs, textconv or index refresh."""
    deadline = time.monotonic() + 10

    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=cwd,
                              env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
                              capture_output=True, timeout=max(0.01, deadline - time.monotonic()), check=False)

    snapshot = {"schema": "agy-mc-workspace.v1", "captured_at": utc_now(),
                "cwd": str(cwd), "status": "unknown", "limitations": []}
    try:
        root = git("rev-parse", "--show-toplevel")
        if root.returncode:
            snapshot["limitations"].append("Git repository unavailable; no Git baseline")
            return snapshot
        repo = Path(os.fsdecode(root.stdout).strip())
        snapshot["repository"] = str(repo)
        head = git("rev-parse", "--verify", "HEAD")
        snapshot["head"] = head.stdout.decode().strip() if head.returncode == 0 else None
        status = git("status", "--porcelain=v1", "-z", "--untracked-files=all", "--", ".")
        if status.returncode:
            snapshot["limitations"].append("git status failed")
            return snapshot
        entries = status.stdout.split(b"\0")
        paths = {}
        budget = 64 * 1024 * 1024
        index = 0
        while index < len(entries) and entries[index]:
            if time.monotonic() >= deadline:
                snapshot["limitations"].append("Snapshot time budget reached")
                break
            entry = entries[index]
            code, raw_path = entry[:2].decode("ascii"), entry[3:]
            name = os.fsdecode(raw_path)
            detail = {"status": code}
            index += 1
            if "R" in code or "C" in code:
                detail["original_path"] = os.fsdecode(entries[index])
                index += 1
            if len(paths) >= 5000:
                snapshot["limitations"].append("Path fingerprint limit reached (5000)")
                break
            path = repo / name
            try:
                if path.is_symlink():
                    detail["sha256"] = hashlib.sha256(os.fsencode(os.readlink(path))).hexdigest()
                    detail["kind"] = "symlink"
                elif path.is_file():
                    size = path.stat().st_size
                    if size > min(budget, 8 * 1024 * 1024):
                        detail["fingerprint"] = "skipped: file or total byte limit"
                        snapshot["limitations"].append(f"Fingerprint unavailable: {name}")
                    else:
                        # Bound the read even if a concurrently written file grows.
                        with path.open("rb") as handle:
                            data = handle.read(min(budget, 8 * 1024 * 1024) + 1)
                        if len(data) > min(budget, 8 * 1024 * 1024):
                            detail["fingerprint"] = "skipped: file grew beyond limit"
                            snapshot["limitations"].append(f"Fingerprint unavailable: {name}")
                        else:
                            budget -= len(data)
                            detail["sha256"] = hashlib.sha256(data).hexdigest()
                            detail["kind"] = "file"
                elif path.exists():
                    detail["kind"] = "directory or submodule; no content fingerprint"
                    snapshot["limitations"].append(f"Directory contents not fingerprinted: {name}")
                else:
                    detail["kind"] = "missing"
            except OSError:
                detail["fingerprint"] = "unavailable"
                snapshot["limitations"].append(f"Fingerprint unavailable: {name}")
            paths[name] = detail
        snapshot["paths"] = paths
        snapshot["status_sha256"] = hashlib.sha256(status.stdout).hexdigest()
        for label, flags in (("unstaged", []), ("staged", ["--cached"])):
            diff = git("diff", "--no-ext-diff", "--no-textconv", "--binary", *flags, "--", ".")
            snapshot[f"{label}_diff_sha256"] = hashlib.sha256(diff.stdout).hexdigest() if not diff.returncode else None
            if diff.returncode:
                snapshot["limitations"].append(f"{label} diff unavailable")
        snapshot["status"] = "partial" if snapshot["limitations"] else "ok"
    except (OSError, subprocess.SubprocessError) as exc:
        snapshot["limitations"].append(type(exc).__name__)
    return snapshot


def _evidence_files(before: dict, after: dict) -> tuple[dict, dict]:
    old, new = dict(before.get("paths", {})), dict(after.get("paths", {}))
    if before.get("owned") is not None and after.get("owned") is not None:
        old = {**before["owned"], **old}
        new = {**after["owned"], **new}
    return old, new


def workspace_delta(before: dict, after: dict) -> dict:
    old, new = _evidence_files(before, after)
    return {"changed_paths": sorted(name for name in old.keys() | new.keys() if old.get(name) != new.get(name)),
            "head_changed": before.get("head") != after.get("head"),
            "staged_diff_changed": before.get("staged_diff_sha256") != after.get("staged_diff_sha256"),
            "unstaged_diff_changed": before.get("unstaged_diff_sha256") != after.get("unstaged_diff_sha256"),
            "limitations": before.get("limitations", []) + after.get("limitations", []),
            "acceptance": "not_evaluated"}


def review_card(before: dict, after: dict, delta: dict, max_files: int = 40) -> dict:
    """What the host needs to pick the diffs worth reading. Evidence of changes, not of acceptance."""
    old, new = _evidence_files(before, after)
    lines = after.get("lines_vs_head", {})
    owns = after.get("owns")
    files = []
    for name in delta["changed_paths"]:
        was, now = old.get(name), new.get(name)
        status = (now or was).get("status", "")
        if now is None:
            # A tracked file that left the list went back to its committed state.
            change = "restored" if status not in ("", "??") else "deleted"
        elif now.get("kind") == "missing":
            change = "deleted"
        else:
            change = "added" if was is None and (status in ("", "??") or "A" in status) else "modified"
        entry = {"path": name, "change": change}
        if name in lines:
            entry["lines_vs_head"] = lines[name]
        elif now and "size" in now:
            entry["bytes"] = [(was or {}).get("size", 0), now["size"]]
        if was is not None and status and change == "modified":
            entry["already_changed_before_run"] = True
        if owns is not None and not any(top == "." or name == top or name.startswith(top + "/") for top in owns):
            entry["outside_owned"] = True
        files.append(entry)
    counts: dict = {}
    for entry in files:
        counts[entry["change"]] = counts.get(entry["change"], 0) + 1
    files.sort(key=lambda entry: (not entry.get("outside_owned"), entry["change"] == "added", entry["path"]))
    # Gaps in the approved scope matter most, so the cut below must not drop them.
    limits = sorted(dict.fromkeys(delta["limitations"]), key=lambda text: not text.startswith("Owned"))
    return {"owns": owns, "counts": counts, "outside_owned": sum("outside_owned" in entry for entry in files),
            "head_changed": delta["head_changed"], "files": files[:max_files],
            "files_omitted": max(0, len(files) - max_files), "limitations": limits[:5],
            "limitations_omitted": max(0, len(limits) - 5)}

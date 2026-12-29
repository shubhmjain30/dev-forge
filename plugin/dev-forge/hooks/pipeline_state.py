"""Read pipeline_state.md files. Shared by the state and stop hooks (Python 3.9+)."""
from __future__ import annotations

import os
import re
from pathlib import Path

_FIELD_RE = re.compile(r"^- \*\*([^*]+):\*\*[ \t]*(.*)$", re.M)
# What a coordinator needs after its context is compacted.
SUMMARY_FIELDS = ("Task", "Stage", "Status", "Feature Branch", "Spec", "Plan", "Round", "Herdr Tabs")


def read_active(state_file: Path) -> dict[str, str] | None:
    """The `- **Name:** value` fields, or None if the file is unreadable, empty or the run is DONE."""
    try:
        text = state_file.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None
    fields: dict[str, str] = {}
    for name, value in _FIELD_RE.findall(text):
        fields.setdefault(name, value.strip().strip("`"))  # first one wins: later sections are notes
    if not fields or re.match(r"DONE\b", fields.get("Stage", "")):
        return None
    return fields


def awaiting_signoff(fields: dict[str, str]) -> bool:
    return bool(re.match(r"AWAITING_USER_SIGNOFF\b", fields.get("Status", "")))


def summary(fields: dict[str, str]) -> str:
    return "[dev-forge active state] " + " | ".join(
        f"**{name}:** {fields[name]}" for name in SUMMARY_FIELDS if fields.get(name))


def in_repo(cwd: str, repo: str) -> bool:
    """True if cwd is the repo or a folder in it, but not a worker worktree inside it."""
    if not repo:
        return False
    cwd, repo = os.path.realpath(cwd), os.path.realpath(os.path.expanduser(repo))
    worktrees = os.path.join(repo, ".claude", "worktrees") + os.sep
    return (cwd + os.sep).startswith(repo.rstrip(os.sep) + os.sep) and not cwd.startswith(worktrees)


def claude_active_runs(cwd: str) -> list[dict[str, str]]:
    """Unfinished Claude Code runs for the repo at cwd, newest first.
    DEV_FORGE_STATE_DIR, when it holds a state file, selects that run only."""
    env_dir = os.environ.get("DEV_FORGE_STATE_DIR", "").strip()
    if env_dir:
        chosen = Path(env_dir).expanduser() / "pipeline_state.md"
        if chosen.is_file():
            fields = read_active(chosen)
            return [fields] if fields else []
    files = (Path.home() / ".dev-forge" / "runs").glob("*/pipeline_state.md")
    runs = [(f.stat().st_mtime, read_active(f)) for f in files if f.is_file()]
    runs.sort(key=lambda run: run[0], reverse=True)
    return [fields for _, fields in runs if fields and in_repo(cwd, fields.get("Repo", ""))]

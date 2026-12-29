#!/usr/bin/env python3
"""Claude Code UserPromptSubmit hook: inject 1-line dev-forge pipeline state."""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path


def find_state_file(cwd: str) -> Path | None:
    env_dir = os.environ.get("DEV_FORGE_STATE_DIR", "").strip()
    if env_dir:
        candidate = Path(env_dir).expanduser() / "pipeline_state.md"
        if candidate.is_file():
            return candidate
    runs_dir = Path.home() / ".dev-forge" / "runs"
    if not runs_dir.is_dir():
        return None
    matches: list[tuple[float, Path]] = []
    for state_file in runs_dir.glob("*/pipeline_state.md"):
        try:
            txt = state_file.read_text(encoding="utf-8")
            if re.search(r"^- \*\*Stage:\*\*\s*DONE\b", txt, re.M):
                continue
            # Ignore the worker table: it names worktrees, and workers must not get this message.
            header = "\n".join(line for line in txt.splitlines() if not line.startswith("|"))
            if not cwd or cwd in header:
                matches.append((state_file.stat().st_mtime, state_file))
        except Exception:
            continue
    if not matches:
        return None
    matches.sort(key=lambda pair: pair[0], reverse=True)
    return matches[0][1]


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print("{}")
        return

    cwd = payload.get("cwd") or os.getcwd()
    state_file = find_state_file(cwd)
    if not state_file:
        print("{}")
        return

    summary = []
    try:
        for line in state_file.read_text(encoding="utf-8").splitlines()[:14]:
            stripped = line.strip()
            if stripped.startswith("- **"):
                summary.append(stripped.lstrip("- "))
    except Exception:
        print("{}")
        return

    if not summary:
        print("{}")
        return

    msg = "[dev-forge active state] " + " | ".join(summary[:6])
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": msg,
        }
    }))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Claude Code UserPromptSubmit hook: inject 1-line dev-forge pipeline state."""
import json
import os
import sys

from pipeline_state import claude_active_runs, summary


def main() -> None:
    try:
        payload = json.load(sys.stdin)
        runs = claude_active_runs(payload.get("cwd") or os.getcwd())
    except Exception:
        runs = []
    if not runs:
        print("{}")
        return
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": summary(runs[0]),
        }
    }))


if __name__ == "__main__":
    main()

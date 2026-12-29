#!/usr/bin/env python3
"""Claude Code Stop hook: macOS notification when a dev-forge stage awaits sign-off."""
import json
import os
import shutil
import subprocess
import sys

from pipeline_state import awaiting_signoff, claude_active_runs


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print("{}")
        return

    if not isinstance(payload, dict) or payload.get("stop_hook_active"):
        print("{}")
        return

    try:
        runs = claude_active_runs(payload.get("cwd") or os.getcwd())
        if any(awaiting_signoff(run) for run in runs) and shutil.which("osascript"):
            subprocess.run(
                [
                    "osascript",
                    "-e",
                    'display notification "Stage ready for your review and sign-off." with title "dev-forge (Claude Code)"',
                ],
                capture_output=True,
                timeout=2,
            )
    except Exception:
        pass

    print("{}")


if __name__ == "__main__":
    main()

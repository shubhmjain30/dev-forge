#!/usr/bin/env python3
"""Claude Code Stop hook: macOS notification when a dev-forge stage awaits sign-off."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print("{}")
        return

    if payload.get("stop_hook_active"):
        print("{}")
        return

    cwd = payload.get("cwd") or ""
    runs_dir = Path.home() / ".dev-forge" / "runs"
    if runs_dir.is_dir() and shutil.which("osascript"):
        for state_file in sorted(runs_dir.glob("*/pipeline_state.md"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                content = state_file.read_text(encoding="utf-8")
                if (not cwd or cwd in content) and "AWAITING_USER_SIGNOFF" in content:
                    subprocess.run(
                        [
                            "osascript",
                            "-e",
                            'display notification "Stage ready for your review and sign-off." with title "dev-forge (Claude Code)"',
                        ],
                        capture_output=True,
                        timeout=2,
                    )
                    break
            except Exception:
                continue

    print("{}")


if __name__ == "__main__":
    main()

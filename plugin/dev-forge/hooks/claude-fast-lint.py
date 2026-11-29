#!/usr/bin/env python3
"""Claude Code PostToolUse hook: fast non-mutating ruff check on edited .py files."""
import json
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

    tool_input = payload.get("tool_input") or {}
    path_str = tool_input.get("file_path") or tool_input.get("path") or ""
    if not path_str.endswith(".py") or not Path(path_str).is_file():
        print("{}")
        return

    ruff = shutil.which("ruff")
    if not ruff:
        print("{}")
        return

    try:
        res = subprocess.run(
            [ruff, "check", "--quiet", path_str],
            capture_output=True,
            text=True,
            timeout=3,
        )
        if res.returncode != 0 and res.stdout.strip():
            lines = res.stdout.strip().splitlines()[:8]
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": "[dev-forge fast-lint] ruff issues:\n" + "\n".join(lines),
                }
            }))
            return
    except Exception:
        pass

    print("{}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Non-mutating fast ruff lint check after Python file writes/edits."""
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

    if not isinstance(payload, dict) or payload.get("error"):
        print("{}")
        return

    args = (payload.get("toolCall") or {}).get("args") or {}
    path_str = args.get("Path") or args.get("path") or ""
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
            artifact_dir = payload.get("artifactDirectoryPath") or ""
            if artifact_dir:
                log_path = Path(artifact_dir) / "lint_warnings.log"
                log_path.parent.mkdir(parents=True, exist_ok=True)
                with log_path.open("a", encoding="utf-8") as fh:
                    fh.write(f"--- {path_str} ---\n{res.stdout.strip()}\n")
    except Exception:
        pass

    print("{}")


if __name__ == "__main__":
    main()

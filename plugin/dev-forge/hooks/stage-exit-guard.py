#!/usr/bin/env python3
"""Stop hook: notify on macOS when dev-forge pauses for user sign-off."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

from pipeline_state import awaiting_signoff, read_active


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print(json.dumps({"decision": "stop"}))
        return

    if not isinstance(payload, dict):
        print(json.dumps({"decision": "stop"}))
        return

    if payload.get("continuationActive") or payload.get("terminationReason") != "NO_TOOL_CALL":
        print(json.dumps({"decision": "stop"}))
        return

    artifact_dir = payload.get("artifactDirectoryPath") or ""
    if artifact_dir:
        fields = read_active(Path(artifact_dir) / "pipeline_state.md")
        if fields and awaiting_signoff(fields) and shutil.which("osascript"):
            try:
                subprocess.run(
                    [
                        "osascript",
                        "-e",
                        'display notification "Stage ready for your review and sign-off." with title "dev-forge"',
                    ],
                    capture_output=True,
                    timeout=2,
                )
            except Exception:
                pass

    print(json.dumps({"decision": "stop"}))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Inject a compact 1-line dev-forge pipeline state reminder on invocation 1."""
import json
import os
import sys
from pathlib import Path


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print("{}")
        return

    if not isinstance(payload, dict) or payload.get("invocationNum") != 1:
        print("{}")
        return

    artifact_dir = payload.get("artifactDirectoryPath") or ""
    if not artifact_dir:
        print("{}")
        return

    state_file = Path(artifact_dir) / "pipeline_state.md"
    if not state_file.is_file():
        print("{}")
        return

    summary_lines = []
    try:
        for line in state_file.read_text(encoding="utf-8").splitlines()[:12]:
            stripped = line.strip()
            if stripped.startswith("- **"):
                summary_lines.append(stripped.lstrip("- "))
    except Exception:
        print("{}")
        return

    if not summary_lines:
        print("{}")
        return

    msg = "[dev-forge active state] " + " | ".join(summary_lines[:6])
    print(json.dumps({
        "injectSteps": [
            {"systemMessage": {"systemMessage": msg}}
        ]
    }))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Inject a compact 1-line dev-forge pipeline state reminder on invocation 1."""
import json
import sys
from pathlib import Path

from pipeline_state import read_active, summary


def main() -> None:
    fields = None
    try:
        payload = json.load(sys.stdin)
        if payload.get("invocationNum") == 1 and payload.get("artifactDirectoryPath"):
            fields = read_active(Path(payload["artifactDirectoryPath"]) / "pipeline_state.md")
    except Exception:
        pass
    if not fields:
        print("{}")
        return
    print(json.dumps({
        "injectSteps": [
            {"systemMessage": {"systemMessage": summary(fields)}}
        ]
    }))


if __name__ == "__main__":
    main()

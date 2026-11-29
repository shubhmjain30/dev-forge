#!/usr/bin/env python3
import json
import os
import re
import subprocess
import sys
from pathlib import Path

# Toggleable multi-agent write-scope flags
ALLOW_ARTIFACT_WRITES = True
ALLOW_WORKTREE_WRITES = True

SENSITIVE_PATH_RE = re.compile(
    r"(^|/)(?:\.env(?:\.[^/]+)?|GEMINI\.md|AGENTS\.md|\.agents|\.claude)(/|$)"
)
DESTRUCTIVE_CMD_RE = re.compile(
    r"(\bgit\s+push\b[^\n]*(\s--force\b|\s-f\b))"
    r"|(\bgit\s+reset\s+--hard\b)"
    r"|(\bgit\s+checkout\s+--\s+\.)"
    r"|(\bgit\s+restore\s+\.)"
    r"|(\bgit\s+clean\s+-[^\s]*f[^\s]*d|\bgit\s+clean\s+-[^\s]*d[^\s]*f)"
    r"|(\bgit\s+branch\s+-D\b)"
    r"|(\brm\s+-[^\s]*r[^\s]*f|\brm\s+-[^\s]*f[^\s]*r)"
)
STAGING_SENSITIVE_RE = re.compile(
    r"\bgit\s+add\b[^\n]*(?:\.env\b|GEMINI\.md|AGENTS\.md|\.agents\b|\.claude\b)"
)


def is_subpath(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except Exception:
        return False


def is_artifact_path(target: Path, artifact_dir: str) -> bool:
    if artifact_dir and is_subpath(target, Path(artifact_dir)):
        return True
    home_gemini = Path.home() / ".gemini"
    for product in ("antigravity-cli", "antigravity", "antigravity-ide"):
        if is_subpath(target, home_gemini / product / "brain"):
            return True
    return False


def is_isolated_worktree_path(target: Path) -> bool:
    herdr_wt = Path.home() / ".herdr" / "worktrees"
    if is_subpath(target, herdr_wt):
        return True
    # Detect any linked Git worktree (.git is a regular file pointing to .../worktrees/...)
    cur = target.resolve().parent
    for _ in range(30):
        git_marker = cur / ".git"
        if git_marker.is_file():
            try:
                if "/worktrees/" in git_marker.read_text(encoding="utf-8", errors="ignore"):
                    return True
            except Exception:
                return False
            return False
        if git_marker.is_dir():
            return False
        if cur.parent == cur:
            break
        cur = cur.parent
    return False


def current_git_branch(cwd: str) -> str:
    if not cwd:
        return ""
    try:
        res = subprocess.run(
            ["git", "-C", cwd, "branch", "--show-current"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""


def main() -> None:
    payload = json.load(sys.stdin)
    tool = payload.get("toolCall", {}) or {}
    name = tool.get("name", "")
    args = tool.get("args", {}) or {}
    artifact_dir = payload.get("artifactDirectoryPath", "") or ""
    cwd = payload.get("cwd", "") or ""

    if name in ("write_file", "edit_file"):
        path_str = args.get("Path") or args.get("path") or ""
        if path_str:
            target = Path(os.path.expanduser(path_str))
            if not SENSITIVE_PATH_RE.search(str(target)):
                if ALLOW_ARTIFACT_WRITES and is_artifact_path(target, artifact_dir):
                    print(json.dumps({"decision": "allow"}))
                    return
                if ALLOW_WORKTREE_WRITES and is_isolated_worktree_path(target):
                    print(json.dumps({"decision": "allow"}))
                    return
        print(json.dumps({
            "decision": "force_ask",
            "reason": f"Write tool {name} requires explicit user permission."
        }))
        return

    if name == "run_command":
        cmd = args.get("CommandLine", "")
        if re.search(r"\bgit\s+push\b.*\b(main|master)\b", cmd):
            print(json.dumps({
                "decision": "deny",
                "reason": "Direct push to main/master is blocked by global guardrail."
            }))
            return
        if re.search(r"\bgit\s+commit\b", cmd):
            branch = current_git_branch(cwd)
            if branch in ("main", "master"):
                print(json.dumps({
                    "decision": "deny",
                    "reason": f"Direct commit on protected branch '{branch}' is blocked by global guardrail."
                }))
                return
        if DESTRUCTIVE_CMD_RE.search(cmd):
            print(json.dumps({
                "decision": "deny",
                "reason": f"Destructive command blocked by global guardrail: {cmd}"
            }))
            return
        if STAGING_SENSITIVE_RE.search(cmd):
            print(json.dumps({
                "decision": "deny",
                "reason": "Staging secrets or local AI config files (.env, GEMINI.md, AGENTS.md, .agents/, .claude/) is blocked."
            }))
            return
        if re.search(r"\b(git\s+(commit|push|merge|rebase|reset|clean|checkout\s+-b|branch\s+-[dD])|rm\s+-r)", cmd):
            print(json.dumps({
                "decision": "force_ask",
                "reason": f"Mutating shell command requires explicit user permission: {cmd}"
            }))
            return

    if name == "call_mcp_tool":
        mcp_tool = args.get("ToolName", "")
        mcp_args = args.get("Arguments", {}) or {}
        branch = str(mcp_args.get("branch", ""))
        if mcp_tool in ("push_files", "create_or_update_file", "delete_file") and branch in ("main", "master"):
            print(json.dumps({
                "decision": "deny",
                "reason": f"MCP tool {mcp_tool} targeting protected branch {branch} is blocked."
            }))
            return
        if re.search(r"(create|update|delete|add|remove|merge|push|assign|transition|move|set|upload|start|stop|resize|fork|reply|write)", mcp_tool, re.I):
            print(json.dumps({
                "decision": "force_ask",
                "reason": f"Mutating MCP tool {mcp_tool} requires explicit user permission."
            }))
            return

    print(json.dumps({"decision": "allow"}))


if __name__ == "__main__":
    main()

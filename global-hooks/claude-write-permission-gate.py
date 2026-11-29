#!/usr/bin/env python3
"""Claude Code PreToolUse safety gate mirroring dev-forge's 3-tier policy.

Reads Claude Code hook JSON on stdin (`tool_name`, `tool_input`, `cwd`) and
emits `hookSpecificOutput.permissionDecision` ("allow" | "deny" | "ask").
"""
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
    r"(^|/)(?:\.env(?:\.[^/]+)?|GEMINI\.md|CLAUDE\.md|AGENTS\.md|\.agents|\.claude)(/|$)"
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
    r"\bgit\s+add\b[^\n]*(?:\.env\b|GEMINI\.md|CLAUDE\.md|AGENTS\.md|\.agents\b|\.claude\b)"
)


def emit(decision: str, reason: str = "") -> None:
    out: dict = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
        }
    }
    if reason:
        out["hookSpecificOutput"]["permissionDecisionReason"] = reason
    print(json.dumps(out))


def is_subpath(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except Exception:
        return False


def is_artifact_path(target: Path) -> bool:
    for root in (Path.home() / ".dev-forge" / "runs", Path.home() / ".gemini"):
        if is_subpath(target, root):
            return True
    env_dir = os.environ.get("DEV_FORGE_STATE_DIR", "").strip()
    if env_dir and is_subpath(target, Path(env_dir).expanduser()):
        return True
    return False


def is_isolated_worktree_path(target: Path) -> bool:
    herdr_wt = Path.home() / ".herdr" / "worktrees"
    if is_subpath(target, herdr_wt):
        return True
    if "/.claude/worktrees/" in str(target):
        return True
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


def is_sensitive_path(target: Path) -> bool:
    s = str(target)
    # Claude Code's native Agent(isolation="worktree") puts worktrees under .claude/worktrees/<name>/
    # Check only the relative path inside the worktree so worktree source edits aren't misclassified as .claude/ configs.
    m = re.search(r"/\.claude/worktrees/[^/]+/(.*)$", s)
    check_str = m.group(1) if m else s
    return bool(SENSITIVE_PATH_RE.search(check_str))


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print("{}")
        return

    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input") or {}
    cwd = payload.get("cwd", "") or ""

    if tool_name in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        path_str = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        if path_str:
            target = Path(os.path.expanduser(path_str))
            if not is_sensitive_path(target):
                if ALLOW_ARTIFACT_WRITES and is_artifact_path(target):
                    emit("allow", "Artifact write auto-allowed by dev-forge.")
                    return
                if ALLOW_WORKTREE_WRITES and is_isolated_worktree_path(target):
                    emit("allow", "Isolated worktree write auto-allowed by dev-forge.")
                    return
        emit("ask", f"Write tool {tool_name} outside artifact/worktree scope requires user confirmation.")
        return

    if tool_name == "Bash":
        cmd = tool_input.get("command", "")
        if re.search(r"\bgit\s+push\b.*\b(main|master)\b", cmd):
            emit("deny", "Direct push to main/master is blocked by dev-forge guardrail.")
            return
        if re.search(r"\bgit\s+commit\b", cmd):
            branch = current_git_branch(cwd)
            if branch in ("main", "master"):
                emit("deny", f"Direct commit on protected branch '{branch}' is blocked by dev-forge guardrail.")
                return
        if DESTRUCTIVE_CMD_RE.search(cmd):
            emit("deny", f"Destructive command blocked by dev-forge guardrail: {cmd}")
            return
        if STAGING_SENSITIVE_RE.search(cmd):
            emit("deny", "Staging secrets or local AI config files (.env, GEMINI.md, CLAUDE.md, AGENTS.md, .agents/, .claude/) is blocked.")
            return
        if re.search(r"\b(git\s+(commit|push|merge|rebase|reset|clean|checkout\s+-b|branch\s+-[dD])|rm\s+-r)", cmd):
            emit("ask", f"Mutating shell command requires confirmation: {cmd}")
            return

    if tool_name.startswith("mcp__"):
        branch = str(tool_input.get("branch", ""))
        if any(k in tool_name for k in ("push_files", "create_or_update_file", "delete_file")) and branch in ("main", "master"):
            emit("deny", f"MCP tool {tool_name} targeting protected branch '{branch}' is blocked.")
            return
        if re.search(r"(create|update|delete|add|remove|merge|push|assign|transition|move|set|upload|start|stop|resize|fork|reply|write)", tool_name, re.I):
            emit("ask", f"Mutating MCP tool {tool_name} requires confirmation.")
            return

    print("{}")


if __name__ == "__main__":
    main()

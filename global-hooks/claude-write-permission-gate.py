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
# Matched against the start of each simple command (see command_segments).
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


_QUOTED_RE = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")
_SEGMENT_SPLIT_RE = re.compile(r"&&|\|\||[;|&\n`]|\$\(")
_PREFIX_RE = re.compile(r"^\s*(?:(?:sudo|command|exec|env|time|nohup|xargs)\s+|[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*")
MUTATING_MCP_VERBS = {
    "create", "update", "delete", "add", "remove", "merge", "push", "assign", "transition",
    "move", "set", "upload", "start", "stop", "resize", "fork", "reply", "write",
}


def command_segments(cmd: str) -> list:
    """The simple commands in `cmd`, with quoted text blanked and sudo/env prefixes
    stripped, so `echo 'git reset --hard'` or `grep 'git push origin main'` is not
    mistaken for running git."""
    bare = _QUOTED_RE.sub("''", cmd)
    return [s for s in (_PREFIX_RE.sub("", p).strip() for p in _SEGMENT_SPLIT_RE.split(bare)) if s]


def pushes_to_protected(segment: str) -> bool:
    """True when a `git push` names main/master as the branch (or refspec destination)."""
    if not re.match(r"git\s+push\b", segment):
        return False
    for tok in segment.split()[2:]:
        if tok.startswith("-"):
            continue
        dst = tok.lstrip("+").rsplit(":", 1)[-1]
        if dst in ("main", "master", "refs/heads/main", "refs/heads/master"):
            return True
    return False


def is_mutating_mcp(tool_name: str) -> bool:
    """Match mutation verbs against whole words of the tool's action name only, so
    read-only tools like `list_assets` or `get_settings` do not prompt."""
    action = tool_name.rsplit("__", 1)[-1]
    words = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", action).lower().replace("-", "_").split("_")
    return any(w in MUTATING_MCP_VERBS for w in words)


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
        segments = command_segments(cmd)
        if any(pushes_to_protected(s) for s in segments):
            emit("deny", "Direct push to main/master is blocked by dev-forge guardrail.")
            return
        if any(re.match(r"git\s+commit\b", s) for s in segments):
            branch = current_git_branch(cwd)
            if branch in ("main", "master"):
                emit("deny", f"Direct commit on protected branch '{branch}' is blocked by dev-forge guardrail.")
                return
        if any(DESTRUCTIVE_CMD_RE.match(s) for s in segments):
            emit("deny", f"Destructive command blocked by dev-forge guardrail: {cmd}")
            return
        if any(re.match(r"git\s+add\b", s) for s in segments) and STAGING_SENSITIVE_RE.search(cmd):
            emit("deny", "Staging secrets or local AI config files (.env, GEMINI.md, CLAUDE.md, AGENTS.md, .agents/, .claude/) is blocked.")
            return
        if any(re.match(r"(git\s+(commit|push|merge|rebase|reset|clean|checkout\s+-b|branch\s+-[dD])|rm\s+-r)", s) for s in segments):
            emit("ask", f"Mutating shell command requires confirmation: {cmd}")
            return

    if tool_name.startswith("mcp__"):
        branch = str(tool_input.get("branch", ""))
        if any(k in tool_name for k in ("push_files", "create_or_update_file", "delete_file")) and branch in ("main", "master"):
            emit("deny", f"MCP tool {tool_name} targeting protected branch '{branch}' is blocked.")
            return
        if is_mutating_mcp(tool_name):
            emit("ask", f"Mutating MCP tool {tool_name} requires confirmation.")
            return

    print("{}")


if __name__ == "__main__":
    main()

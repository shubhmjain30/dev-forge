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


# --- Shared command parsing: keep identical in both gates (tests/test_safety_gates.py checks) ---
_QUOTED_RE = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")
_SEGMENT_SPLIT_RE = re.compile(r"&&|\|\||[;|&\n`()]|\$\(")
_PREFIX_RE = re.compile(r"^\s*(?:(?:sudo|command|exec|env|time|nohup|xargs)\s+|[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*")
# Global git options that take a separate value. The first three decide which repo is used.
_GIT_REPO_OPTS = ("-C", "--git-dir", "--work-tree")
_GIT_VALUE_OPTS = _GIT_REPO_OPTS + ("-c", "--namespace", "--super-prefix", "--config-env", "--exec-path")
_PUSH_VALUE_OPTS = ("-o", "--push-option", "--repo", "--receive-pack", "--exec")
MUTATING_CMD_RE = re.compile(
    r"git\s+(?:(?:commit|push|merge|rebase|reset|clean)(?![\w-])|checkout\s+-b|branch\s+-[dD])|rm\s+-r"
)


def command_segments(cmd: str) -> list:
    """The simple commands in `cmd` as (text, words), with sudo/env prefixes stripped.

    `text` has quoted parts blanked, so `echo 'git reset --hard'` is not mistaken for
    running git. `words` keeps quoted parts (unquoted), so `git add ".env"` and
    `git -C "/my repo" push` can still be read."""
    quoted = []

    def stash(match):
        quoted.append(match.group()[1:-1])
        return f"\0{len(quoted) - 1}\0"

    bare = _QUOTED_RE.sub(stash, cmd.replace("\0", "").replace("\\\n", " "))
    segments = []
    for part in _SEGMENT_SPLIT_RE.split(bare):
        part = _PREFIX_RE.sub("", part).strip()
        if part:
            words = [re.sub(r"\0(\d+)\0", lambda m: quoted[int(m.group(1))], w.replace("\\", ""))
                     for w in re.split(r"(?<!\\)\s+", part)]
            segments.append((re.sub(r"\0\d+\0", "''", part), words))
    return segments


def expand(path: str) -> str:
    return os.path.expanduser(os.path.expandvars(path))


def parse_git(words: list):
    """(repo options, [subcommand, args...]) for a git command, else None."""
    if os.path.basename(words[0]) != "git":
        return None
    repo_opts, i = [], 1
    while i < len(words) and words[i].startswith("-"):
        name, eq, value = words[i].partition("=")
        if not eq and name in _GIT_VALUE_OPTS and name != "--exec-path":
            i += 1
            value = words[i] if i < len(words) else ""
        if name == "-C":
            repo_opts += ["-C", expand(value)]
        elif name in _GIT_REPO_OPTS:
            repo_opts.append(f"{name}={expand(value)}")
        i += 1
    return repo_opts, words[i:]


def current_git_branch(cwd: str, repo_opts=()) -> str:
    if not cwd:
        return ""
    try:
        res = subprocess.run(
            ["git", "-C", cwd, *repo_opts, "branch", "--show-current"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""


def pushes_to_protected(args: list, on_protected) -> bool:
    """True when `git push <args>` targets main/master, by name or because it pushes
    the current branch and that branch is protected."""
    names, tags_only, i = [], False, 0
    while i < len(args):
        if args[i] in _PUSH_VALUE_OPTS:
            i += 1
        elif args[i] == "--tags":
            tags_only = True
        elif not args[i].startswith("-"):
            names.append(args[i])
        i += 1
    targets = [n.lstrip("+").rsplit(":", 1)[-1] for n in names]
    if any(t in ("main", "master", "refs/heads/main", "refs/heads/master") for t in targets):
        return True
    refspecs = targets[1:]  # the first name is the remote
    if refspecs:
        pushes_current = any(t in ("HEAD", "@") or t.startswith("$(git ") for t in refspecs)
    else:
        pushes_current = not tags_only
    return pushes_current and on_protected()


def denied_reason(cmd: str, cwd: str) -> str:
    """Why the shell command `cmd` must be blocked, or "" if it need not be."""
    # A subshell, pipe or `||` can leave a later command in an earlier folder, so then
    # every folder the command visits counts. Otherwise only the latest `cd` does.
    visits_many = re.search(r"[(|]", _QUOTED_RE.sub("", cmd))
    dirs = [cwd]
    for text, words in command_segments(cmd):
        if words[0] in ("cd", "pushd") and len(words) > 1:
            target = os.path.join(dirs[-1], expand(words[-1]))
            if os.path.isdir(target):
                dirs = dirs + [target] if visits_many else [target]
            continue
        parsed = parse_git(words)
        if not parsed:
            if DESTRUCTIVE_CMD_RE.match(text):
                return "Destructive command blocked"
            continue
        repo_opts, rest = parsed
        if not rest:
            continue

        def on_protected() -> bool:
            return any(current_git_branch(d, repo_opts) in ("main", "master") for d in dirs)

        git_cmd = " ".join(["git", *rest])
        if rest[0] == "push" and pushes_to_protected(rest[1:], on_protected):
            return "Direct push to main/master is blocked"
        if rest[0] == "commit" and on_protected():
            return "Direct commit on main/master is blocked"
        if DESTRUCTIVE_CMD_RE.match(git_cmd):
            return "Destructive command blocked"
        if STAGING_SENSITIVE_RE.match(git_cmd.replace("\n", " ")):
            return ("Staging secrets or local AI config files (.env, GEMINI.md, CLAUDE.md, "
                    "AGENTS.md, .agents/, .claude/) is blocked")
    return ""


def needs_confirmation(cmd: str) -> bool:
    for text, words in command_segments(cmd):
        parsed = parse_git(words)
        if MUTATING_CMD_RE.match(" ".join(["git", *parsed[1]]) if parsed else text):
            return True
    return False
# --- End of shared command parsing ---

MUTATING_MCP_VERBS = {
    "create", "update", "delete", "add", "remove", "merge", "push", "assign", "transition",
    "move", "set", "upload", "start", "stop", "resize", "fork", "reply", "write",
}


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
        reason = denied_reason(cmd, cwd)
        if reason:
            print(json.dumps({"decision": "deny", "reason": f"{reason} by global guardrail: {cmd}"}))
            return
        if needs_confirmation(cmd):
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
        if is_mutating_mcp(mcp_tool):
            print(json.dumps({
                "decision": "force_ask",
                "reason": f"Mutating MCP tool {mcp_tool} requires explicit user permission."
            }))
            return

    print(json.dumps({"decision": "allow"}))


if __name__ == "__main__":
    main()

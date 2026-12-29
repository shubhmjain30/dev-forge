#!/usr/bin/env python3
"""Remove a finished dev-forge worker worktree, but only if its work has landed.

  worktree.py check  --repo <repo_root> --worktree <path>   report only
  worktree.py remove --repo <repo_root> --worktree <path>   check, then remove

Workers usually leave their changes uncommitted and the coordinator integrates
them, so "is the worktree clean?" is the wrong question. Instead, every file
the worktree changed (committed, staged, unstaged or untracked) must exist with
the same content and mode in <repo_root>: in its working tree now, or in a
commit made since the worktree branched off. Otherwise nothing is removed.

Exit codes: 0 = safe / removed, 1 = refused, 2 = could not check (not removed).
There is deliberately no force option. Git-ignored files are not protected;
`check` lists them under "ignored".
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

CLOSE_WAIT_SECONDS = 10  # a worker can take a few seconds to end after its tab closes
GITLINK = "160000"  # submodule or nested repo: git stores only a pointer to it


class CheckError(Exception):
    pass


def git(cwd: str, *args: str, env: dict | None = None) -> str:
    res = subprocess.run(["git", "-C", cwd, *args], capture_output=True, env=env)
    if res.returncode != 0:
        raise CheckError(f"git {args[0]} failed in {cwd}: {os.fsdecode(res.stderr).strip()}")
    return os.fsdecode(res.stdout)


def working_tree(cwd: str) -> str:
    """Tree ID of everything on disk (tracked + untracked), without touching the real index."""
    index = git(cwd, "rev-parse", "--path-format=absolute", "--git-path", "index").rstrip("\n")
    with tempfile.TemporaryDirectory() as tmp:
        copy = os.path.join(tmp, "index")
        if os.path.exists(index):
            shutil.copyfile(index, copy)
        env = {**os.environ, "GIT_INDEX_FILE": copy}
        git(cwd, "add", "-A", "--", ":/", env=env)
        return git(cwd, "write-tree", env=env).strip()


def raw_changes(out: str) -> list[tuple[str, str, str]]:
    """Parse `--raw -z --no-renames` output into (path, new mode, new object ID)."""
    fields = [f.lstrip("\n") if f.lstrip("\n").startswith(":") else f for f in out.split("\0")]
    changes, i = [], 0
    while i + 1 < len(fields):
        if fields[i].startswith(":"):
            _, mode, _, oid, _ = fields[i].split(" ")
            changes.append((fields[i + 1], mode, oid))
            i += 2
        else:
            i += 1
    return changes


def diff_trees(cwd: str, old: str, new: str) -> list[tuple[str, str, str]]:
    return raw_changes(git(cwd, "diff-tree", "-r", "-z", "--raw", "--no-abbrev", "--no-renames", old, new))


def unlanded_paths(repo: str, worktree: str) -> list[str]:
    base = git(worktree, "merge-base", "HEAD", git(repo, "rev-parse", "HEAD").strip()).strip()
    changed = set()
    for tree in (git(worktree, "rev-parse", "HEAD^{tree}").strip(),  # committed
                 git(worktree, "write-tree").strip(),  # staged (fails on merge conflicts)
                 working_tree(worktree)):  # on disk
        changed.update(diff_trees(worktree, base, tree))
    if not changed:
        return []
    landed = set(diff_trees(repo, base, working_tree(repo)))
    landed.update(raw_changes(git(
        repo, "log", "--format=", "-m", "-z", "--raw", "--no-abbrev", "--no-renames", f"{base}..HEAD")))
    return sorted({c[0] for c in changed if c not in landed or c[1] == GITLINK})


def live_terminals(worktree: str) -> list[str]:
    """hc terminals still open inside the worktree (empty when hc is not in use).
    Inside Herdr, not being able to list them is an error, never "none"."""
    in_herdr = bool(os.environ.get("HC_TERMINAL_SOCKET") or os.environ.get("HC_TERMINAL_ID"))
    if not shutil.which("hc"):
        if in_herdr:
            raise CheckError("inside Herdr, but the hc command was not found")
        return []
    try:
        res = subprocess.run(["hc", "ls", "--json"], capture_output=True, text=True, timeout=10)
        if res.returncode != 0:
            if in_herdr:
                raise CheckError(f"could not list hc terminals: {res.stderr.strip()}")
            return []  # hc is installed but not running
        return [t.get("name") or t.get("address") for t in json.loads(res.stdout)["terminals"]
                if t.get("state") == "live"
                and (os.path.realpath(t.get("cwd") or "/") + os.sep).startswith(worktree + os.sep)]
    except (subprocess.TimeoutExpired, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise CheckError(f"could not list hc terminals: {exc!r}")


def run(action: str, repo: str, worktree: str) -> tuple[int, dict]:
    repo, worktree = os.path.realpath(repo), os.path.realpath(worktree)
    listed = [os.path.realpath(f[len("worktree "):])
              for f in git(repo, "worktree", "list", "--porcelain", "-z").split("\0")
              if f.startswith("worktree ")]
    if worktree not in listed[1:] or worktree == os.path.realpath(git(repo, "rev-parse", "--show-toplevel").rstrip("\n")):
        raise CheckError(f"{worktree} is not a linked worktree of {repo}")
    if not os.path.isdir(worktree):
        raise CheckError(f"{worktree} no longer exists; run `git worktree prune` to clear its record")

    result = {"worktree": worktree, "removed": False}
    deadline = time.monotonic() + CLOSE_WAIT_SECONDS
    while (live := live_terminals(worktree)) and time.monotonic() < deadline:
        time.sleep(0.5)
    if live:
        return 1, {**result, "reason": "a worker terminal is still open here", "terminals": live}
    unlanded = unlanded_paths(repo, worktree)
    if unlanded:
        return 1, {**result, "reason": "work here is not in the feature branch", "unlanded": unlanded}
    if action == "check":
        ignored = git(worktree, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory")
        return 0, {**result, "safe": True, "ignored": [p for p in ignored.split("\0") if p]}
    # --force is needed because integrated changes are usually still uncommitted here.
    # Given once, it still refuses a locked worktree.
    git(repo, "worktree", "remove", "--force", worktree)
    return 0, {**result, "removed": True}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("check", "remove"))
    parser.add_argument("--repo", required=True, help="checkout that has the feature branch")
    parser.add_argument("--worktree", required=True, help="worker worktree to check or remove")
    args = parser.parse_args()
    try:
        code, result = run(args.action, args.repo, args.worktree)
    except (CheckError, OSError) as exc:
        code, result = 2, {"worktree": args.worktree, "removed": False, "error": str(exc)}
    print(json.dumps(result, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())

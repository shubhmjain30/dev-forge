#!/usr/bin/env python3
"""Clean, zero-ghost-shell Herdr stage tab & dynamic equal-split launcher for dev-forge.

Subcommands:
  open-tab   Launch the first worker of a stage in a brand-new Herdr tab
             (no placeholder zsh shell), name the tab and pane, and keep focus
             on the coordinator tab.
  add-pane   Attach an additional parallel worker into an existing stage tab
             using dynamic equal-grid splitting (1->50/50->balanced 3->2x2 grid),
             name its pane, and keep focus on the coordinator tab.
  close-tab  Close a completed stage tab (and clean up its finished hc worker
             records) once its workers are done and outputs have been read.
"""
import argparse
import json
import subprocess
import sys
import time


def run_json(cmd: list[str]) -> dict:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({' '.join(cmd)}): {res.stderr.strip() or res.stdout.strip()}")
    return json.loads(res.stdout)


def get_tab_panes(space_id: str, tab_id: str) -> list[str]:
    data = run_json(["herdr-app", "ls"])
    for space in data.get("spaces", []):
        if space.get("id") != space_id:
            continue
        for tab in space.get("tabs", []):
            if tab.get("id") == tab_id:
                return [t["pane"] for t in tab.get("terminals", []) if t.get("pane")]
    return []


def find_terminal_in_herdr(worker_name: str, space_id: str, timeout_s: float = 4.0) -> tuple[str, str, str]:
    """Return (tab_id, pane_id, terminal_id) once Herdr registers the worker."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        data = run_json(["herdr-app", "ls"])
        for space in data.get("spaces", []):
            if space.get("id") != space_id:
                continue
            for tab in space.get("tabs", []):
                for term in tab.get("terminals", []):
                    if term.get("name") == worker_name:
                        return tab["id"], term["pane"], term["terminal"]
        time.sleep(0.15)
    raise RuntimeError(f"Timed out waiting for worker '{worker_name}' in Herdr space {space_id}")


def restore_focus(orig_tab_id: str) -> None:
    if not orig_tab_id:
        return
    try:
        status = run_json(["herdr-app", "status"])
        if status.get("tab") != orig_tab_id:
            subprocess.run(
                ["herdr-app", "do", "tab.select", json.dumps({"id": orig_tab_id})],
                capture_output=True,
                text=True,
            )
    except Exception:
        pass


def launch_hc_worker(
    worker_name: str,
    cwd: str,
    labels: list[str],
    template: str | None,
    cmd_args: list[str] | None,
    task: str | None,
) -> tuple[str, dict | None]:
    cmd = ["hc", "run", "--bg", "--json", "--name", worker_name, "--cwd", cwd]
    for lbl in labels:
        cmd.extend(["--label", lbl])
    if template:
        cmd.append(template)
        if task:
            cmd.append(task)
    elif cmd_args:
        cmd.extend(cmd_args)
    else:
        raise ValueError("Provide either --template or --cmd")
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"hc run failed: {res.stderr.strip() or res.stdout.strip()}")
    data = json.loads(res.stdout)
    addr = data.get("address") or data.get("id") or data.get("terminal")
    if not addr:
        raise RuntimeError(f"Unexpected hc run JSON output: {res.stdout.strip()}")
    return addr, data.get("first_message")


def choose_split_target(existing_panes: list[str]) -> tuple[str, str]:
    """Dynamic balanced split strategy:
    - 1 pane  -> split pane[0] right  (50% | 50%)
    - 2 panes -> split pane[1] down   (50% left | 25% top-right + 25% bottom-right)
    - 3 panes -> split pane[0] down   (equal 2x2 grid: 25% each)
    - 4+ panes -> round-robin across existing panes, alternating right/down
    """
    n = len(existing_panes)
    if n == 1:
        return existing_panes[0], "right"
    if n == 2:
        return existing_panes[1], "down"
    if n == 3:
        return existing_panes[0], "down"
    target = existing_panes[n % len(existing_panes)]
    direction = "right" if (n % 2 == 0) else "down"
    return target, direction


def find_tab_terminals(tab_id: str) -> tuple[bool, list[str]]:
    """Return (tab_exists, terminal_ids) for the given Herdr tab ID."""
    data = run_json(["herdr-app", "ls"])
    for space in data.get("spaces", []):
        for tab in space.get("tabs", []):
            if tab.get("id") == tab_id:
                terms = [t["terminal"] for t in tab.get("terminals", []) if t.get("terminal")]
                return True, terms
    return False, []


def close_stage_tab(tab_id: str, orig_tab_id: str) -> dict:
    """Close a Herdr stage tab (confirmed, idempotent) and remove finished hc records."""
    exists, term_ids = find_tab_terminals(tab_id)
    if not exists:
        return {"tab": tab_id, "closed": False, "already_closed": True, "terminals": []}

    res = subprocess.run(
        ["herdr-app", "do", "tab.close", json.dumps({"id": tab_id, "confirmed": True})],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        still_exists, _ = find_tab_terminals(tab_id)
        if still_exists:
            raise RuntimeError(f"tab.close failed: {res.stderr.strip() or res.stdout.strip()}")

    for term_id in term_ids:
        subprocess.run(["hc", "rm", term_id], capture_output=True, text=True)

    if orig_tab_id and orig_tab_id != tab_id:
        restore_focus(orig_tab_id)

    return {"tab": tab_id, "closed": True, "terminals": term_ids}


def main() -> None:
    parser = argparse.ArgumentParser(description="dev-forge Herdr stage tab helper")
    sub = parser.add_subparsers(dest="action", required=True)

    for action in ("open-tab", "add-pane"):
        p = sub.add_parser(action)
        p.add_argument("--space", default="", help="Target Herdr space ID (default: active space)")
        if action == "open-tab":
            p.add_argument("--tab-name", required=True, help="Human-readable tab title (e.g. 2-build)")
        else:
            p.add_argument("--tab", required=True, help="Existing Herdr tab ID to split")
        p.add_argument("--pane-name", required=True, help="Human-readable pane title (e.g. Blind QA)")
        p.add_argument("--worker-name", required=True, help="Unique hc terminal name")
        p.add_argument("--cwd", required=True, help="Working directory / worktree path")
        p.add_argument("--template", default="", help="hc template name (e.g. implementor, blind-qa)")
        p.add_argument("--task", default="", help="Initial prompt/brief for the template")
        p.add_argument("--cmd", nargs=argparse.REMAINDER, help="Raw command args (instead of --template)")

    p_close = sub.add_parser("close-tab")
    p_close.add_argument("--tab", required=True, help="Herdr tab ID to close")

    args = parser.parse_args()
    status = run_json(["herdr-app", "status"])
    orig_tab_id = status.get("tab", "")

    if args.action == "close-tab":
        print(json.dumps(close_stage_tab(args.tab, orig_tab_id)))
        return

    space_id = args.space or status.get("space", "")
    if not space_id:
        raise RuntimeError("No active Herdr space found.")

    first_message = None
    try:
        if args.action == "open-tab":
            _, first_message = launch_hc_worker(
                worker_name=args.worker_name,
                cwd=args.cwd,
                labels=[f"herdr.space={space_id}"],
                template=args.template or None,
                cmd_args=args.cmd or None,
                task=args.task or None,
            )
            tab_id, pane_id, term_id = find_terminal_in_herdr(args.worker_name, space_id)
            subprocess.run(
                ["herdr-app", "do", "tab.rename", json.dumps({"id": tab_id, "name": args.tab_name})],
                capture_output=True,
                text=True,
            )
        else:
            existing_panes = get_tab_panes(space_id, args.tab)
            if not existing_panes:
                raise RuntimeError(f"Tab {args.tab} has no existing panes in space {space_id}")
            target_pane, direction = choose_split_target(existing_panes)

            # Start worker unattached first, then place it cleanly into the exact split slot
            term_id, first_message = launch_hc_worker(
                worker_name=args.worker_name,
                cwd=args.cwd,
                labels=[],
                template=args.template or None,
                cmd_args=args.cmd or None,
                task=args.task or None,
            )
            subprocess.run(
                ["herdr-app", "do", "pane.focus", json.dumps({"pane": target_pane})],
                capture_output=True,
                text=True,
                check=True,
            )
            deadline = time.monotonic() + 4.0
            last_err = ""
            while time.monotonic() < deadline:
                res = subprocess.run(
                    ["herdr-app", "do", "terminal.keep", json.dumps({"terminal": term_id, "place": direction})],
                    capture_output=True,
                    text=True,
                )
                if res.returncode == 0:
                    break
                last_err = res.stderr.strip() or res.stdout.strip()
                time.sleep(0.15)
            else:
                raise RuntimeError(f"terminal.keep failed: {last_err}")
            tab_id, pane_id, term_id = find_terminal_in_herdr(args.worker_name, space_id)

        subprocess.run(
            ["herdr-app", "do", "pane.rename", json.dumps({"pane": pane_id, "name": args.pane_name})],
            capture_output=True,
            text=True,
        )
    finally:
        restore_focus(orig_tab_id)

    print(json.dumps({
        "space": space_id,
        "tab": tab_id,
        "pane": pane_id,
        "terminal": term_id,
        "worker": args.worker_name,
        "first_message": first_message,
    }))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        sys.exit(1)

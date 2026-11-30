#!/usr/bin/env python3
"""dev-forge stage tabs in Herdr: a thin CLI over herdr-auto-tabs' `herdr_tabs`.

All tab/pane/split/focus logic lives in herdr-auto-tabs
(https://github.com/shubhmjain30/herdr-auto-tabs), an optional dependency that
dev-forge uses only inside Herdr. Skills gate on `herdr-agent-tab --check`, so
without herdr-auto-tabs they take the regular Agent-tool path instead.

Subcommands (interface unchanged):
  open-tab   First worker of a stage in a brand-new tab (no placeholder shell),
             tab + pane named, focus kept on the coordinator.
  add-pane   Another parallel worker split into an existing stage tab
             (balanced: 50|50 -> 50 | 25/25 -> 2x2 -> ...).
  close-tab  Close a finished stage tab and remove its hc worker records.

Workers follow the orchestrating harness: `--template implementor` launched
from Claude Code runs the `implementor-claude` template (claude --agent
dev-forge:df-implementor); from Antigravity, `implementor-agy` (agy --agent
df-implementor). Override with --harness or DEV_FORGE_WORKER_HARNESS.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

REQUIRED_API = 1
INSTALL_HINT = (
    "Install herdr-auto-tabs (https://github.com/shubhmjain30/herdr-auto-tabs): "
    "git clone it and run ./install.sh, or set HERDR_TABS_LIB to its lib/ folder."
)


def _import_herdr_tabs():
    for d in (os.environ.get("HERDR_TABS_LIB", ""), os.path.expanduser("~/.local/share/herdr-auto-tabs")):
        if d and os.path.isfile(os.path.join(d, "herdr_tabs.py")):
            sys.path.insert(0, os.path.abspath(d))
            break
    try:
        import herdr_tabs
    except ImportError:
        _fail("missing_dependency", "herdr-auto-tabs is not installed. " + INSTALL_HINT)
    if getattr(herdr_tabs, "API_VERSION", 0) != REQUIRED_API:
        _fail(
            "incompatible_dependency",
            f"herdr-auto-tabs API {getattr(herdr_tabs, 'API_VERSION', 0)} found, dev-forge needs {REQUIRED_API}. "
            "Update both to matching releases. " + INSTALL_HINT,
        )
    return herdr_tabs


HARNESS_APPS = {
    "claude": {"claude", "claude-code"},
    "agy": {"agy", "antigravity"},
}


def detect_harness(ht) -> str:
    """Which harness is orchestrating: 'claude', 'agy', or '' if unknown.

    Primary signal: the program in the calling hc terminal ($HC_TERMINAL_ID),
    which works for every harness. Fallback: Claude Code's CLAUDECODE=1.
    """
    term = os.environ.get("HC_TERMINAL_ID", "")
    if term:
        try:
            info = ht.run_json(["hc", "get", term, "--json"], timeout=5)
        except ht.HerdrError:
            info = {}
        seen = {
            str((info.get("status") or {}).get("app") or "").lower(),
            str((info.get("foreground") or {}).get("name") or "").lower(),
        }
        for harness, apps in HARNESS_APPS.items():
            if seen & apps:
                return harness
    if os.environ.get("CLAUDECODE") == "1":
        return "claude"
    return ""


def resolve_template(ht, template: str, harness: str) -> str:
    """Map a role template to its harness-specific variant (<role>-claude /
    <role>-agy) when installed; otherwise keep the plain fallback template."""
    if not template or not harness:
        return template
    try:
        names = {t.get("name") for t in ht.run_json(["hc", "templates", "--json"]).get("templates", [])}
    except ht.HerdrError:
        return template
    candidate = f"{template}-{harness}"
    return candidate if candidate in names else template


def _fail(code: str, message: str) -> None:
    print(json.dumps({"error": message, "code": code}), file=sys.stderr)
    sys.exit(2)


def main() -> None:
    parser = argparse.ArgumentParser(description="dev-forge Herdr stage tab helper (via herdr-auto-tabs)")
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
        p.add_argument("--template", default="", help="hc role template (e.g. implementor, blind-qa); "
                       "resolved to <role>-<harness> when that variant is installed")
        p.add_argument("--harness", choices=("auto", "claude", "agy"),
                       default=os.environ.get("DEV_FORGE_WORKER_HARNESS", "auto"),
                       help="Worker harness (default: auto = the orchestrating harness; "
                       "env DEV_FORGE_WORKER_HARNESS overrides)")
        p.add_argument("--task", default="", help="Initial prompt/brief for the template")
        p.add_argument("--cmd", nargs=argparse.REMAINDER, help="Raw command args (instead of --template)")

    p_close = sub.add_parser("close-tab")
    p_close.add_argument("--tab", required=True, help="Herdr tab ID to close")

    args = parser.parse_args()
    ht = _import_herdr_tabs()
    status = ht.herdr_status()
    orig_tab_id = status.get("tab", "")

    if args.action == "close-tab":
        with ht.keep_focus(bool(orig_tab_id) and orig_tab_id != args.tab, orig_tab_id):
            print(json.dumps(ht.close_tab(args.tab)))
        return

    space_id = args.space or status.get("space", "")
    if not space_id:
        raise ht.HerdrError("No active Herdr space found.")

    harness = detect_harness(ht) if args.harness == "auto" else args.harness
    template = resolve_template(ht, args.template, harness)

    with ht.keep_focus(True, orig_tab_id):
        result = ht.launch_worker(
            space_id=space_id,
            worker_name=args.worker_name,
            pane_name=args.pane_name,
            cwd=args.cwd,
            group=getattr(args, "tab_name", ""),
            tab_id=getattr(args, "tab", ""),
            force_new_tab=args.action == "open-tab",
            template=template,
            task=args.task,
            argv=args.cmd or (),
        )
    out = {k: result[k] for k in ("space", "tab", "pane", "terminal", "worker", "first_message")}
    out.update({"template": template or None, "harness": harness or None})
    print(json.dumps(out))


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        sys.exit(1)

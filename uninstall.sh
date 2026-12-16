#!/usr/bin/env bash
set -euo pipefail

echo "Removing dev-forge plugins (Antigravity & Claude Code)..."
if command -v claude >/dev/null 2>&1; then
  claude plugin uninstall dev-forge@dev-forge >/dev/null 2>&1 || true
  claude plugin marketplace remove dev-forge >/dev/null 2>&1 || true
  echo "[ok] Unregistered dev-forge from the Claude Code plugin registry"
fi
rm -rf "$HOME/.gemini/config/plugins/dev-forge"
rm -rf "$HOME/.claude/plugins/dev-forge"

echo "Removing dev-forge Herdr templates..."
for role in architect-reviewer blind-qa documenter implementor ponytail-reviewer; do
  for suffix in "" "-claude" "-agy"; do
    rm -f "$HOME/.config/herdr-core/templates/${role}${suffix}.md"
  done
done

HOOKS_JSON="$HOME/.gemini/config/hooks.json"
if [[ -f "$HOOKS_JSON" ]]; then
  python3 - "$HOOKS_JSON" << 'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
data = json.loads(p.read_text(encoding="utf-8"))
if "write-permission-gate" in data:
    del data["write-permission-gate"]
    p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print("[ok] Removed write-permission-gate from ~/.gemini/config/hooks.json")
PY
fi
rm -f "$HOME/.gemini/config/hooks/write-permission-gate.sh"

CLAUDE_SETTINGS="$HOME/.claude/settings.json"
if [[ -f "$CLAUDE_SETTINGS" ]]; then
  python3 - "$CLAUDE_SETTINGS" << 'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
data = json.loads(p.read_text(encoding="utf-8"))
pre = (data.get("hooks") or {}).get("PreToolUse")
if isinstance(pre, list):
    filtered = [
        e for e in pre
        if not any("claude-write-permission-gate.py" in (h.get("command", "")) for h in e.get("hooks", []))
    ]
    if len(filtered) != len(pre):
        data["hooks"]["PreToolUse"] = filtered
        p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print("[ok] Removed claude-write-permission-gate from ~/.claude/settings.json")
PY
fi
rm -f "$HOME/.claude/hooks/claude-write-permission-gate.py"

echo "Note: Upstream plugins (egm, ponytail, including their Claude Code registrations), Herdr vscode-links mod, and global GEMINI.md/CLAUDE.md were left untouched."
echo "      To remove them from Claude Code: claude plugin uninstall egm@egm; claude plugin uninstall ponytail@ponytail"
echo "Done. Start a new Antigravity or Claude Code session to apply."

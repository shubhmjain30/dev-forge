#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Defaults (override interactively or via CLI flags)
NON_INTERACTIVE=false
DRY_RUN=false
HARNESS="antigravity"             # antigravity | claude | both
WORKER_CLI=""                     # auto-set from HARNESS if omitted (agy for antigravity/both, claude for claude)
REVIEWER_MODEL=""
QA_MODEL=""
PONYTAIL_MODEL=""
IMPL_MODEL=""
DOC_MODEL=""
ALLOW_ARTIFACT_WRITES="true"
ALLOW_WORKTREE_WRITES="true"
INSTALL_UPSTREAM_PLUGINS="true"
INSTALL_HERDR="true"
INSTALL_SAFETY_HOOK="false"
APPEND_RULES="false"

usage() {
  cat << 'EOF'
Usage: ./install.sh [OPTIONS]

Installs the dev-forge 4-stage Elephant-Goldfish multi-agent setup for
Antigravity (CLI & GUI), Claude Code, or both — plus optional Herdr
(hc + herdr-app) visual stage tabs and VS Code link routing.

Options:
  --non-interactive                 Skip interactive prompts; use defaults/flags
  --dry-run                         Print planned actions without writing files
  --harness <target>                Target harness: antigravity|claude|both (default: antigravity)
  --worker-cli <cli>                CLI for Herdr hc templates: agy|claude|codex|pi (default: auto from --harness)
  --reviewer-model <id>             Model for Architect Reviewer
  --qa-model <id>                   Model for Blind QA
  --ponytail-model <id>             Model for Ponytail Reviewer
  --impl-model <id>                 Model for Implementor(s)
  --doc-model <id>                  Model for Documenter
  --allow-artifact-writes <bool>    Auto-allow writes inside artifact dir (true|false, default: true)
  --allow-worktree-writes <bool>    Auto-allow writes inside isolated worktrees (true|false, default: true)
  --install-upstream-plugins <bool> Clone egm + ponytail plugins if missing (true|false, default: true)
  --install-herdr <bool>            Install hc templates + vscode-links Herdr mod (true|false, default: true)
  --install-safety-hook <bool>      Opt in to the GLOBAL write-permission gate: a PreToolUse hook that, in EVERY
                                    session (not only dev-forge), asks before main-repo file writes and blocks
                                    rm -rf, git reset --hard, force-push and commits/pushes to main/master
                                    (true|false, default: false)
  --append-gemini-rules <bool>      Append recommended rules to ~/.gemini/GEMINI.md and/or ~/.claude/CLAUDE.md (default: false)
  --append-rules <bool>             Alias for --append-gemini-rules
  -h, --help                        Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --non-interactive) NON_INTERACTIVE=true; shift ;;
    --dry-run) DRY_RUN=true; shift ;;
    --harness) HARNESS="$2"; shift 2 ;;
    --worker-cli) WORKER_CLI="$2"; shift 2 ;;
    --reviewer-model) REVIEWER_MODEL="$2"; shift 2 ;;
    --qa-model) QA_MODEL="$2"; shift 2 ;;
    --ponytail-model) PONYTAIL_MODEL="$2"; shift 2 ;;
    --impl-model) IMPL_MODEL="$2"; shift 2 ;;
    --doc-model) DOC_MODEL="$2"; shift 2 ;;
    --allow-artifact-writes) ALLOW_ARTIFACT_WRITES="$2"; shift 2 ;;
    --allow-worktree-writes) ALLOW_WORKTREE_WRITES="$2"; shift 2 ;;
    --install-upstream-plugins) INSTALL_UPSTREAM_PLUGINS="$2"; shift 2 ;;
    --install-herdr) INSTALL_HERDR="$2"; shift 2 ;;
    --install-safety-hook) INSTALL_SAFETY_HOOK="$2"; shift 2 ;;
    --append-gemini-rules|--append-rules) APPEND_RULES="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

normalize_bool() {
  case "$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" in
    true|t|yes|y|1) echo "true" ;;
    false|f|no|n|0) echo "false" ;;
    *) echo "Invalid boolean value: $1 (expected true/false)" >&2; exit 1 ;;
  esac
}

py_bool() {
  if [[ "$1" == "true" ]]; then echo "True"; else echo "False"; fi
}

prompt_val() {
  local prompt_text="$1"
  local default_val="$2"
  local reply=""
  read -r -p "${prompt_text} [${default_val}]: " reply || true
  if [[ -z "$reply" ]]; then printf '%s' "$default_val"; else printf '%s' "$reply"; fi
}

apply_model_defaults() {
  local cli="$1"
  if [[ "$cli" == "claude" ]]; then
    : "${REVIEWER_MODEL:=opus}"
    : "${QA_MODEL:=opus}"
    : "${PONYTAIL_MODEL:=opus}"
    : "${IMPL_MODEL:=sonnet}"
    : "${DOC_MODEL:=haiku}"
  else
    : "${REVIEWER_MODEL:=gemini-4-carbon-high}"
    : "${QA_MODEL:=gemini-4-carbon-high}"
    : "${PONYTAIL_MODEL:=gemini-4-carbon-high}"
    : "${IMPL_MODEL:=gemini-4-hydrogen-high}"
    : "${DOC_MODEL:=gemini-4-hydrogen-medium}"
  fi
}

build_worker_cmd() {
  local cli="$1"
  local model="$2"
  case "$cli" in
    agy)
      if [[ -n "$model" ]]; then echo "agy --model $model"; else echo "agy"; fi ;;
    claude)
      if [[ -n "$model" ]]; then echo "claude --model $model"; else echo "claude"; fi ;;
    codex)
      if [[ -n "$model" ]]; then echo "codex --no-daemon --model $model"; else echo "codex --no-daemon"; fi ;;
    pi)
      if [[ -n "$model" ]]; then echo "pi --model $model"; else echo "pi"; fi ;;
    *)
      if [[ -n "$model" ]]; then echo "$cli --model $model"; else echo "$cli"; fi ;;
  esac
}

if [[ "$NON_INTERACTIVE" == "false" && -t 0 ]]; then
  echo "=== dev-forge Interactive Installer ==="
  echo "Press Enter to accept defaults shown in [brackets]."
  echo ""
  HARNESS="$(prompt_val "Target harness (antigravity|claude|both)" "$HARNESS")"
  if [[ -z "$WORKER_CLI" ]]; then
    if [[ "$HARNESS" == "claude" ]]; then WORKER_CLI="claude"; else WORKER_CLI="agy"; fi
  fi
  WORKER_CLI="$(prompt_val "Worker CLI for Herdr templates (agy|claude|codex|pi)" "$WORKER_CLI")"
  apply_model_defaults "$WORKER_CLI"
  REVIEWER_MODEL="$(prompt_val "Architect Reviewer model" "$REVIEWER_MODEL")"
  QA_MODEL="$(prompt_val "Blind QA model" "$QA_MODEL")"
  PONYTAIL_MODEL="$(prompt_val "Ponytail Reviewer model" "$PONYTAIL_MODEL")"
  IMPL_MODEL="$(prompt_val "Implementor model" "$IMPL_MODEL")"
  DOC_MODEL="$(prompt_val "Documenter model" "$DOC_MODEL")"
  INSTALL_UPSTREAM_PLUGINS="$(prompt_val "Install upstream egm + ponytail plugins if missing (true|false)" "$INSTALL_UPSTREAM_PLUGINS")"
  INSTALL_HERDR="$(prompt_val "Install Herdr hc templates + vscode-links mod (true|false)" "$INSTALL_HERDR")"
  INSTALL_SAFETY_HOOK="$(prompt_val "Opt in to GLOBAL safety gate (asks before every main-repo file write, and blocks rm -rf, git reset --hard, force-push and commits/pushes to main/master, in ALL sessions) (true|false)" "$INSTALL_SAFETY_HOOK")"
  if [[ "$(normalize_bool "$INSTALL_SAFETY_HOOK")" == "true" ]]; then
    ALLOW_ARTIFACT_WRITES="$(prompt_val "Auto-allow writes in artifact directory (true|false)" "$ALLOW_ARTIFACT_WRITES")"
    ALLOW_WORKTREE_WRITES="$(prompt_val "Auto-allow writes in isolated Git/Herdr worktrees (true|false)" "$ALLOW_WORKTREE_WRITES")"
  fi
  APPEND_RULES="$(prompt_val "Append recommended rules to global GEMINI.md / CLAUDE.md (true|false)" "$APPEND_RULES")"
else
  if [[ -z "$WORKER_CLI" ]]; then
    if [[ "$HARNESS" == "claude" ]]; then WORKER_CLI="claude"; else WORKER_CLI="agy"; fi
  fi
  apply_model_defaults "$WORKER_CLI"
fi

HARNESS="$(printf '%s' "$HARNESS" | tr '[:upper:]' '[:lower:]')"
case "$HARNESS" in
  antigravity|claude|both) ;;
  *) echo "Invalid --harness value: $HARNESS (expected antigravity|claude|both)" >&2; exit 1 ;;
esac

ALLOW_ARTIFACT_WRITES="$(normalize_bool "$ALLOW_ARTIFACT_WRITES")"
ALLOW_WORKTREE_WRITES="$(normalize_bool "$ALLOW_WORKTREE_WRITES")"
INSTALL_UPSTREAM_PLUGINS="$(normalize_bool "$INSTALL_UPSTREAM_PLUGINS")"
INSTALL_HERDR="$(normalize_bool "$INSTALL_HERDR")"
INSTALL_SAFETY_HOOK="$(normalize_bool "$INSTALL_SAFETY_HOOK")"
APPEND_RULES="$(normalize_bool "$APPEND_RULES")"

ROLES=(architect-reviewer blind-qa ponytail-reviewer implementor documenter)

# Model pin for a role in a given worker CLI. --<role>-model flags apply to
# the --worker-cli harness; any other harness gets its own tier defaults.
role_model() {
  local cli="$1" role="$2" override=""
  if [[ "$cli" == "$WORKER_CLI" ]]; then
    case "$role" in
      architect-reviewer) override="$REVIEWER_MODEL" ;;
      blind-qa)           override="$QA_MODEL" ;;
      ponytail-reviewer)  override="$PONYTAIL_MODEL" ;;
      implementor)        override="$IMPL_MODEL" ;;
      documenter)         override="$DOC_MODEL" ;;
    esac
  fi
  if [[ -n "$override" ]]; then echo "$override"; return 0; fi
  case "$cli:$role" in
    claude:implementor) echo "sonnet" ;;
    claude:documenter)  echo "haiku" ;;
    claude:*)           echo "opus" ;;
    agy:implementor)    echo "gemini-4-hydrogen-high" ;;
    agy:documenter)     echo "gemini-4-hydrogen-medium" ;;
    agy:*)              echo "gemini-4-carbon-high" ;;
    *)                  echo "" ;;
  esac
}

# Worker command for a role: claude/agy start their own dev-forge role agent
# (df-<role>); other CLIs (codex, pi) have no dev-forge agents, so plain CLI.
build_role_cmd() {
  local cli="$1" role="$2" base
  base="$(build_worker_cmd "$cli" "$(role_model "$cli" "$role")")"
  # Claude Code workers need the state dir (spec, plan, diff) and plugin rubrics,
  # which live outside the repo. Allow just those reads: --add-dir would stop every
  # interactive worker at a "do you trust this directory?" prompt. Claude expands ~.
  local rules="'Read(~/.dev-forge/runs/**)' 'Read(~/.claude/plugins/**)' 'Read(~/.claude/skills/**)'"
  if [[ "$HARNESS" == "both" ]]; then rules+=" 'Read(~/.gemini/config/plugins/**)'"; fi
  if [[ "$role" == "documenter" ]]; then rules+=" 'Edit(~/.dev-forge/runs/**)'"; fi  # also covers Write
  case "$cli" in
    claude) echo "${base/claude/claude --agent dev-forge:df-$role --allowedTools $rules}" ;;
    agy)    echo "${base/agy/agy --agent df-$role}" ;;
    *)      echo "$base" ;;
  esac
}

REVIEWER_CMD="$(build_role_cmd "$WORKER_CLI" architect-reviewer)"
QA_CMD="$(build_role_cmd "$WORKER_CLI" blind-qa)"
PONYTAIL_CMD="$(build_role_cmd "$WORKER_CLI" ponytail-reviewer)"
IMPL_CMD="$(build_role_cmd "$WORKER_CLI" implementor)"
DOC_CMD="$(build_role_cmd "$WORKER_CLI" documenter)"

INSTALL_AGY=false
INSTALL_CLAUDE=false
[[ "$HARNESS" == "antigravity" || "$HARNESS" == "both" ]] && INSTALL_AGY=true
[[ "$HARNESS" == "claude" || "$HARNESS" == "both" ]] && INSTALL_CLAUDE=true

echo ""
echo "=== Configuration Summary ==="
echo "  Target harness:          $HARNESS"
echo "  Worker CLI (Herdr):      $WORKER_CLI (fallback; workers follow the orchestrating harness)"
[[ "$INSTALL_CLAUDE" == "true" ]] && echo "  Claude role templates:   <role>-claude (claude --agent dev-forge:df-<role>)"
[[ "$INSTALL_AGY" == "true" ]] && echo "  Antigravity templates:   <role>-agy (agy --agent df-<role>)"
echo "  Architect Reviewer cmd:  $REVIEWER_CMD"
echo "  Blind QA cmd:            $QA_CMD"
echo "  Ponytail Reviewer cmd:   $PONYTAIL_CMD"
echo "  Implementor cmd:         $IMPL_CMD"
echo "  Documenter cmd:          $DOC_CMD"
echo "  ALLOW_ARTIFACT_WRITES:   $ALLOW_ARTIFACT_WRITES"
echo "  ALLOW_WORKTREE_WRITES:   $ALLOW_WORKTREE_WRITES"
echo "  Upstream plugins:        $INSTALL_UPSTREAM_PLUGINS"
echo "  Herdr integration:       $INSTALL_HERDR"
echo "  Global safety hook:      $INSTALL_SAFETY_HOOK"
echo "  Append global rules:     $APPEND_RULES"
echo "  Dry run:                 $DRY_RUN"
echo ""

if [[ "$DRY_RUN" == "true" ]]; then
  echo "[dry-run] Would install:"
  if [[ "$INSTALL_AGY" == "true" ]]; then
    echo "  - Antigravity plugin: ~/.gemini/config/plugins/dev-forge/"
    [[ "$INSTALL_SAFETY_HOOK" == "true" ]] && echo "  - Antigravity hook:   ~/.gemini/config/hooks/write-permission-gate.sh (merged into ~/.gemini/config/hooks.json)"
    [[ "$INSTALL_UPSTREAM_PLUGINS" == "true" ]] && echo "  - Antigravity deps:   ~/.gemini/config/plugins/{egm,ponytail} (if missing)"
    [[ "$APPEND_RULES" == "true" ]] && echo "  - Antigravity rules:  append docs/GEMINI.md.snippet to ~/.gemini/GEMINI.md"
  fi
  if [[ "$INSTALL_CLAUDE" == "true" ]]; then
    echo "  - Claude Code plugin: ~/.claude/plugins/dev-forge/ (.claude-plugin/ + hooks + agents + skills)"
    [[ "$INSTALL_SAFETY_HOOK" == "true" ]] && echo "  - Claude Code hook:   ~/.claude/hooks/claude-write-permission-gate.py (merged into ~/.claude/settings.json)"
    [[ "$INSTALL_UPSTREAM_PLUGINS" == "true" ]] && echo "  - Claude Code deps:   ~/.claude/plugins/{egm,ponytail} (if missing)"
    [[ "$APPEND_RULES" == "true" ]] && echo "  - Claude Code rules:  append docs/CLAUDE.md.snippet to ~/.claude/CLAUDE.md"
  fi
  [[ "$INSTALL_HERDR" == "true" ]] && echo "  - Herdr:              ~/.config/herdr-core/templates/<role>{,-claude,-agy}.md + ~/.config/herdr-app/mods/vscode-links/"
  exit 0
fi

patch_gate_flags() {
  local gate_file="$1"
  python3 - "$gate_file" "$(py_bool "$ALLOW_ARTIFACT_WRITES")" "$(py_bool "$ALLOW_WORKTREE_WRITES")" << 'PY'
import pathlib, re, sys
p = pathlib.Path(sys.argv[1])
art_val, wt_val = sys.argv[2], sys.argv[3]
text = p.read_text(encoding="utf-8")
text = re.sub(r"^ALLOW_ARTIFACT_WRITES\s*=\s*(True|False)", f"ALLOW_ARTIFACT_WRITES = {art_val}", text, flags=re.M)
text = re.sub(r"^ALLOW_WORKTREE_WRITES\s*=\s*(True|False)", f"ALLOW_WORKTREE_WRITES = {wt_val}", text, flags=re.M)
p.write_text(text, encoding="utf-8")
PY
}

# True if Claude Code already has plugin "$1" installed (from any marketplace) or a
# marketplace named "$1". If the CLI output can't be read, assume it is there.
claude_has_plugin() {
  local plugins markets
  plugins="$(claude plugin list --json 2>/dev/null)" || return 0
  markets="$(claude plugin marketplace list --json 2>/dev/null)" || return 0
  python3 - "$1" "$plugins" "$markets" << 'PY'
import json, sys
name = sys.argv[1]
try:
    plugins, markets = json.loads(sys.argv[2]), json.loads(sys.argv[3])
except ValueError:
    sys.exit(0)
found = any(p.get("id", "").split("@")[0] == name for p in plugins) or any(m.get("name") == name for m in markets)
sys.exit(0 if found else 1)
PY
}

append_rule_block() {
  local target_file="$1"
  local snippet_file="$2"
  mkdir -p "$(dirname "$target_file")"
  if [[ -f "$target_file" ]] && grep -q "dev-forge-rules-start" "$target_file"; then
    # Refresh in place so updated snippets reach existing installs.
    python3 - "$target_file" "$snippet_file" << 'PY'
import pathlib, re, sys
target, snippet = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]).read_text(encoding="utf-8")
block = "<!-- dev-forge-rules-start -->\n" + snippet.rstrip("\n") + "\n<!-- dev-forge-rules-end -->"
text = target.read_text(encoding="utf-8")
text = re.sub(r"<!-- dev-forge-rules-start -->.*?<!-- dev-forge-rules-end -->", lambda _m: block, text, count=1, flags=re.S)
target.write_text(text, encoding="utf-8")
PY
    echo "[ok] Refreshed dev-forge rules in $target_file"
  else
    {
      echo ""
      echo "<!-- dev-forge-rules-start -->"
      cat "$snippet_file"
      echo "<!-- dev-forge-rules-end -->"
    } >> "$target_file"
    echo "[ok] Appended recommended rules to $target_file"
  fi
}

# =====================================================================
# A. Antigravity installation
# =====================================================================
if [[ "$INSTALL_AGY" == "true" ]]; then
  PLUGIN_DST="$HOME/.gemini/config/plugins/dev-forge"
  mkdir -p "$HOME/.gemini/config/plugins"
  rm -rf "$PLUGIN_DST"
  cp -R "$SCRIPT_DIR/plugin/dev-forge" "$PLUGIN_DST"
  chmod +x "$PLUGIN_DST/hooks/"*.py "$PLUGIN_DST/scripts/"*.py
  echo "[ok] Installed Antigravity plugin -> $PLUGIN_DST"

  if [[ "$INSTALL_SAFETY_HOOK" == "true" ]]; then
  HOOKS_DIR="$HOME/.gemini/config/hooks"
  GATE_DST="$HOOKS_DIR/write-permission-gate.sh"
  mkdir -p "$HOOKS_DIR"
  cp "$SCRIPT_DIR/global-hooks/write-permission-gate.sh" "$GATE_DST"
  patch_gate_flags "$GATE_DST"
  chmod +x "$GATE_DST"

  HOOKS_JSON="$HOME/.gemini/config/hooks.json"
  python3 - "$HOOKS_JSON" "$GATE_DST" << 'PY'
import json, pathlib, sys
hooks_path = pathlib.Path(sys.argv[1])
gate_path = sys.argv[2]
data = json.loads(hooks_path.read_text(encoding="utf-8")) if hooks_path.is_file() else {}
data["write-permission-gate"] = {
    "PreToolUse": [
        {
            "matcher": "write_file|edit_file|run_command|call_mcp_tool",
            "hooks": [
                {
                    "type": "command",
                    "command": f"python3 '{gate_path}'",
                    "timeout": 10
                }
            ]
        }
    ]
}
hooks_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PY
  echo "[ok] Installed Antigravity gate hook -> $GATE_DST (merged into $HOOKS_JSON)"
  echo "     Note: this gate is GLOBAL (every agy session). Remove it with ./uninstall.sh."
  else
    echo "[skip] Global safety gate (Antigravity): opt in with --install-safety-hook true"
    [[ -f "$HOME/.gemini/config/hooks/write-permission-gate.sh" ]] && echo "       (an existing gate from a previous install is left in place; ./uninstall.sh removes it)"
  fi

  if [[ "$INSTALL_UPSTREAM_PLUGINS" == "true" ]]; then
    if [[ ! -d "$HOME/.gemini/config/plugins/egm" ]]; then
      git clone --depth 1 https://github.com/google/elephant-goldfish-model.git "$HOME/.gemini/config/plugins/egm"
      echo "[ok] Cloned upstream egm plugin (Antigravity)"
    else
      echo "[skip] egm plugin already installed (Antigravity)"
    fi
    if [[ ! -d "$HOME/.gemini/config/plugins/ponytail" ]]; then
      git clone --depth 1 https://github.com/DietrichGebert/ponytail.git "$HOME/.gemini/config/plugins/ponytail"
      echo "[ok] Cloned upstream ponytail plugin (Antigravity)"
    else
      echo "[skip] ponytail plugin already installed (Antigravity)"
    fi
  fi

  if [[ "$APPEND_RULES" == "true" ]]; then
    append_rule_block "$HOME/.gemini/GEMINI.md" "$SCRIPT_DIR/docs/GEMINI.md.snippet"
  fi
fi

# =====================================================================
# B. Claude Code installation
# =====================================================================
if [[ "$INSTALL_CLAUDE" == "true" ]]; then
  CLAUDE_PLUGIN_DST="$HOME/.claude/plugins/dev-forge"
  mkdir -p "$HOME/.claude/plugins" "$HOME/.claude/hooks" "$HOME/.dev-forge/runs"
  rm -rf "$CLAUDE_PLUGIN_DST"
  cp -R "$SCRIPT_DIR/plugin/dev-forge" "$CLAUDE_PLUGIN_DST"
  chmod +x "$CLAUDE_PLUGIN_DST/hooks/"*.py "$CLAUDE_PLUGIN_DST/scripts/"*.py
  echo "[ok] Installed Claude Code plugin -> $CLAUDE_PLUGIN_DST"

  if [[ "$INSTALL_SAFETY_HOOK" == "true" ]]; then
  CLAUDE_GATE_DST="$HOME/.claude/hooks/claude-write-permission-gate.py"
  cp "$SCRIPT_DIR/global-hooks/claude-write-permission-gate.py" "$CLAUDE_GATE_DST"
  patch_gate_flags "$CLAUDE_GATE_DST"
  chmod +x "$CLAUDE_GATE_DST"

  CLAUDE_SETTINGS="$HOME/.claude/settings.json"
  python3 - "$CLAUDE_SETTINGS" "$CLAUDE_GATE_DST" << 'PY'
import json, pathlib, sys
settings_path = pathlib.Path(sys.argv[1])
gate_path = sys.argv[2]
data = json.loads(settings_path.read_text(encoding="utf-8")) if settings_path.is_file() else {}
hooks = data.setdefault("hooks", {})
pre = hooks.setdefault("PreToolUse", [])
cmd_str = f"python3 '{gate_path}'"
# Replace existing dev-forge gate entry if present; preserve all other hooks
pre = [
    entry for entry in pre
    if not any("claude-write-permission-gate.py" in (h.get("command", "")) for h in entry.get("hooks", []))
]
pre.append({
    "matcher": "Write|Edit|MultiEdit|NotebookEdit|Bash|mcp__.*",
    "hooks": [
        {
            "type": "command",
            "command": cmd_str,
            "timeout": 10
        }
    ]
})
hooks["PreToolUse"] = pre
settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PY
  echo "[ok] Installed Claude Code gate hook -> $CLAUDE_GATE_DST (merged into $CLAUDE_SETTINGS)"
  echo "     Note: this gate is GLOBAL (every claude session). Remove it with ./uninstall.sh."
  else
    echo "[skip] Global safety gate (Claude Code): opt in with --install-safety-hook true"
    [[ -f "$HOME/.claude/hooks/claude-write-permission-gate.py" ]] && echo "       (an existing gate from a previous install is left in place; ./uninstall.sh removes it)"
  fi

  if [[ "$INSTALL_UPSTREAM_PLUGINS" == "true" ]]; then
    if [[ ! -d "$HOME/.claude/plugins/egm" ]]; then
      git clone --depth 1 https://github.com/google/elephant-goldfish-model.git "$HOME/.claude/plugins/egm"
      echo "[ok] Cloned upstream egm plugin (Claude Code)"
    else
      echo "[skip] egm plugin already installed (Claude Code)"
    fi
    if [[ ! -d "$HOME/.claude/plugins/ponytail" ]]; then
      git clone --depth 1 https://github.com/DietrichGebert/ponytail.git "$HOME/.claude/plugins/ponytail"
      echo "[ok] Cloned upstream ponytail plugin (Claude Code)"
    else
      echo "[skip] ponytail plugin already installed (Claude Code)"
    fi
  fi

  if command -v claude >/dev/null 2>&1; then
    claude plugin marketplace add "$CLAUDE_PLUGIN_DST" >/dev/null 2>&1 || true
    claude plugin install dev-forge@dev-forge >/dev/null 2>&1 || true
    claude plugin enable dev-forge@dev-forge >/dev/null 2>&1 || true
    echo "[ok] Registered dev-forge with Claude Code plugin registry"
    if [[ "$INSTALL_UPSTREAM_PLUGINS" == "true" ]]; then
      for dep in egm ponytail; do
        if [[ -d "$HOME/.claude/skills/$dep" ]] || claude_has_plugin "$dep"; then
          # Never override a user's existing setup (e.g. a GitHub-sourced marketplace or a standalone skill).
          echo "[skip] $dep is already set up in Claude Code (plugin, marketplace or ~/.claude/skills/$dep); left as is"
        elif [[ -d "$HOME/.claude/plugins/$dep" ]]; then
          claude plugin marketplace add "$HOME/.claude/plugins/$dep" >/dev/null 2>&1 || true
          claude plugin install "$dep@$dep" >/dev/null 2>&1 || true
          claude plugin enable "$dep@$dep" >/dev/null 2>&1 || true
          echo "[ok] Registered $dep with Claude Code plugin registry"
        fi
      done
    fi
  else
    echo "[note] 'claude' CLI not found; load later via: claude --plugin-dir $CLAUDE_PLUGIN_DST"
  fi

  if [[ "$APPEND_RULES" == "true" ]]; then
    append_rule_block "$HOME/.claude/CLAUDE.md" "$SCRIPT_DIR/docs/CLAUDE.md.snippet"
  fi
fi

# =====================================================================
# C. Optional Herdr templates & vscode-links mod
# =====================================================================
if [[ "$INSTALL_HERDR" == "true" ]]; then
  TPL_DST="$HOME/.config/herdr-core/templates"
  mkdir -p "$TPL_DST"
  # Per role: <role>-claude / <role>-agy for each installed harness (each starts
  # that harness's own df-<role> agent; herdr-stage.py picks the one matching
  # the orchestrating harness), plus a plain <role> fallback for --worker-cli.
  TPL_SPECS=()
  for role in "${ROLES[@]}"; do
    TPL_SPECS+=("$role|$role|$(build_role_cmd "$WORKER_CLI" "$role")")
    if [[ "$INSTALL_CLAUDE" == "true" ]]; then TPL_SPECS+=("$role-claude|$role|$(build_role_cmd claude "$role")"); fi
    if [[ "$INSTALL_AGY" == "true" ]]; then TPL_SPECS+=("$role-agy|$role|$(build_role_cmd agy "$role")"); fi
  done
  python3 - "$SCRIPT_DIR/herdr-templates" "$TPL_DST" "${TPL_SPECS[@]}" << 'PY'
import pathlib, sys
src_dir, dst_dir = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
for spec in sys.argv[3:]:
    name, src, cmd = spec.split("|", 2)
    txt = (src_dir / f"{src}.md").read_text(encoding="utf-8")
    txt = txt.replace("{{NAME}}", name).replace("{{CMD}}", cmd)
    (dst_dir / f"{name}.md").write_text(txt, encoding="utf-8")
    print(f"       {name:<28} {cmd}")
PY
  echo "[ok] Installed Herdr hc templates -> $TPL_DST"

  # Visible stage tabs come from herdr-auto-tabs (optional dependency: its
  # shared library drives herdr-stage.py, and `herdr-agent-tab --check` gates
  # Herdr mode in the skills). Never fetched automatically; just reported.
  HAT_LIB="${HERDR_TABS_LIB:-$HOME/.local/share/herdr-auto-tabs}/herdr_tabs.py"
  if [[ -f "$HAT_LIB" ]] && command -v herdr-agent-tab >/dev/null 2>&1; then
    echo "[ok] herdr-auto-tabs found ($HAT_LIB): visible Herdr stage tabs enabled"
  else
    echo "[note] herdr-auto-tabs is not installed, so dev-forge will use its non-Herdr (Agent tool) path."
    echo "       For visible Herdr stage tabs, install it:"
    echo "         git clone https://github.com/shubhmjain30/herdr-auto-tabs.git && ./herdr-auto-tabs/install.sh"
  fi

  MOD_DST="$HOME/.config/herdr-app/mods/vscode-links"
  mkdir -p "$MOD_DST"
  cp "$SCRIPT_DIR/herdr-mods/vscode-links/mod.json" "$MOD_DST/mod.json"
  cp "$SCRIPT_DIR/herdr-mods/vscode-links/link.js" "$MOD_DST/link.js"
  echo "[ok] Installed Herdr vscode-links mod -> $MOD_DST"

  if command -v herdr-app >/dev/null 2>&1; then
    herdr-app check "$MOD_DST" || true
    if [[ ! -f "$HOME/.config/herdr-app/layouts/main-vscode.json" ]]; then
      herdr-app do layout.clone '{"name":"main","as":"main-vscode"}' >/dev/null 2>&1 || true
    fi
    if [[ -f "$HOME/.config/herdr-app/layouts/main-vscode.json" ]]; then
      python3 - "$HOME/.config/herdr-app/layouts/main-vscode.json" << 'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
data = json.loads(p.read_text(encoding="utf-8"))
handlers = data.get("link_handlers") or []
if "vscode-links" not in handlers:
    handlers.insert(0, "vscode-links")
data["link_handlers"] = handlers
p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PY
      herdr-app do layout.switch '{"name":"main-vscode"}' >/dev/null 2>&1 || true
      echo "[ok] Enabled vscode-links on Herdr layout 'main-vscode'"
    fi
  else
    echo "[note] herdr-app not found in PATH; skipped layout activation."
  fi
fi

echo ""
echo "=== Install Complete ==="
if [[ "$INSTALL_AGY" == "true" ]]; then
  echo "Antigravity: Start a NEW agy / Antigravity App session and run:"
  echo "  /dev-forge:pipeline <describe your task>"
fi
if [[ "$INSTALL_CLAUDE" == "true" ]]; then
  echo "Claude Code: Run 'claude' (or 'claude --plugin-dir ~/.claude/plugins/dev-forge') and invoke:"
  echo "  /dev-forge:pipeline <describe your task>"
fi

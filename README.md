# Dev-Forge (Elephant-Goldfish Multi-Agent SDLC)

A portable, 4-stage **Elephant-Goldfish** multi-agent development pipeline for **Google Antigravity (CLI & GUI)** and **Claude Code**—with optional **Herdr (`hc` + `herdr-app`)** visual stage tabs, dynamic equal pane splitting, and automatic **Cmd/Ctrl+Click -> VS Code** routing across isolated Git worktrees.

---

## Architecture Overview

Inspired by the [Elephant-Goldfish Model (EGM)](https://github.com/google/elephant-goldfish-model), **Dev-Forge** separates **persistent coordinators ("Elephants")** that hold context and talk to you from **fresh-context workers & auditors ("Goldfish")** that start with zero conversational bias.

```mermaid
flowchart TD
    U["Human Developer"] <--> S1["Stage 1: Architect (Elephant)<br/>plan-loop + EGM"]
    S1 <-->|"To-and-fro (max 5 rounds)"| AR1["Architect Reviewer (Goldfish)<br/>Specs, Security, Frozen Interface Contract"]
    S1 -->|"Frozen spec.md + plan.md"| S2["Stage 2: Tech Lead<br/>build-loop (Feature Branch)"]
    S2 --> I1["Implementor 1..N<br/>Isolated Git Worktree(s)"]
    S2 --> QA["Blind QA (Goldfish)<br/>Pre-Impl Worktree (NO Impl Code)"]
    I1 --> M["Integrate & Run Tests via hc"]
    QA --> M
    M -->|"Fail -> Arbitrate vs spec.md (max 3 rounds)"| S2
    M -->|"All Tests Green"| S3["Stage 3: Dual Code Review<br/>review-loop"]
    S3 --> PR["Ponytail Reviewer (Goldfish)<br/>Bugs, Security, Scale, YAGNI/Bloat"]
    S3 --> AR3["Architect Reviewer (Goldfish)<br/>Spec Drift, Boundaries, Concurrency"]
    PR --> R["Synthesized Report -> Human Sign-Off"]
    AR3 --> R
    R -->|"Approved Fixes (max 3 rounds)"| I1
    R -->|"Ship / PASS"| S4["Stage 4: Documenter (Goldfish)<br/>Diff-Grounded Docs + Mermaid Diagrams"]
```

### Key Guarantees
- **True Blind QA:** Blind QA runs in an isolated Git worktree forked from the pre-implementation commit and receives **only** `spec.md` + the **Frozen Interface Contract**—it physically cannot read Implementor code while authoring black-box tests.
- **No Infinite Loops:** Every to-and-fro loop enforces a severity gate (only Blockers/Majors loop), a **Settled Findings Ledger** (contested/accepted risks are not re-opened), and a hard round cap.
- **Clean Git Repos:** All intermediate working state (`spec.md`, `plan.md`, `code_review_report.md`, `pipeline_state.md`) lives in Antigravity's conversation artifact directory (`~/.gemini/.../brain/<id>/`) or `~/.dev-forge/runs/<slug>/` (Claude Code), never polluting your repository.

---

## Prerequisites & Harness Compatibility

| Component | Required? | Compatibility |
| :--- | :--- | :--- |
| **Antigravity (`agy` / App)** or **Claude Code (`claude`)** | Required (either or both) | Full plugin, skills, subagents, isolated worktrees, and lifecycle hooks |
| **Python 3.9+** | Required | Hooks, `herdr-stage.py`, and safe JSON merging |
| **Git** | Required | Isolated worktrees & branch guardrails |
| **Herdr (`hc` + `herdr-app`)** | Optional (Recommended) | Visible stage tabs, dynamic 2×2 equal splits, and multi-CLI workers (`agy`, `claude`, `codex`, `pi`) |
| **[herdr-auto-tabs](https://github.com/shubhmjain30/herdr-auto-tabs)** | Optional (needed for Herdr mode) | Shared Herdr tab/split library used by `herdr-stage.py`, plus `herdr-agent-tab --check`, the gate every skill uses to decide Herdr vs. non-Herdr mode |
| **VS Code (`code` CLI)** | Optional | Cmd/Ctrl+Click opening worktree files in VS Code via `vscode-links` |
| **`ruff`** | Optional | Fast non-mutating Python lint checks in `PostToolUse` hook |

### With Herdr vs. Without Herdr

| Capability | Without Herdr (Antigravity / Claude Code only) | With Herdr (`hc` + `herdr-app`) |
| :--- | :--- | :--- |
| **4-Stage Pipeline & Isolated Blind QA** | Full support via `invoke_subagent` (`workspace="branch"`) or Claude Code `Agent` (`isolation: "worktree"`) | Full support via interactive `hc` workers in `<repo_root>/../.worktrees/<repo>/` |
| **Worker Visibility** | `/agents` (Antigravity CLI), **Overview -> Subagents** (GUI), or Claude Code subagent view | Live equal-split stage tabs (`1-plan`, `2-build`, `3-review-docs`) while keeping focus on coordinator |
| **Model & CLI Selection per Role** | Subagent tier/model frontmatter | Workers run in the **orchestrating harness** (Claude Code → `claude --agent dev-forge:df-<role>`, Antigravity → `agy --agent df-<role>`) with exact model pins per role (Opus/Sonnet/Haiku or Carbon/Hydrogen) |
| **Slow Tests / Builds** | Standard shell tool | Persistent non-blocking `hc run --bg` terminals |
| **Worktree File Links** | Standard terminal/GUI links | Cmd/Ctrl+Click opens exact `:line` in VS Code (new window per worktree) |

> **Claude Code details:** See [docs/claude.md](docs/claude.md) for `omitClaudeMd: true` Goldfish isolation, `claude --plugin-dir` / marketplace installation, and `~/.dev-forge/runs/` state paths.

---

## Quickstart

> **Which repos do I need?** Not on Herdr? Install **dev-forge** alone; it runs fully on Antigravity or Claude Code subagents. On Herdr and want live split stage tabs? Also install [herdr-auto-tabs](https://github.com/shubhmjain30/herdr-auto-tabs) (`git clone https://github.com/shubhmjain30/herdr-auto-tabs.git && ./herdr-auto-tabs/install.sh`).

### 1. Clone & Run the Interactive Installer

```bash
git clone https://github.com/shubhmjain30/dev-forge.git
cd dev-forge
./install.sh
```

> **Check your model IDs first (Antigravity / Herdr):** the default Herdr templates pin `gemini-4-carbon-high` / `gemini-4-hydrogen-high` / `gemini-4-hydrogen-medium`. Run `agy models` and, if your account lists different IDs, pass them at the prompts (or via `--reviewer-model`, `--impl-model`, …); otherwise Herdr workers fail at launch.

> **Optional global safety hook (off by default).** `--install-safety-hook true` adds a **global** `PreToolUse` gate to `~/.gemini/config/hooks.json` and/or `~/.claude/settings.json`. In **every** session, not only dev-forge ones, it asks before main-repo file writes and **blocks** `rm -rf`, `git reset --hard`, force-push, and commits/pushes to `main`/`master`. dev-forge works without it. `./uninstall.sh` removes it. See [Safety Hooks](#1-global-safety-hooks) below.

The installer interactively prompts you (with sensible defaults) for:
- Worker CLI (`agy` | `claude` | `codex` | `pi`)
- Model per role (Architect Reviewer, Blind QA, Ponytail Reviewer, Implementor, Documenter)
- Whether to clone upstream plugins (`egm` + `ponytail`)
- Whether to install Herdr templates + `vscode-links` mod
- Whether to opt in to the global safety hook (default: no; if yes, `ALLOW_ARTIFACT_WRITES` / `ALLOW_WORKTREE_WRITES`)
- Whether to append recommended rules (`docs/GEMINI.md.snippet`) to `~/.gemini/GEMINI.md`

### 2. Non-Interactive / Scripted Install (All Flags)

```bash
# Antigravity (default Gemini 4 Neon / Carbon / Hydrogen mix)
./install.sh --non-interactive \
  --harness antigravity \
  --worker-cli agy \
  --reviewer-model gemini-4-carbon-high \
  --qa-model gemini-4-carbon-high \
  --ponytail-model gemini-4-carbon-high \
  --impl-model gemini-4-hydrogen-high \
  --doc-model gemini-4-hydrogen-medium \
  --allow-artifact-writes true \
  --allow-worktree-writes true \
  --install-upstream-plugins true \
  --install-herdr true \
  --install-safety-hook false \
  --append-rules false

# Claude Code (auto-defaults to claude CLI + opus / sonnet / haiku)
./install.sh --non-interactive --harness claude

# Both Antigravity and Claude Code
./install.sh --non-interactive --harness both
```

Use `--dry-run` with any combination of flags to preview changes without touching your machine.

### 3. Start a Pipeline

Open a **new** session in your repository and run the pipeline:

- **Antigravity:** start `agy` (or a new Antigravity App conversation), then `/dev-forge:pipeline <describe your feature or ticket>`
- **Claude Code:** start `claude`, then `/dev-forge:pipeline <describe your feature or ticket>`

Or invoke any stage individually:
- `/dev-forge:plan-loop` — Stage 1 (EGM Spec/Plan + Interface Contract <-> Architect Reviewer)
- `/dev-forge:build-loop` — Stage 2 (Parallel Worktree Implementors + Blind QA + Fix Loop)
- `/dev-forge:review-loop` — Stage 3 (Parallel Ponytail + Architect Code Review Loop)
- `/dev-forge:document` — Stage 4 (Diff-grounded technical docs + Mermaid diagrams)

---

## Plugins Used & How to Add More

### Installed Plugins (`~/.gemini/config/plugins/`)

| Plugin | Source | Role in Pipeline |
| :--- | :--- | :--- |
| **`dev-forge`** | Bundled (`plugin/dev-forge/`) | 6 custom subagents, 5 stage skills, 3 templates, 3 workflow hooks, `herdr-stage.py`, `worktree.py` |
| **`egm`** | https://github.com/google/elephant-goldfish-model | Stage 1 brainstorming, spec drafting, and multi-lens Goldfish review |
| **`ponytail`** | https://github.com/DietrichGebert/ponytail | Stage 3 `ponytail-review` rubric (bugs, security, scale, YAGNI/code bloat) |

### Adding a New Plugin, Agent, or Skill

Antigravity automatically discovers global customizations under `~/.gemini/config/`:

1. **Install a third-party plugin:**
   ```bash
   git clone <plugin-repo-url> ~/.gemini/config/plugins/<plugin-name>
   ```
   *(Any directory containing `plugin.json` inside `~/.gemini/config/plugins/` is auto-loaded on the next session. Toggle plugins via `agy plugin enable|disable <name>`.)*
2. **Add a custom subagent to `dev-forge`:**
   Create `~/.gemini/config/plugins/dev-forge/agents/<role>.md` with YAML frontmatter:
   ```markdown
   ---
   name: df-security-auditor
   description: Read-only security specialist auditing auth, secrets, and injection risks.
   subagent: true
   mainAgent: true
   model: pro
   ---
   # Role
   ...
   ```
   *(Tip: Omit `tools:` in frontmatter unless you verify exact tool names; misspelled tool names can hang subagents. `mainAgent: true` is required for `agy --agent df-<role>`, which Herdr workers use; it still works as a subagent.)*
3. **Add matching Herdr `hc` templates (optional, for visible tabs & exact model pins):**
   Create `~/.config/herdr-core/templates/<role>-agy.md` (and `<role>-claude.md` with `command: claude --agent dev-forge:df-<role> --model <model>` for Claude Code); `herdr-stage.py` picks the variant matching the orchestrating harness. A plain `<role>.md` is the fallback. Example:
   ```markdown
   ---
   name: security-auditor-agy
   description: Read-only security specialist.
   command: agy --agent df-security-auditor --model gemini-4-carbon-high
   ---
   ...
   ```
   Verify with `hc templates`.

---

## Hooks Configuration

Hooks are split cleanly into **global safety hooks** and **plugin workflow hooks** (Antigravity merges both automatically):

### 1. Global Safety Hooks
*Opt-in: installed only with `--install-safety-hook true`. Once installed they apply to every session, not only dev-forge ones.*

- **Antigravity:** `~/.gemini/config/hooks/write-permission-gate.sh` (merged into `~/.gemini/config/hooks.json` without touching `herdr-agent-state.sh`).
- **Claude Code:** `~/.claude/hooks/claude-write-permission-gate.py` (merged into `~/.claude/settings.json` under `hooks.PreToolUse` without touching other user hooks).

| Tier | Policy | What It Covers |
| :--- | :--- | :--- |
| **Hard `deny`** | Always blocked | `git push` or `git commit` on `main`/`master`; destructive commands (`git push --force`, `git reset --hard`, `git clean -fd`, `git checkout -- .`, `git restore .`, `git branch -D`, `rm -rf`); `git add` staging `.env`, `CLAUDE.md`, `GEMINI.md`, `AGENTS.md`, `.agents/`, or `.claude/`; MCP writes to `main`/`master`. |
| **Scoped `allow`** | Configurable booleans | Writes inside `artifactDirectoryPath` (`ALLOW_ARTIFACT_WRITES`) and isolated Git/`~/.herdr/worktrees/` worktrees (`ALLOW_WORKTREE_WRITES`). Sensitive files (`.env`, `CLAUDE.md`, `GEMINI.md`, etc.) are **never** auto-allowed. |
| **Default `force_ask`** | Prompts user | All main-repo `write_file`/`edit_file` calls, `git commit`/`push`/`merge`/`rebase`, and mutating MCP calls. |

**Toggling booleans after install:** Edit lines 10–11 of `~/.gemini/config/hooks/write-permission-gate.sh` (or re-run `./install.sh --non-interactive --install-safety-hook true --allow-worktree-writes false`):
```python
ALLOW_ARTIFACT_WRITES = True
ALLOW_WORKTREE_WRITES = True   # Set False if you want to approve every worktree file edit manually
```

### 2. Plugin Workflow Hooks (`~/.gemini/config/plugins/dev-forge/hooks.json`)

| Event | Script | Purpose |
| :--- | :--- | :--- |
| **`PreInvocation`** | `hooks/inject-pipeline-state.py` | On invocation 1 of a turn, injects a 1-line summary from `pipeline_state.md` so the coordinator never loses stage/spec context after compaction. |
| **`PostToolUse`** | `hooks/fast-lint.py` (5s timeout) | Runs non-mutating `ruff check --quiet` on edited `.py` files and logs warnings to `<artifactDirectoryPath>/lint_warnings.log`. |
| **`Stop`** | `hooks/stage-exit-guard.py` | Sends a macOS notification (`osascript`) when `pipeline_state.md` enters `AWAITING_USER_SIGNOFF`. |

---

## Model Tiering & How to Change Models

### Which harness runs the workers?
Inside Herdr, **the orchestrating harness decides**: each role runs that harness's own dev-forge agent, with the model pinned for that role. `herdr-stage.py --template <role>` detects the harness from the calling `hc` terminal (fallback: `CLAUDECODE=1`) and launches the `<role>-<harness>` template:

| Role | Claude Code orchestrator (`<role>-claude`) | Antigravity orchestrator (`<role>-agy`) |
| :--- | :--- | :--- |
| Architect Reviewer | `claude --agent dev-forge:df-architect-reviewer --model opus` | `agy --agent df-architect-reviewer --model gemini-4-carbon-high` |
| Blind QA | `claude --agent dev-forge:df-blind-qa --model opus` | `agy --agent df-blind-qa --model gemini-4-carbon-high` |
| Ponytail Reviewer | `claude --agent dev-forge:df-ponytail-reviewer --model opus` | `agy --agent df-ponytail-reviewer --model gemini-4-carbon-high` |
| Implementor | `claude --agent dev-forge:df-implementor --model sonnet` | `agy --agent df-implementor --model gemini-4-hydrogen-high` |
| Documenter | `claude --agent dev-forge:df-documenter --model haiku` | `agy --agent df-documenter --model gemini-4-hydrogen-medium` |

Templates are rendered for each installed harness (`--harness claude|antigravity|both`). Force a harness with `herdr-stage.py ... --harness claude|agy` or `DEV_FORGE_WORKER_HARNESS`. If the harness cannot be detected, the plain `<role>` template (built from `--worker-cli`) is used. `--reviewer-model`/`--qa-model`/`--ponytail-model`/`--impl-model`/`--doc-model` apply to the `--worker-cli` harness; edit the `command:` line of a `<role>-<harness>.md` template to change the other.

> **First run in a new folder:** each CLI asks once whether you trust the workspace. Workers launched into an untrusted folder wait at that prompt (`hc` reports them as `blocked`). Open each CLI once in the repo (or its parent) and trust it, or keep worktrees under an already-trusted parent as the pipeline skill recommends.

### Antigravity tiers

The default **3-tier Gemini 4** setup balances reasoning depth, independent review diversity, and execution speed:

| Tier | Role | Default Model | Config Location |
| :--- | :--- | :--- | :--- |
| **Neon (Think & Lead)** | Coordinator / Architect | `gemini-4-neon-xhigh` | `~/.gemini/antigravity-cli/settings.json` (or `/model`) |
| **Carbon (Challenge & Verify)** | Architect Reviewer, Blind QA, Ponytail Reviewer | `gemini-4-carbon-high` | `~/.config/herdr-core/templates/{architect-reviewer,blind-qa,ponytail-reviewer}-agy.md` |
| **Hydrogen (Execute Fast)** | Implementor(s) | `gemini-4-hydrogen-high` | `~/.config/herdr-core/templates/implementor-agy.md` |
| **Hydrogen (Docs)** | Documenter | `gemini-4-hydrogen-medium` | `~/.config/herdr-core/templates/documenter-agy.md` |

### Changing Models Anytime
1. Check available model IDs on your account:
   ```bash
   agy models
   ```
2. **Option A (Re-run installer):**
   ```bash
   ./install.sh --non-interactive --reviewer-model gemini-4-argon-high --impl-model gemini-4-neon-high
   ```
3. **Option B (Edit directly):** Update the `command:` line in `~/.config/herdr-core/templates/<role>-<harness>.md` (for Herdr workers), or `model: pro|flash|inherit` in `~/.gemini/config/plugins/dev-forge/agents/<role>.md` (for GUI / `invoke_subagent` fallback).

---

## Herdr Visual Workflow & VS Code Link Routing

When running inside **Herdr** (`herdr-agent-tab --check` exits 0, which needs [herdr-auto-tabs](https://github.com/shubhmjain30/herdr-auto-tabs) installed):
- **One implementation:** `herdr-stage.py` is a thin CLI over herdr-auto-tabs' shared `herdr_tabs` library (`~/.local/share/herdr-auto-tabs/`, override with `HERDR_TABS_LIB`), so tab/split/focus behaviour is fixed in one place. It checks the library's `API_VERSION` and, if the library is missing or incompatible, exits with JSON `{"code": "missing_dependency" | "incompatible_dependency"}`. Without herdr-auto-tabs, `--check` fails and every skill takes the non-Herdr (`Agent` / `invoke_subagent`) path.
- **Lazy Stage Tabs (Zero Ghost Shells):** `plugin/dev-forge/scripts/herdr-stage.py` creates `1-plan`, `2-build`, `3-review-docs`, and `4-docs` only when each stage spawns its first worker—no empty placeholder `zsh` shells.
- **Dynamic Balanced Splits:**
  - `1 worker` -> `100%`
  - `2 workers` -> `50% | 50%`
  - `3 workers` -> `50% left | 25% top-right + 25% bottom-right`
  - `4 workers` -> Equal `2×2` grid (`25%` each)
  - `5+ workers` -> Balanced binary splits (each new worker halves one of the largest panes)
- **Focus & Auto-Cleanup:** Focus always stays on your coordinator tab, and completed stage tabs are automatically closed via `herdr-stage.py close-tab` once workers finish and their outputs are read.
- **Safe Worktree Cleanup:** After Stage 2, `worktree.py remove` deletes a worker's worktree only if every change in it is already in the feature branch checkout and no worker terminal is open there. Otherwise it removes nothing and lists what is missing. Git-ignored files are not protected (`worktree.py check` lists them).
- **Recovery & Resume:** `pipeline_state.md` records every worker, its worktree, and its status, so a stuck worker is relaunched once in the same worktree and an interrupted run continues from disk.
- **Cmd/Ctrl+Click -> VS Code (`herdr-mods/vscode-links/`):** Clicking any file path or `file:///` link in any Herdr pane detects its Git/worktree root (`git rev-parse --show-toplevel`) and runs `code <workspaceRoot> --goto <file>:<line>:<col>`—reusing the window if that workspace is open, or opening a **new VS Code window** automatically for isolated worktrees.

---

## Troubleshooting & Uninstall

- **Run the tests (contributors):** `python3 -m unittest discover tests`
- **Plugin not showing up:** Start a fresh `agy` or Antigravity App conversation (plugins load at session start).
- **Verify Herdr templates:** Run `hc templates` (should list all 5 roles, plus `<role>-claude` / `<role>-agy` variants for each installed harness). `agy agents` should list the `df-*` role agents.
- **Verify VS Code link mod:** Run `herdr-app check ~/.config/herdr-app/mods/vscode-links` and `herdr-app status` (confirm `"layout": "main-vscode"` and `"errors": []`).
- **Uninstall:** Run `./uninstall.sh` to cleanly remove `dev-forge`, its Herdr templates, and the `write-permission-gate` hook entry while leaving other plugins and hooks untouched.

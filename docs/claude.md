# Claude Code Integration Guide (`dev-forge`)

`dev-forge` runs natively on **Claude Code** (with or without Herdr) using the exact same 4-stage Elephant-Goldfish workflow as Antigravity.

## Quick Install

```bash
./install.sh --harness claude
# or install for both Antigravity and Claude Code:
./install.sh --harness both
```

By default, `--harness claude` configures:
- **Plugin:** `~/.claude/plugins/dev-forge/` (`.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, 6 agent adapters, 5 skills, Claude Code hooks)
- **Global Safety Hook (opt-in, `--install-safety-hook true`):** `~/.claude/hooks/claude-write-permission-gate.py` (safely merged into `~/.claude/settings.json`; applies to every Claude Code session)
- **Herdr `hc` Templates (when `--install-herdr true`):**
  - Architect Reviewer / Blind QA / Ponytail Reviewer -> `claude --model opus`
  - Implementor(s) -> `claude --model sonnet`
  - Documenter -> `claude --model haiku`

Outside Herdr, the `Agent` tool uses `model:` in `.claude-plugin/agents/<role>.md`: Implementor `sonnet`, Documenter `haiku`; the reviewers, Blind QA, and Tech Lead inherit your session's model.

The Herdr worker commands also pass `--allowedTools` rules that let workers read `~/.dev-forge/runs` and the plugin and skill folders (and let the Documenter write to `~/.dev-forge/runs`), so they can reach the spec, plan, diff, and rubrics without a permission prompt. Do not use `--add-dir` for this: interactive workers would stop at a trust prompt.

To pin exact Claude model versions, pass them at install time so a re-install keeps them (this also makes Claude Code the fallback worker CLI):
```bash
./install.sh --harness both --worker-cli claude --reviewer-model <id> --qa-model <id> --ponytail-model <id>
```

## Loading the Plugin in Claude Code

1. **Direct local plugin flag:**
   ```bash
   claude --plugin-dir ~/.claude/plugins/dev-forge
   ```
2. **Or via Claude Code Marketplace (persistent across sessions):**
   ```bash
   claude plugin marketplace add ~/.claude/plugins/dev-forge
   claude plugin install dev-forge@dev-forge
   claude plugin enable dev-forge@dev-forge
   ```

## Key Claude Code Behaviors

- **True Goldfish Isolation (`omitClaudeMd: true`):** Read-only reviewers (`df-architect-reviewer`, `df-ponytail-reviewer`), `df-blind-qa`, and `df-documenter` set `omitClaudeMd: true` in `.claude-plugin/agents/*.md` so they start with a genuinely clean context.
- **Physical Blind QA Isolation Without Herdr:** Stage 2 spawns `df-implementor` and `df-blind-qa` via Claude Code's `Agent` tool with `isolation: "worktree"`, giving Blind QA a pre-implementation Git worktree where Implementor code does not exist.
- **Clean Repo Artifacts:** Because Claude Code has no built-in artifact directory, `dev-forge` stores intermediate `spec.md`, `plan.md`, `code_review_report.md`, and `pipeline_state.md` under `~/.dev-forge/runs/<slug>/` (auto-allowed by `claude-write-permission-gate.py` when `ALLOW_ARTIFACT_WRITES = True`).
- **Stage Chaining:** Skills keep `disable-model-invocation: true`, so when chaining stages (`pipeline` -> `plan-loop` -> `build-loop` -> `review-loop` -> `document`), the coordinator reads each stage's `SKILL.md` directly and executes it in the main thread.
- **Companion Plugins:** With `--install-upstream-plugins true` (default), the installer clones `egm` and `ponytail` into `~/.claude/plugins/` and registers + enables them (`egm@egm`, `ponytail@ponytail`) when the `claude` CLI is on `PATH`. A plugin you already have (installed from any marketplace, a marketplace of the same name, or a standalone `~/.claude/skills/<name>`) is left exactly as is. To install them manually from GitHub instead:
  ```bash
  claude plugin marketplace add google/elephant-goldfish-model && claude plugin install egm@egm
  claude plugin marketplace add DietrichGebert/ponytail && claude plugin install ponytail@ponytail
  ```

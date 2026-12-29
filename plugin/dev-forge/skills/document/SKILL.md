---
name: document
disable-model-invocation: true
description: >-
  Stage 4 of dev-forge: Spawns a fresh-context Documenter subagent grounded in
  the final git diff, landed code, spec.md, and passing test results to produce
  detailed technical documentation, nitty-gritties, and Mermaid diagrams.
---

# Stage 4: Diff-Grounded Documentation & Diagrams

`<state_dir>` is defined in `pipeline/SKILL.md`: `<artifactDirectoryPath>` in Antigravity, `~/.dev-forge/runs/<slug>` in Claude Code.

## Execution
1. Update `<state_dir>/pipeline_state.md` to `Stage: 4_DOCUMENT`, `Status: IN_PROGRESS`.
2. Launch a fresh-context Documenter:
   - **Inside Herdr (`herdr-agent-tab --check` exits 0)**: *(Define `$DF_STAGE` in the same command first, using the resolver in `pipeline/SKILL.md` → Herdr Script Path.)* Open a clean `4-docs` tab via `TAB_DOCS=$(python3 "$DF_STAGE" open-tab --tab-name "4-docs" --pane-name "Documenter" --worker-name "documenter" --cwd "<repo_root>" --template documenter --task "<brief>" | python3 -c 'import json,sys; print(json.load(sys.stdin)["tab"])')`, immediately chain `hc wait documenter --timeout 300` + `hc read documenter --lines 500` in the same `run_command` (`NotificationTimeoutSeconds: 300`), (if the file was not written, follow **Worker Recovery** in `pipeline/SKILL.md`), and once `walkthrough_docs.md` is verified, close the tab via `python3 "$DF_STAGE" close-tab --tab "$TAB_DOCS"`.
   - **Outside Herdr (`herdr-agent-tab --check` fails or is not installed; Antigravity GUI / Claude Code fallback)**: Spawn `df-documenter` via `invoke_subagent` (Antigravity) or `Agent(subagent_type="df-documenter", ...)` (Claude Code).
   - Pass:
   - The absolute path of the final diff, saved to `<state_dir>/final.diff` with the commands in `review-loop/SKILL.md` Step 1 (the Claude Code documenter has no shell to run `git diff`), plus any untracked file paths
   - Paths to `<state_dir>/spec.md`, `<state_dir>/plan.md`, and `../../resources/doc-template.md`
   - Exact passing test commands & results from Stage 2/3
   - Output target: `<state_dir>/walkthrough_docs.md` (and only update repo READMEs/ADRs if explicitly requested and approved by the user).
3. Review the generated doc for:
   - Accurate diff-grounded facts (no stale brainstorming ideas)
   - Valid Mermaid syntax (supported diagram types, quoted labels with special chars)
   - Clickable `[relative/path:line](file:///abs/path#L...)` links
4. Update `pipeline_state.md` to `Stage: DONE`, `Status: CONVERGED`, and present a concise link to `<state_dir>/walkthrough_docs.md`.

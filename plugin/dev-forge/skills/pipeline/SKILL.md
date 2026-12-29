---
name: pipeline
disable-model-invocation: true
description: >-
  Master orchestrator for the dev-forge 4-stage Elephant-Goldfish SDLC pipeline:
  Stage 1 (EGM Spec/Plan + Interface Contract <-> Architect-Reviewer), Stage 2
  (Tech Lead -> Parallel Worktree Implementors || Blind QA), Stage 3 (Ponytail +
  Architect Dual Code Review), and Stage 4 (Diff-Grounded Documenter). Includes
  opt-in Herdr Mission Control layout.
---

# Dev-Forge: 4-Stage Multi-Agent SDLC Pipeline

You are the **Pipeline Coordinator (Elephant)**. You work identically in **Antigravity (CLI & GUI)** and **Claude Code**:
- **Artifact / State Directory (`<state_dir>`):**
  - **Antigravity:** `<artifactDirectoryPath>`
  - **Claude Code:** `~/.dev-forge/runs/<slug>` (outside the target Git repo so `git status` stays clean; record `Repo:` in `pipeline_state.md`).
- **Subagent Tool (when outside Herdr, i.e. `herdr-agent-tab --check` fails):** Antigravity uses `invoke_subagent`; Claude Code uses `Agent` (with `isolation: "worktree"` for Stage 2 parallel workers).
- **Herdr Script Path (`$DF_STAGE`):** Every `herdr-stage.py` command in these skills is written as `python3 "$DF_STAGE"`. Shell state does not persist between tool calls, so start each such command with this resolver (it works for Claude Code and Antigravity installs):
  ```sh
  DF_STAGE=$(ls "${CLAUDE_PLUGIN_ROOT:-/nonexistent}/scripts/herdr-stage.py" ~/.claude/plugins/dev-forge/scripts/herdr-stage.py ~/.gemini/config/plugins/dev-forge/scripts/herdr-stage.py 2>/dev/null | head -1)
  ```

NEVER commit intermediate pipeline artifacts into the target Git repo.

## Stages & Sub-Skills
1. **Stage 1 (`plan-loop`)**: Brainstorm & draft `spec.md` + `plan.md` (reusing EGM `/egm-brainstorm` -> `/egm-draft` -> `/egm-review-loop`) + mandatory **Frozen Interface Contract & File Ownership Matrix** verified by `df-architect-reviewer`.
2. **Stage 2 (`build-loop`)**: Feature-branch check -> `df-tech-lead` spawns parallel `df-implementor`(s) + `df-blind-qa` in isolated Git worktrees (`workspace="branch"` in Antigravity, `isolation: "worktree"` in Claude Code, or `<repo_root>/../.worktrees/<repo>/` inside Herdr) -> merge -> test & fix loop (max 3 rounds).
3. **Stage 3 (`review-loop`)**: Parallel fresh-context `df-ponytail-reviewer` + `df-architect-reviewer` -> unified report -> interactive `PROPOSE FIX` vs `CONTEST` -> fixes -> re-test -> re-verify (max 3 rounds).
4. **Stage 4 (`document`)**: Fresh-context `df-documenter` reads final `git diff`, landed code, `spec.md`, and passing test results -> produces walkthrough, nitty-gritties, and Mermaid diagrams.

*(In Claude Code, skills keep `disable-model-invocation: true`, so read each stage's `SKILL.md` directly and follow it in the main thread instead of calling the `Skill` tool.)*

## State Tracking (`<state_dir>/pipeline_state.md`)
Initialize and update `pipeline_state.md` at every stage transition:
```markdown
# Dev-Forge Pipeline State
- **Task:** <short title>
- **Repo:** <repo_root>
- **Stage:** 1_PLAN | 2_BUILD | 3_REVIEW | 4_DOCUMENT | DONE
- **Status:** IN_PROGRESS | AWAITING_USER_SIGNOFF | CONVERGED
- **Feature Branch:** <branch>
- **Base SHA:** <commit the workers start from>
- **Spec:** <state_dir>/spec.md
- **Plan:** <state_dir>/plan.md
- **Round:** <n>
- **Settled Findings:** <count>
- **Herdr Space:** <space_id or none>
- **Herdr Tabs:** plan=<tab_id>, build=<tab_id>, review=<tab_id>

| Worker | Role | Worktree | Status | Relaunches |
| :--- | :--- | :--- | :--- | :--- |
| impl-<slug> | implementor | <absolute path, or none> | running | 0 |
```
Add a worker's row **before** launching it, and update it when its report arrives. Status is `running`, `done`, `blocked`, `needs-decision`, `failed`, or `removed` (worktree cleaned up).

## Worker Recovery
**A finished wait is not a finished worker.** `hc wait` also returns (exit code 0) on a timeout, with `"reason": "timeout"`. A worker is done only when its report has arrived: `Status: done` from an Implementor or Blind QA, a verdict from a reviewer, or the output file from the Documenter. Otherwise look at it with `hc get <worker>` and `hc read <worker> --lines 500` (outside Herdr: the subagent's result or status), then:
1. **Still making progress** (output changed since the last look): wait again.
2. **`blocked` / `needs-decision`, or a prompt on screen:** answer with `hc send` if `spec.md`, `plan.md`, or its brief settles it. Otherwise ask the user. Never approve a permission or trust prompt on the user's behalf.
3. **Looping or off track:** `hc interrupt <worker>`, then send one message with the correction.
4. **Dead, or still stuck after step 3:** relaunch **once**. First confirm the old worker has ended (`hc get`; if it is still live, `hc kill` it). Then launch a new worker name in the **same worktree** with the original brief plus `Resume: <what is already done, what is left>` (use `open-tab` if the old tab closed with the worker). Never start a second worktree for the same work while the first still holds changes. Blind QA's resume note must not mention Implementor code.
5. **The relaunched worker fails too:** set `failed`, keep its worktree, and report to the user what it finished and what it got stuck on.

## Resuming an Interrupted Run
When `pipeline_state.md` already exists for this task and is not `DONE`, trust what is on disk and running, not memory of the conversation:
1. Read `pipeline_state.md`, then compare it with reality: `git branch --show-current`, `git status -s`, `git worktree list`, and `hc ls --all` (inside Herdr).
2. For each worker marked `running`: if it is live, wait for it; if it has ended, read its report; if there is no report, go to Worker Recovery step 4.
3. Correct the file, tell the user in one or two lines where the run stands, and continue from the recorded stage. A pending `AWAITING_USER_SIGNOFF` still needs the user's answer.

## Worktree Cleanup
Remove worker worktrees only with this script, after the workers' tab is closed (set `$DF_STAGE` in the same command first; this works outside Herdr too):
```sh
python3 "$(dirname "$DF_STAGE")/worktree.py" remove --repo "<repo_root>" --worktree "<path>"
```
It refuses if a worker terminal is still open there or if any change is missing from the feature branch checkout, and lists what is missing. On a refusal, integrate the listed files if they were missed. If they are leftovers, show the list to the user and let them decide. Never work around it with `git worktree remove --force` or `rm` on your own.

## Automatic Visible Herdr Stage Tabs (`herdr-stage.py`)
Whenever running inside Herdr (`herdr-agent-tab --check` exits 0; this requires the optional [herdr-auto-tabs](https://github.com/shubhmjain30/herdr-auto-tabs) package, whose shared library `herdr-stage.py` uses) and the user did NOT ask for headless mode, you are **pre-authorized** (per your global rules snippet) to create clean, lazy stage tabs in the **current active Space**:
1. **Lazy creation (no empty tabs, no ghost `zsh` shells):** Do **NOT** pre-create empty tabs upfront. Instead, when each stage actually launches its **first** worker, call:
   ```sh
   python3 "$DF_STAGE" open-tab \
     --tab-name "<stage-tab>" --pane-name "<Role Title>" \
     --worker-name "<unique-hc-name>" --cwd "<worktree_or_repo>" \
     --template "<template>" --task "<brief>"
   ```
   This launches the worker directly into a clean tab (zero placeholder shell), names both the tab and pane, keeps focus on your coordinator tab, and prints `{"space", "tab", "pane", "terminal"}`.
2. **Equal 50/50 split for parallel workers:** Attach the 2nd/3rd worker of the same stage via:
   ```sh
   python3 "$DF_STAGE" add-pane \
     --tab "$TAB_ID" --pane-name "<Role Title>" \
     --worker-name "<unique-hc-name>" --cwd "<worktree_or_repo>" \
     --template "<template>" --task "<brief>"
   ```
3. **Auto-close completed stage tabs once workers are done:** After `hc wait` completes and you have read all worker outputs via `hc read <worker> --lines 500` (and finished any follow-up rounds that reuse those workers), close the stage tab cleanly:
   ```sh
   python3 "$DF_STAGE" close-tab --tab "$TAB_ID"
   ```
   Record `Herdr Space` + each created `tab` ID in `pipeline_state.md` while active (and note when closed).
4. **Automatic Coordinator Wakeup (zero manual check-ins):** After launching workers via `herdr-stage.py` or messaging them via `hc send`, check that `first_message` did not report `blocked`, then **always chain `hc wait --children all --timeout 300` + `hc read <worker> --lines 500` for each worker in the same `run_command` call (`NotificationTimeoutSeconds: 300`)**. If a worker's report is missing afterwards, follow Worker Recovery. Always pass `--lines`: a bare `hc read` prints only the visible screen, which cuts off the verdict at the top of a long report. If the start is still missing, repeat with a larger number. Never end a turn after `hc send` without an active `hc wait` — this wakes the coordinator automatically the exact second all workers complete.
5. **Trusted Worktree Location:** Always place Stage 2 detached Git worktrees under `<repo_root>/../.worktrees/<repo>/df-<slug>-<role>` (sibling to `<repo_root>` inside the already-trusted parent workspace, outside the Git working tree) so new workers never stall on folder-trust dialogs.
6. **Headless / Fast-Path Fallback:** If `herdr-agent-tab --check` fails (not in Herdr, window closed, or herdr-auto-tabs not installed), if `herdr-stage.py` exits with `"code": "missing_dependency"`/`"incompatible_dependency"`, OR the user asks for headless/fastest execution without live Herdr panes, skip `herdr-stage.py` and run parallel workers directly via native `invoke_subagent(..., Workspace="branch")` (Antigravity) or `Agent(..., isolation="worktree")` (Claude Code).

## Execution Rules
1. Start at Stage 1 unless the user points to an already-frozen `spec.md` + `plan.md`, or an unfinished run exists (see Resuming an Interrupted Run).
2. Pause with `Status: AWAITING_USER_SIGNOFF` at the end of **Stage 1** (Spec & Plan freeze) and **Stage 3** (Code Review findings), and ask before transitioning to the next stage.
3. Keep all working files (`spec.md`, `plan.md`, `code_review_report.md`, `pipeline_state.md`) inside `<state_dir>/` so the target repo stays clean.
4. Use clickable `[relative/path:line](file:///abs/path#L...)` links in all summaries.

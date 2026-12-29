---
name: build-loop
disable-model-invocation: true
description: >-
  Stage 2 of dev-forge: Hands frozen spec.md + plan.md to Tech Lead, runs
  parallel Implementor(s) and Blind QA in isolated Git worktrees, integrates
  branches, and runs a bounded QA <-> Implementor fix loop until tests pass.
---

# Stage 2: Distributed Build & Parallel Worktree Blind QA Loop

`<state_dir>` is defined in `pipeline/SKILL.md`: `<artifactDirectoryPath>` in Antigravity, `~/.dev-forge/runs/<slug>` in Claude Code.

## Pre-Flight Checks (Mandatory)
1. Confirm frozen `spec.md` and `plan.md` exist in `<state_dir>/` and contain a **Frozen Interface Contract** and **Disjoint File Ownership Matrix**.
2. Run `git branch --show-current`. If on `main` or `master`, STOP and ask the user to create/checkout the feature branch from `plan.md` first (NEVER commit to `main`/`master`).
3. Record `BASE_SHA=$(git rev-parse HEAD)` as `Base SHA` in `pipeline_state.md`.
4. Update `pipeline_state.md` to `Stage: 2_BUILD`, `Status: IN_PROGRESS`, `Round: 1`, and add one row per worker to its worker table.
5. Put these lines in **every** worker brief, so a worker can tell it is in its own worktree:
   ```
   Primary checkout: <output of git rev-parse --show-toplevel in repo_root>
   Base commit: <BASE_SHA>
   ```

## Step 1: Parallel Worktree Dispatch (True Blind QA)
- **Inside Herdr (`herdr-agent-tab --check` exits 0)**: *(Define `$DF_STAGE` in the same command first, using the resolver in `pipeline/SKILL.md` → Herdr Script Path.)*
  Create isolated detached Git worktrees with `git worktree add --detach <repo_root>/../.worktrees/<repo>/df-<slug>-<role> <BASE_SHA>` (sibling to `<repo_root>` inside the already-trusted parent workspace so `agy` never pauses on a folder-trust prompt, while keeping `<repo_root>` clean), then launch workers into a clean `2-build` tab (zero placeholder shell, equal 50/50 split, focus stays on coordinator):
  - **Implementor 1 (creates the `2-build` tab):**
    ```sh
    TAB_BUILD=$(python3 "$DF_STAGE" open-tab \
      --tab-name "2-build" --pane-name "Implementor" --worker-name "impl-<slug>" \
      --cwd "<impl_worktree>" --template implementor --task "<brief>" | python3 -c 'import json,sys; print(json.load(sys.stdin)["tab"])')
    ```
  - **Additional Implementors (if any) & Blind QA (splits `2-build` equally):**
    ```sh
    python3 "$DF_STAGE" add-pane \
      --tab "$TAB_BUILD" --pane-name "Blind QA" --worker-name "blind-qa-<slug>" \
      --cwd "<qa_worktree>" --template blind-qa --task "<brief with spec.md + Frozen Interface Contract ONLY>"
    ```
  - Record `TAB_BUILD` in `pipeline_state.md`. In the **same** `run_command` (or immediately after `hc send` on fix rounds), chain `hc wait --children all --timeout 300` + `hc read <worker> --lines 500` for each worker (with `NotificationTimeoutSeconds: 300`) so the coordinator wakes up automatically the instant all workers finish. If a report is missing after the wait, follow **Worker Recovery** in `pipeline/SKILL.md`. Keep `$TAB_BUILD` open while fix rounds (Step 3) may still need the workers, then close it in Step 4 once all tests pass.
- **Outside Herdr (`herdr-agent-tab --check` fails or is not installed; Antigravity GUI / Claude Code fallback)**:
  Delegate to `df-tech-lead` (or coordinate directly) to spawn `df-implementor` and `df-blind-qa` in parallel in isolated Git worktrees:
  - **Antigravity:** `invoke_subagent(..., Workspace="branch")`
  - **Claude Code:** `Agent(subagent_type="df-implementor", isolation="worktree", ...)` and `Agent(subagent_type="df-blind-qa", isolation="worktree", ...)`
  **NEVER** share Implementor code or notes with Blind QA.

## Step 2: Integrate & Verify
1. Once every Implementor and Blind QA has reported `Status: done` (a wait that merely ended does not count), integrate Implementor changes and Blind QA tests onto the feature branch (asking user approval for git merge/commit commands as required by global hooks).
2. Run the **full** project test suite (including optional, slow, or non-default suites), linter, formatter check, and dependency/lockfile check (if dependencies changed), using the commands in `plan.md`, via `hc run --bg --name lead-verify <verify_cmd>` -> `hc wait lead-verify` -> `hc read lead-verify --lines 120` -> `hc rm lead-verify` (inside Herdr; otherwise run it directly in the shell).
3. Inspect `git status -s` and `git diff <base>...HEAD --stat` to confirm zero stray generated artifacts (e.g., reports/JUnit XML), zero unrelated import/format churn, and PR diff size within repo limits.

## Step 3: Bounded Fix Loop (Max 3 Rounds)
If any tests fail:
1. Triage each failure against `spec.md`:
   - **Code bug** -> route traceback + failing test name to the owning `df-implementor`.
   - **Test violates `spec.md`** -> route spec citation + traceback to `df-blind-qa`.
   - **Spec ambiguity** -> STOP and ask the user to clarify `spec.md`.
2. Re-run the full suite via `hc run --bg` (inside Herdr; otherwise run it directly in the shell).
3. Stop when all tests pass (`PASS` with real command output) OR after **Round 3** (escalate remaining failures to the user).

## Step 4: Handoff to Stage 3
If running inside Herdr and `$TAB_BUILD` is open, close it cleanly now that all workers are done and changes are verified:
```sh
python3 "$DF_STAGE" close-tab --tab "$TAB_BUILD"
```
Then remove each worker's worktree as described in **Worktree Cleanup** in `pipeline/SKILL.md`, and mark its row `removed`. If the script refuses, keep that worktree and resolve it before moving on.
Update `pipeline_state.md` with exact passing test command & counts, set `Stage: 3_REVIEW`, and proceed to `review-loop` (or pause if the user asked for a checkpoint after Stage 2).

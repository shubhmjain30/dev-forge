---
name: review-loop
disable-model-invocation: true
description: >-
  Stage 3 of dev-forge: Runs parallel fresh-context Ponytail Reviewer (bugs,
  security, load, code bloat/YAGNI) and Architect Reviewer (spec drift,
  boundaries, security) on the final diff, synthesizes findings for user
  approval/contesting, applies fixes, re-tests, and re-verifies.
---

# Stage 3: Dual Code Review Loop (Ponytail + Architect Reviewer)

`<state_dir>` is defined in `pipeline/SKILL.md`: `<artifactDirectoryPath>` in Antigravity, `~/.dev-forge/runs/<slug>` in Claude Code.

## Step 1: Parallel Goldfish Audit
Update `pipeline_state.md` to `Stage: 3_REVIEW`, `Status: IN_PROGRESS`.
Save the feature diff against the base branch (committed + uncommitted changes) to a file, because the Claude Code reviewers have no shell to run `git diff` themselves:
```sh
mkdir -p "<state_dir>"
git -C "<repo_root>" diff "$(git -C "<repo_root>" merge-base <base> HEAD)" > "<state_dir>/review-r<N>.diff"
git -C "<repo_root>" ls-files --others --exclude-standard   # untracked files are not in the diff
```
Keep the diff scoped to **one PR / bounded diff per pass** (do not bundle multiple stacked PRs or 100+ files into one reviewer session where context compaction hides line-level bugs). Pass its absolute path and any untracked file paths in both briefs, and launch **two fresh-context Goldfish reviewers in parallel**:
- **Inside Herdr (`herdr-agent-tab --check` exits 0)**: *(Define `$DF_STAGE` in the same command first, using the resolver in `pipeline/SKILL.md` → Herdr Script Path.)* Launch both into a clean `3-review-docs` tab (zero placeholder shell, equal 50/50 split, focus stays on coordinator):
  ```sh
  TAB_REVIEW=$(python3 "$DF_STAGE" open-tab \
    --tab-name "3-review-docs" --pane-name "Ponytail R<N>" --worker-name "ponytail-r<N>" \
    --cwd "<repo_root>" --template ponytail-reviewer --task "<diff file path + untracked file paths + original user/ticket ask + Settled Findings Ledger (NO spec.md/plan.md)>" | python3 -c 'import json,sys; print(json.load(sys.stdin)["tab"])')
  python3 "$DF_STAGE" add-pane \
    --tab "$TAB_REVIEW" --pane-name "Architect R<N>" --worker-name "arch-code-r<N>" \
    --cwd "<repo_root>" --template architect-reviewer --task "Mode: CODE_REVIEW. <diff file path + untracked file paths + spec.md + plan.md + Settled Findings Ledger>"
  ```
  Record `TAB_REVIEW` in `pipeline_state.md`. Immediately chain `hc wait --children all --timeout 300` + `hc read <worker> --lines 500` for each reviewer in the same `run_command` (`NotificationTimeoutSeconds: 300`) so the coordinator wakes up automatically when both reviewers finish. A reviewer without a verdict is not finished: follow **Worker Recovery** in `pipeline/SKILL.md`, and never treat a missing report as a pass. Once both reports have been read, close the tab via `python3 "$DF_STAGE" close-tab --tab "$TAB_REVIEW"`.
- **Outside Herdr (`herdr-agent-tab --check` fails or is not installed; Antigravity GUI / Claude Code fallback)**: Spawn `df-ponytail-reviewer` and `df-architect-reviewer` (`Mode: CODE_REVIEW`) in parallel via `invoke_subagent` (Antigravity) or `Agent` (Claude Code).

1. **Ponytail Reviewer (Spec-Blind)**: Receives ONLY the diff, connected codebase, original user/ticket ask, and explicit user-decided trade-offs in the Settled Findings Ledger (**do NOT pass self-authored `spec.md` or `plan.md`**, so Ponytail audits like a fresh human reviewer without inheriting Stage 1 blind spots). The ledger lives in `plan.md`: paste only its entries into the brief. Audits bugs, valid-value-in-unsupported-scope traps, null/merge/decode traps, silent drops, vacuous zero-iteration test loops, last-caller orphaned features, substring/regex filters that false-fail benign outputs, missing branches in rule/conditional refactors, dead SQL/filter predicates, missing tests, speed, diff noise, and **code bloat / YAGNI** (`Lean: -N lines possible`).
2. **Architect Reviewer**: Reviews diff against frozen `spec.md` + `plan.md` + PR/ticket claims for **spec/claim drift**, **2x2 scope-matrix & branch-by-branch refactor parity**, **single source of truth & end-to-end wiring** (including across open stacked PRs and last-caller orphan checks), shared-utility blast radius, schema/dependency rollout safety, concurrency/resource leaks, and security/PII.

Keep the **Settled Findings Ledger** strictly limited to explicit user-approved trade-offs (never unchecked spec details). Pass any **draft PR claims / ticket AC** and **related open stacked PR context** (so reviewers catch claim-vs-code contradictions and divergent parallel paths without re-opening settled trade-offs). Note that Stage 2 already verified lint/tests so read-only reviewers do not kick off slow or networked test suites.

## Step 2: Synthesize & Human Decision Gate
1. Deduplicate findings across both reviewers into `<state_dir>/code_review_report.md` grouped by:
   - **Blocker / Must fix**
   - **Major / Should fix**
   - **Lean / Code Bloat Deletions** (with total `-N lines` estimate)
   - **Nit / Nice to have**
2. For each finding, include clickable `[relative/path:line](file:///abs/path#L...)` links and tag `PROPOSE FIX` vs. `CONTEST` (with technical rationale).
3. Set `pipeline_state.md` `Status: AWAITING_USER_SIGNOFF` and ask the user which findings to fix vs. contest/accept.

## Step 3: Fix, Re-Test & Re-Verify (Max 3 Rounds)
1. Route approved fixes to `df-implementor` (respecting file ownership). To fix directly in `<repo_root>`, run one Implementor at a time and leave the `Primary checkout:` line out of its brief. In a separate worktree, use the Stage 2 brief lines and cleanup.
2. Record contested/accepted items in the Settled Findings Ledger.
3. Re-run the full Blind QA test suite via `hc run --bg --name review-retest <test_cmd>` -> `hc wait` -> `hc read review-retest --lines 200` -> `hc rm` (inside Herdr; otherwise run it directly in the shell) to guarantee zero regressions.
4. Spawn **fresh** `df-ponytail-reviewer` + `df-architect-reviewer` to confirm fixes until both return `Ship.` / `PASS` with zero unsettled Blockers/Majors (hard cap: **3 rounds**).

## Step 4: Handoff to Stage 4
Update `pipeline_state.md` to `Stage: 4_DOCUMENT`, `Status: AWAITING_USER_SIGNOFF`, and ask the user to proceed to `document`.

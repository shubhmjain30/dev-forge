---
name: plan-loop
disable-model-invocation: true
description: >-
  Stage 1 of dev-forge: Brainstorm and draft spec.md + plan.md (reusing EGM
  skills) with a mandatory Frozen Interface Contract and File Ownership Matrix,
  iteratively stress-tested by a fresh-context Architect-Reviewer until user,
  Architect, and Reviewer converge.
---

# Stage 1: Architect Spec & Plan Loop (EGM + Interface Contract Gate)

You are the **Architect (Elephant)** working directly with the user.

`<state_dir>` is defined in `pipeline/SKILL.md`: `<artifactDirectoryPath>` in Antigravity, `~/.dev-forge/runs/<slug>` in Claude Code.

## Step 1: Brainstorm & Draft (Reuse EGM)
1. Clarify requirements, constraints, failure modes, existing repo/library capabilities, and design patterns with the user in plain English (following your installed `egm-brainstorm` rigor: challenge weak assumptions, reject reinvented wheels or parallel sources of truth, present simpler alternatives, no sycophancy).
2. Draft two artifacts in `<state_dir>/`:
   - `spec.md` — Goals, Non-Goals, Reuse/Single-Source-of-Truth Verification (existing helpers & installed deps checked), Design Patterns & Rationale, Security/Failure/Null Semantics, Rollout & Design-Doc/ADR Deltas (schema migrations, env vars, pinned deps, intentional divergences), **Frozen Interface Contracts** (verified against `../../resources/interface-contract-checklist.md`), and Acceptance Criteria.
   - `plan.md` — Using `../../resources/plan-ownership-template.md`, define the target feature branch, Shared-Helper Blast Radius & PR-Size Split Check (flag any cross-cutting utility edits for a separate PR), **Disjoint File Ownership Matrix** (1 track per parallel Implementor + separate `blind-qa` test path), exact full-suite/lint/format/lockfile commands, and Settled Findings Ledger.

## Step 2: Adversarial Architect-Reviewer Loop (Goldfish)
1. Launch a **fresh-context** Architect-Reviewer:
   - **Inside Herdr (`herdr-agent-tab --check` exits 0)**: *(Define `$DF_STAGE` in the same command first, using the resolver in `pipeline/SKILL.md` → Herdr Script Path.)* Launch via `TAB_PLAN=$(python3 "$DF_STAGE" open-tab --tab-name "1-plan" --pane-name "Architect Reviewer R<N>" --worker-name "arch-review-r<N>" --cwd "<repo_root>" --template architect-reviewer --task "<brief>" | python3 -c 'import json,sys; print(json.load(sys.stdin)["tab"])')`, chain `hc wait arch-review-r<N> --timeout 300` + `hc read arch-review-r<N> --lines 500` (`NotificationTimeoutSeconds: 300`; if no verdict has arrived, follow **Worker Recovery** in `pipeline/SKILL.md` and never treat a missing report as a pass), and once you have read the findings, close the tab via `python3 "$DF_STAGE" close-tab --tab "$TAB_PLAN"`.
   - **Outside Herdr (`herdr-agent-tab --check` fails or is not installed; Antigravity GUI / Claude Code fallback)**: Spawn `df-architect-reviewer` via `invoke_subagent` (Antigravity) or `Agent` tool with `subagent_type: "df-architect-reviewer"` (Claude Code).
   - Pass:
     - `Mode: SPEC_REVIEW`
     - Paths to `spec.md`, `plan.md`, `../../resources/interface-contract-checklist.md`, and relevant existing repo files.
     - The current Settled Findings Ledger (so settled trade-offs are not re-opened).
     - *(Optional: if the user asks for full EGM multi-lens review, also invoke `egm-synthesizer` with `egm-design`, `egm-implementation-readiness`, and `egm-zoom-out`.)*
2. Present findings to the user grouped by severity (`Blocker` / `Major` / `Nit`), proposing for each finding either `PROPOSE FIX` or `CONTEST` (with rationale).
3. Wait for the user's decision:
   - Apply approved fixes to `spec.md` / `plan.md`.
   - Record contested or accepted-risk items in the Settled Findings Ledger.
4. Repeat Step 2 with a **fresh** `df-architect-reviewer` until **zero unsettled Blockers or Majors** remain (hard cap: **5 rounds**; escalate to user on cap or churn).

## Step 3: Stage 1 Freeze Gate
Update `<state_dir>/pipeline_state.md` to `Stage: 1_PLAN`, `Status: AWAITING_USER_SIGNOFF`, link `spec.md` and `plan.md`, and ask the user to confirm handoff to **Stage 2 (`build-loop`)**.

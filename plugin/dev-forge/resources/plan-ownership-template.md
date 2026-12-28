# Implementation Plan & File Ownership Template

## 1. Branch & Base Commit
- **Target Feature Branch:** `feat/<slug>` (NEVER `main` or `master`)
- **Base Commit SHA:** `<git rev-parse HEAD>`

## 2. File Ownership Matrix (Disjoint — No Overlapping Edits)
| Track / Worker | Worktree Branch | Owned Files (Exclusive Write) | Read-Only Dependencies |
| :--- | :--- | :--- | :--- |
| `impl-<area-1>` | `df/<slug>/impl-<area-1>` | `path/to/module_a.<ext>` | `spec.md`, existing interfaces |
| `impl-<area-2>` | `df/<slug>/impl-<area-2>` | `path/to/module_b.<ext>` | `spec.md`, existing interfaces |
| `blind-qa` | `df/<slug>/qa` | `<test path for slug>` | `spec.md` + Frozen Interface Contract ONLY (NO impl code) |

## 3. Blast Radius, Rollout & Design-Doc Deltas
- **Shared Utilities Touched & Existing Callers:** `<none, or file:symbol -> list of callers / separate PR>`
- **Schema / Infra / Dependency Rollout:** `<DB migrations, env vars, lockfile/pinned deps, or None>`
- **Intentional Design-Doc / ADR / Ticket Deltas:** `<None, or concrete divergence + rationale>`

## 4. Task DAG & Verification Commands
- **Unit / Black-Box Test Command (full suite, incl. optional/slow/non-default suites):** `<command>`
- **Lint / Format / Lockfile Command:** `<command>`
- **Merge Order:** Merge `impl-*` tracks -> merge `blind-qa` tests -> run full suite.

## 5. Settled Findings Ledger
| Finding ID | Stage | Resolution (`CONTESTED` / `ACCEPTED_RISK`) | Rationale |
| :--- | :--- | :--- | :--- |

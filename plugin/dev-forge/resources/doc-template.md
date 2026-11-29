# Implementation Walkthrough & Technical Documentation Template

## 1. Overview & Motivation
- What was built/changed and why (grounded in final `git diff`, not stale drafts).

## 2. Architecture & Component Diagram
- Mermaid `flowchart TD` / `flowchart LR` showing modules, boundaries, and external dependencies.

## 3. Core Execution Flow
- Mermaid `sequenceDiagram` or `stateDiagram-v2` covering the happy path and key failure/retry paths.

## 4. Nitty-Gritties, Invariants & Edge Cases
- Public interfaces & schemas (with clickable `[relative/path:line](file:///abs/path#L...)` links).
- Concurrency, timeouts, resource cleanup, and error handling guarantees.
- Known limitations, trade-offs, and settled risks from review.

## 5. Configuration & Operations
- New flags, env vars, config keys, or migration notes.

## 6. Verification Summary
- Exact test/lint commands executed and observed pass counts.

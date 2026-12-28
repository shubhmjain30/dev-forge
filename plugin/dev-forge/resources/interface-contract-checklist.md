# Frozen Interface Contract Checklist (Stage 1 Exit Gate)

Before Stage 1 (`plan-loop`) can hand off to Stage 2 (`build-loop`), `spec.md` and `plan.md` MUST satisfy every item below so Implementors avoid rework and Blind QA can write black-box tests without seeing Implementor code:

1. **Exact Module & File Paths**: Every new or modified file path is explicitly named relative to repo root.
2. **Reuse-First & Single Source of Truth**: Explicitly verify no existing repo helper, installed library, or framework feature (e.g., test runner, validation, config, or ORM/SDK engines) already solves this. No duplicate enums, parallel resolvers/loaders that can disagree, or public APIs with zero non-test callers.
3. **Public Symbols & Signatures**: Every exported function, class, method, CLI flag, or HTTP endpoint has exact names, parameter names/types (prefer general input types, such as any sequence, over rigid concrete ones), defaults, and return types.
4. **Data Schemas, Strictness & Invariants**:
   - Input/output models with required vs. optional fields, cross-field invariants, and boundary values (empty, zero, null/explicit `null`, max).
   - Strict request validation (reject unknown fields) vs. permissive external response parsing (ignore unknown fields).
   - Serialize -> deserialize round-trips for populated and default/null instances; raw-input explicit-`null` rules stay in parsers/linters.
   - Composite-key format, including which side cannot contain the delimiter.
   - **Branch-by-branch parity** whenever an existing regex, filter, or multi-branch conditional is replaced.
5. **Error, Null & Boundary Semantics**: Exact domain exception types, HTTP status codes, or error payloads for every invalid input, timeout, decode error, or dependency failure. Never return zero on error or missing data (use null or an error), never silently fall back on missing explicit paths/configs or typo'd identifiers (warn or fail loudly), define insufficient-data behavior where applicable, and never mask flaky checks with "retry until pass" loops.
6. **Security & Resource Bounds**: Auth/authz checks, path containment, injection risks relevant to the stack (SQL, command, XSS, query, template, or prompt), PII/secret redaction in string representations and logs, timeouts, safe retry policies (never retry non-idempotent writes, or gateway timeouts such as `504` while slow work is still running), concurrency/locking rules, and teardown guarantees.
7. **Blast Radius, Rollout & Design-Doc Delta**:
   - **Callers**: List every existing caller of any modified shared utility (split cross-cutting shared changes into a separate PR to stay within repo PR size limits).
   - **ID continuity**: Trace aggregators, telemetry/analytics queries, baselines, and dashboards for any renamed or composite ID.
   - **2x2 scope**: For any new shared-schema field, specify behavior for valid AND invalid values across every unsupported sibling mode/type/endpoint and pre-merge/override wrapper (errors when callers gate only on errors).
   - **Last-caller cleanup**: When removing the final production/data caller of a feature or flag, plan its deletion or record a tracked follow-up.
   - **Rollout**: Document DB/infra migration order, required env vars, dependency/lockfile impact, and any intentional divergence from design docs / ADRs / ticket AC.
8. **Testable Acceptance Criteria**: Concrete input -> expected output/behavior assertions mapped to requirements (no vague "works fast" or "handles errors cleanly"), including where applicable:
   - Failure paths, empty/all-skipped inputs, insufficient data, and non-default wire parameters.
   - Valid values in unsupported sibling branches.
   - Benign outputs that echo input terms, for substring/regex/filter rules.
   - Mixed default+override workloads with failures.
   - Non-vacuous fixture loops (assert fixtures are non-empty).
9. **Test, Lint & Lockfile Commands**: Exact command(s) to run the full relevant test suite (including optional, slow, or non-default suites), linter, formatter check, and dependency/lockfile verification, using the repo's own tools (e.g., `pytest`, `vitest`, `go test ./...`, `gradle test`).

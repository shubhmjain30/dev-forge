# Frozen Interface Contract Checklist (Stage 1 Exit Gate)

Before Stage 1 (`plan-loop`) can hand off to Stage 2 (`build-loop`), `spec.md` and `plan.md` MUST satisfy every item below so Blind QA can write black-box tests without seeing Implementor code:

1. **Exact Module & File Paths**: Every new or modified file path is explicitly named relative to repo root.
2. **Public Symbols & Signatures**: Every exported function, class, method, CLI flag, or HTTP endpoint has exact names, parameter names/types, defaults, and return types.
3. **Data Schemas & Invariants**: Input/output models (Pydantic/dataclasses/JSON/DTOs), required vs. optional fields, validation rules, and boundary values (empty, zero, max, null).
4. **Error & Failure Contracts**: Exact exception types, HTTP status codes, or error payloads for every invalid input, timeout, or dependency failure.
5. **Security & Resource Bounds**: Auth/authz checks, input sanitization, timeouts, concurrency/locking rules, and teardown/cleanup guarantees.
6. **Testable Acceptance Criteria**: Concrete input -> expected output/behavior assertions mapped to requirements (no vague "works fast" or "handles errors cleanly").
7. **Test Command & Environment**: Exact command(s) to run unit/integration tests and linters (e.g., `pytest -q`, `./gradlew test`, `ruff check .`).

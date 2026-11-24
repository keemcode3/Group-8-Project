# RetroBites API integration

Read `docs/integration/README.md` and the relevant operations in
`contracts/openapi.json` before changing frontend/backend communication.
Use the repository skill at `.agents/skills/retrobites-api-integration/SKILL.md`.

## Scope and ownership

- Integration owns API contracts, compatibility checks, adapters for approved
  functionality, integration tests, and evidence-backed reports.
- Frontend owns UI, layout, design, and interactions. Backend owns pricing,
  validation, checkout, payments, and order processing. Database owns schemas,
  migrations, persistence, and relationships. Report dependencies to these owners;
  do not implement their work without authorization.
- Preserve existing instructions, work, business rules, and technology choices.
  The initial repository is empty: no framework or live API is established.

## Contract discipline

- `contracts/openapi.json` is the communication source of truth. Operation metadata
  records proposed/partial/implemented status and frontend/backend/database
  dependencies. Proposed routes are design proposals, never live API claims.
- Diagnose against the contract first; use the smallest authorized fix. Never
  silently rewrite a contract to match incompatible code. Record breaking changes
  in `docs/integration/BREAKING_CHANGES.md`; affected developers must approve them
  in PR review before merge. CI intentionally flags conservative signature changes.
- Add source bindings to `contracts/integration-map.json` as real code arrives.
  Review dynamic routes, methods, payloads, authorization, ownership checks, CORS,
  configuration, imports, errors, and dependencies manually. Heuristic scanning is
  not proof of compatibility. Never mark skipped/unverified checks as passed.
- Money is integer minor units with currency; client totals are not authoritative.
  Never send raw card data through these contracts. Backend developers own payment
  verification, idempotency, pricing and status-transition implementation.

## Verification and reports

- Run `python -m unittest discover -s tests/integration_agent -v` and
  `python tools/integration/check.py`. With tooling dependencies installed, run
  `python -m openapi_spec_validator contracts/openapi.json`.
- On every integration analysis, generate a report using the checker; add human
  findings when needed. Include analyzed files, reviewed endpoints, working/missing
  integrations, violations, proposed fixes, implemented changes, passed/failed
  tests, unverified behavior, owner dependencies, and remaining issues. Classify
  findings Critical/High/Medium/Low and state which layer owns the root cause.
- Fixtures and mock-server checks validate the integration toolkit, not production
  business logic or end-to-end ordering. Use synthetic data and mocked payments.
  Do not invoke live payment endpoints or use customer data in tests.

## GitHub operation

- Automated review has read-only repository permissions, no application secrets,
  no write credentials, and no `pull_request_target` execution of PR code.
- Do not auto-merge, force-push, overwrite work, or modify protected branches.
- Optional repairs require explicit approval of concrete changes, a new feature
  branch, relevant tests, and a PR. Do not run privileged repair automation from
  untrusted PR artifacts. The repair procedure is documented, not enabled in CI.

# Neon menu integration evidence

## Phase 1 manual verification confirmed by user — 2026-12-03

The user completed live verification outside Codex and confirmed Neon connectivity
through Psycopg, live database records from GET /api/menu, and the individual
availability endpoint. The user also confirmed the previously reported 42 backend
tests, 26 integration tests, and OpenAPI validation passed. These are user-reported
results; Codex did not independently rerun live verification or receive raw output.
This supersedes the earlier missing-environment blocker for Phase 1 functionality.
DATABASE_URL remains unavailable to Codex; future live verification is manual.
The historical attempts below are retained as evidence of their original context.

## Phase 1 retry — 2026-12-03

The resumed Codex command process still has neither a nonempty DATABASE_URL nor
RETROBITES_DATABASE_URL. Only presence was checked; no connection value was
printed or stored. Launching from the VS Code terminal has not made the variable
available to this command process. The cause of that inheritance gap is unverified.

The explicitly enabled live suite (`RETROBITES_LIVE_MENU_TEST=1`, unittest discovery
in tests/postgresql) ran one test and failed during create_menu_app configuration
with the missing-variable ValueError, before any connection attempt. Neon
connectivity and actual database-backed menu/availability responses remain
unverified. This is not evidence of a Neon network or authentication failure.
No new successful live response was captured.

Reviewed the two menu OpenAPI operations, source bindings, PostgreSQL adapter,
menu-only composition, live test and adapter tests, plus integration/testing and
backend guidance. No application, contract, schema or test code was changed in
this retry; existing work was preserved. No migrations, database writes, payments,
commits, pushes or merges were performed. Phase 2 was not started.

Fresh verification using bundled Python and .venv/menu-deps:

- Backend regression suite: 42 passed (unit/mocked evidence).
- Integration toolkit: 26 passed (toolkit/mocked evidence).
- Standard checker: 0 blocking issues, 79 total findings; regenerated
  integration-report.json and integration-report.md.
- `python -m openapi_spec_validator contracts/openapi.json`: passed in this retry.
  Validator API validation also passed.
- Live suite: 1 error, 0 live passes; failed before database access.

High severity, deployment/configuration owner: supply the connection variable to
the process executing commands, then repeat the existing read-only live suite.
The menu SQL mapping, category/options contents and database records cannot yet
be confirmed. Existing frontend, deployment/HTTP/CORS, contract-review and later
ordering dependencies below remain open. No Critical finding was identified in
this retry. The earlier verification details below describe the previous run.

Phase 1 implementation is ready for live verification, which is blocked by missing
DATABASE_URL in the Codex process. No actual Neon API response has been observed.
No schema changes, commits, pushes, merges, cart integration or checkout integration
were performed. Existing untracked .vscode/ and test_connection.py were preserved.
Work is on feature/neon-menu-integration, based on integration/backend-database.

## Reviewed and changed files

Reviewed backend app/controllers/models/ports/config, in-memory repositories,
backend tests, contracts/openapi.json and integration-map.json, integration and
persistence guidance, and migrations 001 through 005. Migration 001 supplies the
menu tables; 002 seeds five items and three options; 003 adds synthetic ordering
fixtures; 004 remediates persistence contracts; 005 adds Neon compatibility for
orders/snapshots/payments. None of these SQL files was modified or executed.

Changed: backend/retrobites/adapters/postgres.py (connection and SQL menu adapter),
backend/retrobites/menu_app.py (public menu-only composition), app.py (optional
menu-only routing), models.py (category identity/name), controllers.py (category
and customization serialization), contracts/openapi.json (optional menu fields),
contracts/integration-map.json (source bindings), tests/backend/test_postgres_menu.py,
tests/postgresql/test_live_menu.py, backend/README.md, .gitignore,
docs/integration/BREAKING_CHANGES.md, and this report.

## Verification

- Backend: 42 tests passed, including all existing 39 tests and three new adapter tests.
- Integration toolkit: 26 tests passed.
- Static checker: zero blocking issues; findings include existing partial/proposed
  functionality and manual-review limitations. Generated integration-report.json/md.
- Full OpenAPI validation passed using openapi_spec_validator.validate_spec with
  version 0.7.2. The documented `python -m openapi_spec_validator` command failed
  because this installed package has no __main__; API validation was used instead.
- Psycopg 3.3.9 imports successfully in bundled Python with workspace dependencies.
- Live test: default run skipped (explicit opt-in required); explicitly enabled run
  failed before connecting because DATABASE_URL/RETROBITES_DATABASE_URL was absent.
  This is not a database pass or evidence of a connection failure at Neon.
- No actual API responses are available. Seed SQL is not runtime evidence.

## Findings and remaining dependencies

| Severity | Root cause owner | Finding / next action |
|---|---|---|
| High | Deployment/configuration | Expose DATABASE_URL securely to the running process; repeat the opt-in read-only test and capture actual five-item API response. |
| Medium | Integration/frontend | Optional menu response fields extend the closed schema; affected developer review required before merge. No frontend consumer was changed or verified. |
| Medium | Deployment/backend | Deploy selected WSGI server and verify HTTP ingress/CORS as needed by the frontend. Local tests exercise WSGI calls, not deployed HTTP. |
| High | Backend/database/auth/payment | Cart, checkout, durable order persistence, production authentication and payment wiring remain out of scope. Menu-only composition disables these routes. |

SQL uses parameterized public-ID lookups, deterministic category/item order, one
joined SELECT per call, short-lived connections with read-only repeatable-read
transactions and timeouts. Inactive categories are hidden; unavailable items and
options retain flags; only available options enter the existing option_ids set.
No raw database exception is exposed through WSGI, and no failure returns mock data.
Live SQL mapping, actual category/option contents and remote transport remain
unverified until the environment blocker is resolved. No Critical finding identified
within this menu-only implementation; broader production readiness is not claimed.

Use an environment containing Psycopg and the configured secret, set
RETROBITES_LIVE_MENU_TEST=1, then run
`python -m unittest discover -s tests/postgresql -v`. Successful output is recorded
in ignored live-menu-response.json. Run no migrations or 900_test_queries.sql for
this read-only check.

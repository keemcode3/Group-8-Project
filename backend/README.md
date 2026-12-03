# RetroBites backend

## Complete class-project MVP

Use `python -m backend.retrobites.demo_app` for the complete Neon-backed menu,
shopping cart, totals, checkout and order confirmation flow. Payment is always
simulated; no payment provider or card data is involved. Existing menu/cart entry
points remain available. The demo creates/reuses one synthetic guest session and
uses the existing database schema through 005 without applying migrations.

Start here: [one consolidated PowerShell and frontend API guide](../docs/integration/MVP_GUIDE.md).
It includes environment variables, essential tests, one manual HTTP/Neon end-to-end
command and frontend example requests. Only DATABASE_URL is required. The demo's
default frontend origin is http://localhost:5173; configure
RETROBITES_FRONTEND_ORIGIN if the frontend uses another host/port.

## Neon persistent carts (Phase 2)

Run `python -m backend.retrobites.cart_app` with `DATABASE_URL` (or
`RETROBITES_DATABASE_URL`) and Psycopg installed. This separate composition
preserves the Phase 1 menu-only entry point and enables persistent cart CRUD,
pricing quote and existing order validation, with no checkout/payment routes or
mock fallback. It requires existing schema 001 + 004; it never runs migrations.
Guest tokens are checked against existing unexpired database sessions. Production
customer authentication must be injected; an explicitly enabled local customer
mapping exists only for manual testing. Cart credentials persist as digests.

See [manual PowerShell verification](../docs/integration/NEON_CART_VERIFICATION.md)
for setup, the write-test opt-in, fixture behavior, both ownership modes, server
startup and an HTTP restart check. Live tests are not run by Codex.

## Neon menu only (Phase 1)

Install `backend/requirements-postgres.txt` in your Python environment. Set
`DATABASE_URL` (or `RETROBITES_DATABASE_URL`) through your secret configuration,
then run `python -m backend.retrobites.menu_app`. The local development server
listens on 127.0.0.1:8000. For deployment, call
`backend.retrobites.menu_app.create_menu_app()` from the selected WSGI server.
Only GET /api/menu and GET /api/menu/items/{itemId}/availability are enabled.
No in-memory adapters, ordering routes, migrations, or mock fallback are used.
Database failures return a generic 500 without connection details.

The SQL adapter reads active categories and their items (including unavailable
items), with all customization options and their availability. Prices and option
adjustments come from PostgreSQL as integer minor units. Internal keys stay private.

To verify the five expected catalog items without writes, set
`RETROBITES_LIVE_MENU_TEST=1` and run
`python -m unittest discover -s tests/postgresql -v` from the repository root.
The test calls the WSGI API, validates the contract, checks each availability
endpoint, and saves the successful menu response to ignored `live-menu-response.json`.
It requires credentials in the same process environment; no dotenv loader is used.
See `docs/integration/NEON_MENU_REPORT.md` for current verification limits.

The backend is a dependency-free Python modular monolith. It implements cart
ownership and mutation, authoritative pricing, order validation, atomic checkout
reservation, payment abstraction, fulfillment estimates, order access, and status
transitions through WSGI endpoints from `contracts/openapi.json`. Python was selected because it is
the only language already present in the repository; no runtime framework has
been introduced while the team stack is still undecided.

## Boundaries

- `app.py` is the WSGI composition and routing layer.
- `controllers.py` translates HTTP-shaped requests into service calls.
- `services/` owns cart, pricing, and validation business rules.
- `ports.py` defines menu, cart, order, authentication, and payment interfaces.
- `adapters/in_memory.py` is only a development/test adapter. It is not production
  persistence and the application factory never selects it implicitly.
- `config.py` holds owner-supplied pricing policy. Current defaults are deliberately
  zero because the tax, delivery-fee, and discount values have not been approved.
- `errors.py` centralizes public errors; the WSGI layer never returns stack traces.

Production composition must inject database-team implementations of
`MenuRepository`, `CartRepository`, and `OrderRepository`, plus production
`Authenticator` and `PaymentGateway` adapters. Public UUIDs resolve to internal
integer keys only inside database adapters. See `docs/backend/DATA_ACCESS.md` and
`docs/backend/INTEGRATION.md`.

## Phase 1 verification

```text
python -m unittest discover -s tests/backend -v
python -m unittest discover -s tests/integration_agent -v
python -m openapi_spec_validator contracts/openapi.json
python tools/integration/check.py
```

These are unit and mocked HTTP integration tests. They are not database-backed or
end-to-end tests.

## PostgreSQL development handoff

See [adapter setup](../docs/backend/POSTGRESQL_ADAPTER_SETUP.md) and
[repository checklist](../docs/backend/PERSISTENCE_HANDOFF.md). Optional driver
dependencies are in `requirements-postgres.txt`; `.env.example` is an empty template,
not an implemented environment loader. PostgreSQL composition is pending.

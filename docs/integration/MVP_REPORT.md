# RetroBites college MVP implementation report — 2026-12-03

## Result

### User-confirmed live acceptance

The user confirmed that the complete MVP passed manual end-to-end verification
against Neon outside Codex: cart CRUD, authoritative totals, checkout replay,
order confirmation, simulated payments and persisted PostgreSQL rows. These are
user-confirmed live results, distinct from the offline automated tests below;
Codex did not rerun the live procedure or inspect raw output. This supersedes
the earlier pending-live-verification findings. Development is complete for the
college-project backend MVP. MVP_GUIDE.md is included for the frontend developer.

The complete demo entry point is `python -m backend.retrobites.demo_app`.
It reuses the existing Neon connection, menu/cart repositories, domain services
and API contract. It adds PostgreSQL order persistence and a deterministic
simulated successful payment. No real payment provider, new schema, advanced
authentication, tracking, staff controls or production infrastructure was added.
The completed backend is prepared for publication on feature/neon-cart-integration;
the earlier Phase 1 checkpoint a048d1f remains intact. No merge into main is authorized.

The [single consolidated guide](MVP_GUIDE.md) is the current handoff for setup,
PowerShell commands, frontend endpoints/example requests and one manual
end-to-end procedure. Older phase-specific guides remain historical references.

## Working flow and boundaries

The demo exposes live menu/availability, cart creation and reads, add/remove/update
quantity, options and special instructions on add, totals, validation, checkout,
confirmation and simulated payment status. Cart/order owner references and
credential digests persist in Neon. The default demo guest is created/reused at
startup; no account setup or login is required for the class presentation.

Checkout locks the source cart, checks owner/revision/state and checks for an
owner-scoped idempotency replay before rebuilding an order. A single SQL menu
snapshot feeds the existing validation/pricing/snapshot logic. One transaction
persists the order, item and option snapshots, order credential and initial
history, then consumes the cart. Errors roll back that unit. A separate atomic
transaction records simulated paid state, confirmation and history. Identical
retries converge on the original order/reference, including after restarting the
backend; conflicting key reuse is rejected. If interrupted between order commit
and simulated payment, retry the same request/key to complete confirmation.

The demo leaves the existing zero tax, fee and discount defaults in place and
uses integer USD cents from PostgreSQL for prices/options. No pricing rules were
invented. Confirmation reads stored snapshots rather than current menu prices.
An order ID is returned from checkout and complete confirmation from the existing
GET confirmation route. No raw card information is accepted or required.

Existing menu-only/cart-only entry points and automated tests are preserved.
Existing complete-domain services retain their business rules; the demo exposes
only the needed order read endpoints, excluding tracking, staff queues, payment
retry and cancellation. The documented demo uses pickup. Existing delivery input
shape is still understood by checkout, without introducing delivery tracking.

## Reviewed endpoints and files

Reviewed contracts/openapi.json cart/menu/quote/checkout/confirmation/payment
operations and shared schemas; contracts/integration-map.json; integration README,
repository integration skill, persistence handoff; models, config, controllers,
app routing, cart/pricing/validation/fulfillment/checkout/order services; existing
PostgreSQL menu/cart adapters; schema files 001, 004, 005 and test doubles.

Routes reviewed: GET /api/menu, GET /api/menu/items/{itemId}/availability,
POST /api/carts, GET /api/carts/{cartId}, POST /api/carts/{cartId}/items,
PATCH/DELETE /api/carts/{cartId}/items/{itemId}, POST /api/pricing/quote,
POST /api/orders/validate, POST /api/checkout,
GET /api/orders/{orderId}/confirmation and GET /api/orders/{orderId}/payment.
No contract signatures were changed; source bindings were extended. Browser
preflight permits the exact configured frontend origin and existing token headers.

New/updated for this MVP turn:

- backend/retrobites/adapters/postgres_order.py — transactional checkout,
  order/item/customization snapshots, confirmation reads and simulated payment rows.
- backend/retrobites/demo_app.py — simple complete demo composition, stable
  simulated gateway, demo guest bootstrap and configurable local frontend CORS.
- tests/backend/test_demo.py — nine offline SQL-adapter/HTTP regression tests.
- tools/demo/verify.py — manual-only HTTP/Neon verification with explicit opt-in;
  creates one synthetic order and verifies saved rows without schema changes.
- docs/integration/MVP_GUIDE.md — consolidated manual and frontend handoff.
- docs/integration/MVP_REPORT.md — this report.
- backend/README.md, docs/integration/README.md and KNOWN_GAPS.md — current demo
  links and distinction from historical production-readiness requirements.
- contracts/integration-map.json — concrete demo/order source bindings.

Earlier Phase 2 changes are included in the completed backend: app.py optional controllers,
postgres_cart.py, cart_app.py, test_postgres_cart.py, test_live_cart.py,
NEON_CART_REPORT.md and NEON_CART_VERIFICATION.md. Unrelated pre-existing
.vscode/ and test_connection.py were preserved locally and excluded from Git.
Virtual environments, credentials and temporary test output are ignored; only
required implementation, test sources, bindings and documentation are included.
No database SQL files were changed.

## Tests and evidence

- Backend regression suite: **63 passed**, including all earlier 54 and nine new
  MVP tests. Tests cover simulated full flow, confirmation, totals, idempotent
  replay, consumed carts, SQL writes and snapshot mapping, stale revisions,
  transaction-abort paths, CORS and absence of advanced routes.
- Integration toolkit suite: **26 passed**.
- Full OpenAPI validator CLI: **passed**.
- Standard checker: **0 blocking issues, 84 total findings**. Generated ignored
  integration-report.json and integration-report.md. Existing partial/proposed
  capabilities and heuristic manual-review notices remain visible.
- `git diff --check`: **passed**.
- Manual verifier: exercised fully with fake HTTP/database responses in an
  offline regression test. No live HTTP/Neon call was made by that test.
- Phase 1 Neon menu/availability and Psycopg connectivity: previously confirmed
  by the user outside Codex, recorded in NEON_MENU_REPORT.md.
- Live MVP end-to-end verification: **passed, user-confirmed outside Codex**,
  including cart CRUD, totals, checkout replay, confirmation, simulated payments
  and persisted PostgreSQL rows. No live tests were executed by Codex; separate
  live regression suites are not inferred to have run from this confirmation.

## Findings and remaining class-project dependencies

No Critical finding identified in reviewed MVP scope.

| Severity | Root cause layer/owner | Finding / action |
|---|---|---|
| Resolved (previously High) | Integration/manual verification | User confirmed successful manual Neon end-to-end verification, including actual persisted rows and checkout replay. Codex did not independently rerun live checks. |
| Low | Database/setup | The tested Neon database supports the MVP flow. Other environments still require existing migrations through 005; no additional schema change is needed or included. |
| Medium | Frontend | The backend API and example fetch requests are ready; frontend UI wiring is owned by the frontend developer and has not been changed or verified here. Set the exact frontend origin for browser calls. |
| Low | Demo configuration | The shared demo guest token is intentionally for class use. Keep it stable across restarts. Every demo startup renews only its own guest session; the manual end-to-end check leaves one synthetic confirmed order per successful run for review. |

Real payment processing, production hosting, advanced customer/staff authentication,
delivery tracking and operational restaurant policies are explicitly outside this
college MVP and are not acceptance blockers. Backend development and manual MVP
acceptance are complete. Frontend developers can use the included MVP_GUIDE.md
to connect their UI to the completed API.

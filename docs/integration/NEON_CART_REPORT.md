# Phase 2 PostgreSQL cart integration — 2026-12-03

## Outcome and evidence

Phase 1 manual results were recorded in NEON_MENU_REPORT.md as user-confirmed,
superseding historical missing-environment verification limits. Local checkpoint
commit: `a048d1f` on feature/neon-menu-integration. Phase 2 work is isolated on
feature/neon-cart-integration. No push, merge, migration or live database call
was performed. Existing .vscode/ and test_connection.py were left untouched.

Implemented PostgresCartRepository against existing schema 001 + 004, with
persistent owner references, credential digests, cart items, options, instructions
and optimistic revisions. The separate cart_app composition enables menu, cart
CRUD, pricing quote and existing validation; Phase 1 menu_app stays unchanged.
Checkout, payments, fulfillment and order processing are not enabled here.
No in-memory repository or fallback is selected. Database failures produce the
existing sanitized errors. Cart API payloads and business services are unchanged.

Mutations resolve the owner, lock the active cart, check expected revision and
active credential, replace the aggregate and advance revision in one transaction.
Exceptions roll back the whole replacement. New item/option availability is
rechecked under shared catalog locks. Readback uses a repeatable-read snapshot.
Existing unavailable lines remain removable or quantity-editable as permitted by
the existing service; quotes reject unavailable selections. Internal IDs remain
private and all external values use SQL parameters. Database prices and option
adjustments feed the existing PricingService; client totals are not authoritative.

## Analyzed files and endpoints

Reviewed contracts/openapi.json, contracts/integration-map.json,
docs/integration/README.md, TESTING.md, REPAIR.md, the repository integration skill,
backend README, models, ports, app, controllers, CartService, PricingService,
OrderValidationService, in-memory adapter semantics, Phase 1 SQL adapter and entry
point, database migrations 001, 004 and 005, and backend/live test entry points.

Reviewed methods/routes: GET /api/menu; GET /api/menu/items/{itemId}/availability;
POST /api/carts; GET /api/carts/{cartId}; POST /api/carts/{cartId}/items;
PATCH and DELETE /api/carts/{cartId}/items/{itemId}; POST /api/pricing/quote;
POST /api/orders/validate. PATCH continues to update quantity only. Options and
instructions are set on add; remove/re-add to change those selections. No
contract extension or schema migration was introduced. Status remains partial
until live Phase 2, production authentication and frontend/deployment verification.

Changed files:

- backend/retrobites/adapters/postgres_cart.py — cart transactions and persistence.
- backend/retrobites/cart_app.py — explicit menu/cart/quote composition, persisted
  guest authentication and opt-in local customer verification adapter.
- backend/retrobites/app.py — independently optional controllers for safe Phase 2
  composition; existing complete and menu-only factories retain their routes.
- tests/backend/test_postgres_cart.py — 12 offline regression tests.
- tests/postgresql/test_live_cart.py — four explicit opt-in live tests.
- contracts/integration-map.json — source bindings for cart/quote/validation.
- backend/README.md — Phase 2 setup and composition notes.
- docs/integration/NEON_CART_VERIFICATION.md — exact manual PowerShell commands.
- docs/integration/NEON_CART_REPORT.md — this evidence and dependency report.

The Phase 1 report update is included in checkpoint a048d1f, separate from these
Phase 2 changes. Checker-generated integration-report.json and integration-report.md
are ignored output artifacts.

## Verification

- Backend suite: **54 passed**, preserving the existing 42 and adding 12 offline
  cart tests (including script-driven SQL adapter and WSGI configuration tests).
- Integration toolkit suite: **26 passed**.
- `python -m openapi_spec_validator contracts/openapi.json`: **passed**, with
  installed workspace tooling dependencies.
- Standard checker: **0 blocking issues, 81 total findings**. Generated standard
  JSON/Markdown reports; heuristic/manual-review findings are not runtime proof.
- `git diff --check`: **passed**.
- Live test source syntax and referenced contract schema names: checked offline.
- Live Phase 2 suite: **not executed**. No skipped or unverified live checks are
  represented as passes. DATABASE_URL is unavailable to Codex. The user will run
  exact commands in NEON_CART_VERIFICATION.md outside Codex.
- No production auth, HTTP ingress/CORS, UI cart interaction or actual restart
  result is claimed. The authored live suite verifies fresh-process persistence,
  both owner modes, CRUD, options/instructions, contract responses, database-price
  quotes, rollback, simultaneous writes, rejected credentials and expired guests.

## Findings, compatibility and owner dependencies

No Critical issue identified within the reviewed Phase 2 scope.

| Severity | Root cause layer/owner | Finding and next action |
|---|---|---|
| High | Deployment/integration | Phase 2 SQL and HTTP behavior remain unverified on Neon. Run the four opted-in synthetic write tests on a dedicated development/test branch, then perform the HTTP restart check. |
| High | Backend/authentication | No registered-customer bearer-session schema or production authenticator exists. Inject the trusted Authenticator port for deployment. The explicitly enabled local mapping is only for manual testing; no customer ID is trusted from request bodies/headers. |
| Medium | Database/deployment | Cart support requires existing 004 public identity columns and cart_access_credentials, beyond the base cart tables in 001. Missing 004 is an incompatibility and fails without fallback. Its presence on the target is unverified; no migration was run or changed. |
| Medium | Database/authentication | Legacy/seed carts without an active matching-owner credential cannot be read through this API. Existing guest sessions require their original raw credential and a valid expiry. No guessed credential, automatic backfill, guest issuer or user registration endpoint is introduced. |
| Medium | Frontend/backend contract | Existing PATCH supports quantity only. Options/instructions are preserved across updates and can be changed by removing/re-adding the line. An in-place extension needs a separately reviewed contract change. |
| Medium | Backend/product | Tax, delivery fee and discount defaults remain zero pending approved business policy. Supply approved PricingConfig values; no new pricing policy was invented. |
| Medium | Frontend/deployment | No frontend consumer, production WSGI hosting or HTTP/CORS integration was changed or verified. The included loopback server is for local manual verification. |
| Low | Integration/database tests | Interrupted live runs can leave uniquely named synthetic fixtures. Normal cleanup targets only that test's exact owner IDs. Manual HTTP examples intentionally leave their cart for restart verification. |

No known schema change is necessary for the cart port when 001 + 004 are present.
Actual deployed schema compatibility, permissions and data constraints remain
pending the user's manual execution. Checkout/payment persistence remains outside
Phase 2 scope. Standard checker findings also retain existing partial/proposed
operations and broader production dependencies; they are not silently resolved.

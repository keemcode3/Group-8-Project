# Database integration and schema execution

## Environment

Approved development assumption: PostgreSQL. The installed client is PostgreSQL
19.0 at `C:\Program Files\PostgreSQL\19\bin\psql.exe`. The local terminal did
not return a server-version result, so run this in pgAdmin Query Tool while
connected to `retrobites`:

```sql
SELECT version();
SELECT current_database(), current_schema();
```

Expected database: `retrobites`; expected schema: `public`. Record the exact
`version()` output with the backend setup notes before runtime adapter work.

## Apply the schema in pgAdmin 4

1. Connect pgAdmin to the local server and expand **Databases → retrobites**.
2. Select the `retrobites` database and open **Tools → Query Tool**.
3. Open `database/sql/001_create_schema.sql` in VS Code, copy its full contents,
   and paste them into Query Tool.
4. Execute once. Confirm the query completes with `COMMIT` and no error; refresh
   **Schemas → public → Tables**. The schema script is transactional and targets
   a fresh database. Do not rerun it after successful creation.
5. Confirm table creation with:

```sql
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
ORDER BY table_name;
```

The initial schema should create 17 tables. No sample rows are inserted in Phase
2; role/category/reference and synthetic test data belong to Phase 3.

## Optional terminal execution

If terminal access to the local server works, run from the repository root in
PowerShell. Psql prompts for a password if local authentication requires one;
do not place it in the command line or a committed file.

```powershell
& 'C:\Program Files\PostgreSQL\19\bin\psql.exe' -d retrobites -v ON_ERROR_STOP=1 -f database/sql/001_create_schema.sql
```

To verify server version in terminal:

```powershell
& 'C:\Program Files\PostgreSQL\19\bin\psql.exe' -d retrobites -Atc 'SELECT version();'
```

No database credentials are committed. Do not run against production or use
customer data for development tests.

## Schema behavior and operational boundaries

- `customer_orders.idempotency_key` has a unique constraint. Backend must
  atomically claim/check the key and return the previously created order for a
  matching retry; reject reuse of a key with a different request fingerprint.
- Create the order, immutable order item/option snapshots, initial status history,
  payment attempt, and cart state change in one database transaction. Lock or
  revision-check the cart to prevent stale/parallel checkout.
- A database transaction cannot include an external payment provider. The backend
  must use provider-side idempotency and a recoverable pending-payment/outbox or
  retry strategy so a timeout does not create duplicate charges.
- `payments` is separate from fulfillment status. The order response's
  `paymentStatus` must be derived from a backend-defined payment selection policy
  (for example latest attempt) because one order can have multiple attempts.
- Menu items/options should be deactivated rather than deleted after use. Order
  snapshots preserve purchased names/prices even if source menu records change.
- `order_status_history` must receive an initial `pending` row in the checkout
  transaction and a row for every subsequent order status update. Update the
  current status and append history together in the same transaction.
- `updated_at`, cart revision increments, authorization, status-transition rules,
  address ownership, inventory/availability checks, pricing/tax/fee calculation,
  and payment verification are backend responsibilities.

## Contract gaps and compatibility notes

The contract remains unchanged. All 18 operations remain proposed.

1. **Integer database IDs vs string API IDs:** menu, cart, order, and item schemas
   expose string IDs, while the backend branch currently generates UUID strings
   for carts and cart items. The schema now keeps integer internal keys plus
   required unique `public_id` values for categories, menu items/options, carts,
   cart items, orders, and order items. The database adapter must resolve public
   IDs to internal keys;
   it must not expose identity integers as the contract IDs.
2. **Cart-item contract drift:** the remote backend branch's `models.py` emits
   `specialInstructions` and its branch contract includes that field, while the
   current working-tree contract must be checked before any contract update.
   The schema stores this backend value with a 500-character constraint. The
   database layer must not silently change the API contract.
3. **Cart ownership is not supplied by the current backend port:**
   `CartRepository.create(cart)` receives only the in-memory Cart, which has no
   registered-user or guest-session owner. The adapter cannot satisfy the
   schema's exactly-one-owner constraint until backend composition supplies an
   owner context and maps the access-token hash to a guest session or an agreed
   authenticated-cart credential record.
4. **Estimated times are missing from response schemas:** the database stores
   `estimated_ready_at`, `estimated_delivery_at`, and estimated preparation
   minutes, but `Order` and `Tracking` do not expose those fields. Backend cannot
   return them contract-compliantly until the contract is reviewed and updated.
5. **Menu item options are underspecified:** cart input accepts `optionIds`, but
   the public MenuItem schema has no options or option prices. The schema supports
   options; backend/frontend need an approved way to discover and price them.
6. **Customer/staff identity operations are absent:** the schema supports users
   and roles, but the contract has no registration/login/account/profile or staff
   provisioning operations. Authentication and authorization remain backend
   decisions.
7. **Mock payment contract is not fully specified:** a generic payment row can
   store provider `mock` and a provider reference; the webhook signature/payload
   and provider idempotency rules remain unresolved. No card data is stored.
8. **Country scope:** current address fields support US delivery (`country = US`)
   to match the USD-only requirement. Broader delivery geography requires a
   reviewed schema/business change.

Any API signature changes must follow `docs/integration/BREAKING_CHANGES.md` and
receive affected-owner review. Do not mark proposed operations as implemented or
bind them in `contracts/integration-map.json` until backend/frontend code exists.

## Phase 2 integration review record

- **Reviewed inputs:** `AGENTS.md`, `docs/integration/README.md`,
  `docs/database/PHASE_PLAN.md`, and `contracts/openapi.json`.
- **Reviewed endpoints:** all 18 proposed operations: menu list/availability;
  cart create/get/add/update/remove; pricing quote; order and fulfillment
  validation; checkout; payment get/webhook; confirmation; tracking;
  cancellation; staff order list/status update.
- **Working/missing integrations:** no application route, database adapter, or
  frontend client exists. No integration is represented as working.
- **Contract violations:** none were silently corrected; the OpenAPI file and
  integration map were not modified. The findings below are modeling/interface
  gaps requiring owner decisions or API review.
- **Changes made:** added the ERD, PostgreSQL schema, database integration guide,
  backend data-access guide, and Phase 2 status in the plan.
- **Checks:** manual schema review found 17 `CREATE TABLE` statements. PostgreSQL
  client version query reports 19.0. Server connectivity/version, SQL execution,
  constraints at runtime, and application behavior remain unverified. The
  repository integration checker could not run because `python` is unavailable
  in this shell; no checker report is claimed.
- **Owner dependencies / remaining findings:**

| Severity | Root owner | Finding and next action |
|---|---|---|
| High | Database | The SQL has not been executed against the local server. Run it once in pgAdmin on a fresh development database and verify the server version and 17 tables before approving the schema. |
| Medium | Backend/API owners | OpenAPI IDs are strings while database keys are integers. Agree on decimal-string serialization or review an opaque-ID contract mapping. |
| Medium | Backend/API owners | Estimated preparation/delivery timestamps have no `Order` or `Tracking` response fields. Review a contract addition before exposing these values. |
| Medium | Frontend/backend/API owners | `optionIds` are accepted, but menu responses expose no option catalog or price. Define the public representation and pricing semantics. |
| Medium | Backend | Account registration/login and staff provisioning/auth are absent. Define identity and role assignment before using `app_users`/`user_roles`. |
| Medium | Backend/payment owner | Mock payment event, provider idempotency, and `Order.paymentStatus` selection policy need implementation decisions; database constraints alone cannot prevent duplicate external charges. |
| Low | Product/backend | Address schema is US-only to match USD scope. Confirm this covers the service area. |

The local database is reported by the user to exist, but its server version and
schema state are not evidenced from this terminal. No payment provider or customer
data was used.

## Phase 2 database-only verification

`sql/902_cart_database_verification.sql` is the database-owned cart check. It
verifies exactly-one-owner rows, customization relationships and prices,
special-instruction length enforcement, revision rollback, and the row-lock
procedure for two Neon SQL Editor sessions. It must run only on an isolated test
branch. The backend developer's Python repositories remain outside database
ownership and the overlapping local commits are preserved for comparison.

Database incompatibilities to coordinate: migration 005 must be applied before
credential-backed cart access; 900 contains write probes despite its read-only
label; and customization prices are USD cents by convention because the option
table has no separate currency column. No schema change is proposed in this
phase.

## Backend remediation review

The remote backend reference remains `b4dee48`; no database change-request file
or finalized transition matrix is present in the remote branch or local working
tree. Migration `004_backend_integration_remediation.sql` implements only
structurally unambiguous requirements: public identity mapping, credential digest
storage, durable order versions, owner-scoped idempotency, complete snapshots,
and payment attempt/event metadata.

The migration intentionally does not encode an order transition graph. The
contract lists status names but does not define allowed edges. Backend must supply
the approved state machine before a transition table, trigger, or database check
can be added. The sample order follows `pending → confirmed → preparing →
ready_for_pickup → completed`.

Credential rows have expiry and revocation fields. Backend must define issue,
rotation, revocation, and guest-to-account conversion behavior; the database
enforces owner shape and digest uniqueness but cannot infer lifecycle events.

## Phase 3 verification record

- Reviewed PostgreSQL compatibility for identity columns, `timestamptz`, partial
  indexes, composite foreign keys, `ON CONFLICT`, savepoints, and
  `IS DISTINCT FROM` checks.
- Added `002_seed_reference_data.sql`, `003_seed_sample_data.sql`, and
  `900_test_queries.sql`.
- The test script covers table count, foreign-key/unique/check constraint
  inventory, public-ID uniqueness, cart owner count, duplicate idempotency-key
  rejection, cart ownership rejection, and rollback behavior.
- No SQL was executed in this environment because terminal connection to the
  local PostgreSQL server did not complete. Run the scripts through pgAdmin in
  the documented order and record the output.
- No adapter code was added: the remote backend exposes only menu/cart protocols,
  and its cart creation interface lacks owner context. Implementing order/payment
  methods would guess backend responsibilities.

## Remediation execution in pgAdmin

The server listener is reachable on `localhost:5432`, but terminal `psql` could
not complete authentication in this environment. In pgAdmin, connect to the
local server and select database `retrobites`, then run the following files in
order. On an existing Phase 3 database, run only 004 and 900:

```text
database/sql/001_create_schema.sql
database/sql/002_seed_reference_data.sql
database/sql/003_seed_sample_data.sql
database/sql/004_backend_integration_remediation.sql
database/sql/900_test_queries.sql
```

Run each file as a separate Query Tool execution with the transaction output
visible. Before applying 004 to an existing database, verify that 001–003 have
already completed. The migration is versioned and is not intended to be run
twice. Confirm the test notices include duplicate idempotency rejection, no-owner
rejection, and two-owner rejection; confirm the rollback probe returns zero.

## Neon deployment

Create an isolated Neon development branch/database, open Neon Console → SQL
Editor, select that branch, and execute 001, 002, 003, 004, 005, then 900 as
separate statements/files. Never commit a Neon URL, password, pooled connection
string, or token. Verify `current_database()`, `current_schema()`, `version()`,
the information-schema table count, menu rows, order statuses, and owner-scoped
idempotency indexes. Use the isolated branch for destructive probes.

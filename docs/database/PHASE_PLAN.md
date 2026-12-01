# RetroBites database plan

## Phase 1: Planning and environment (reviewed)

The repository currently contains the proposed OpenAPI contract and integration
tooling, but no application source, database schema, migrations, database engine,
or configured runtime. Every API operation is marked proposed. Do not treat the
contract as a deployed service.

Approved database target: PostgreSQL 19.x, generated integer identity keys,
USD integer cents, registered and guest checkout, persistent carts, and
mock-provider payment references. The installed local client reports 19.0. The
terminal did not return a server version; query `SELECT version();` in pgAdmin.
The local `retrobites` database is reported as created by the user.

## Proposed repository layout

All database assets will live at the repository root:

```text
database/
  README.md
  sql/
    001_create_schema.sql
    002_seed_reference_data.sql
    003_seed_sample_data.sql
    900_test_queries.sql
  diagrams/
    retrobites-erd.mmd
  docs/
    DATA_ACCESS.md
    DECISIONS.md
```

Scripts will be numbered and rerun behavior will be documented. Credentials,
local database files, dumps, and `.env` files must stay out of Git. A sample
configuration may contain variable names and harmless placeholders only.

## Proposed data model scope

The model will cover customer accounts, staff roles, menu categories/items and
availability, orders and immutable order-item snapshots, payment state and
provider references, pickup/delivery fulfillment, saved/delivery address data,
status history, and estimated completion timestamps. Passwords will be stored
only as backend-generated password hashes. Payment data will be limited to safe
provider references and status metadata; no PAN, CVV, or other raw card data.

Normalization target is at least third normal form for account, staff, menu,
address, and status/reference data. Order items will deliberately snapshot item
name and unit price in integer minor units plus currency so menu edits do not
rewrite historical orders. Derived totals remain backend-calculated and must
not be trusted from the client. Constraints will cover required values, valid
nonnegative amounts, positive quantities, uniqueness, foreign keys, and agreed
status/fulfillment values. Transition rules, atomic checkout/idempotency behavior,
address retention, and pricing/tax rules need backend/product agreement before
being encoded.

## API alignment to review with backend

Contract components imply the following storage needs:

- `MenuItem`: stable opaque ID, name, integer-minor-unit price and availability;
  `/api/menu` and `/api/menu/items/{itemId}/availability`.
- `Cart*`, `pricing_quote`, validation, and checkout use menu item IDs and
  quantities. The initial proposed database scope does not assume persistent
  carts; backend must say whether carts are ephemeral or require persistence.
- `OrderInput` carries `cartId`, `cartRevision`, and a pickup/delivery choice.
  `Order` and `Totals` require item snapshots, fulfillment, totals, order state,
  and payment state. Checkout must calculate authoritative amounts server-side.
- `Address` is required for delivery and has line1, optional line2, city, region,
  postal code, and country. Retention and whether guest addresses become saved
  customer addresses are product/privacy decisions.
- `Payment`/`Webhook` expose status and provider references only. The current
  generic webhook proposal is insufficient to implement a real provider without
  provider-specific signature, payload, replay, and idempotency decisions.
- `Tracking`, cancellation, staff order listing, and staff status update require
  status history and ownership/role checks. Status values are proposal values;
  backend and product owners must approve allowed transitions.

All 18 operation IDs remain proposed: `menu_list`, `menu_availability`,
`cart_create`, `cart_get`, `cart_add`, `cart_update`, `cart_remove`,
`pricing_quote`, `order_validate`, `fulfillment_validate`, `checkout_create`,
`payment_get`, `payment_webhook`, `order_confirmation`, `order_tracking`,
`order_cancel`, `staff_orders`, and `staff_status`.

## Phases and completion checks

1. **Planning and environment:** reviewed and approved for PostgreSQL 19.x and
   the assumptions recorded above. Confirm the server version in pgAdmin.
2. **ERD and normalized schema (created; awaiting user review):** diagram at
   `database/diagrams/retrobites-erd.mmd`; initial schema at
   `database/sql/001_create_schema.sql`; integration and data-access docs under
   `database/docs/`.
3. **Reference and synthetic seed data (created; awaiting database execution):**
   `database/sql/002_seed_reference_data.sql` and
   `database/sql/003_seed_sample_data.sql`; all identities and payment data are
   synthetic.
4. **Backend data-access guide:** document parameterized query/transaction
   operations and contract mappings in `database/docs/DATA_ACCESS.md`.
5. **Database verification (checks created; runtime pending):** safe SQL checks at
   `database/sql/900_test_queries.sql` cover schema metadata, constraints,
   ownership, idempotency, and rollback behavior. Run them against the local
   database and record exact results before approval.
6. **Integration handoff and GitHub:** review contract compatibility, update
   integration documentation/map only when real bindings exist, create a feature
   branch, commit database assets, and push only after repository access permits.

For PostgreSQL, the intended local execution pattern (once the engine is agreed
and installed) is:

```powershell
createdb retrobites_dev
psql -d retrobites_dev -v ON_ERROR_STOP=1 -f database/sql/001_create_schema.sql
psql -d retrobites_dev -v ON_ERROR_STOP=1 -f database/sql/002_seed_reference_data.sql
psql -d retrobites_dev -v ON_ERROR_STOP=1 -f database/sql/003_seed_sample_data.sql
```

Use a local development role with only the privileges needed for the scripts.
Never place credentials in commands saved to docs or in committed files. The
connection string belongs in an ignored local `.env` or user environment and its
format must be coordinated with the backend runtime once selected.

## Phase 1 handoff

Backend developer should review/decide: PostgreSQL engine/version; expected ID
format; whether carts persist; guest vs account checkout behavior; customer/staff
identity ownership; approved order/payment statuses and transitions; provider
reference fields (no raw card data); transaction/idempotency boundaries; and the
query shapes needed by the 18 proposed operations. Database work should proceed
against the agreed contract and record any requested API signature change through
the existing breaking-change review process.

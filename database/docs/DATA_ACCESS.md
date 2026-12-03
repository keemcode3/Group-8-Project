# Backend data-access operations

This document defines storage-facing operations for the backend adapter. It does
not implement API routes, pricing, authorization, or payment business logic. Use
parameterized SQL, a transaction per write unit, and a least-privileged database
role. Do not log credentials, capability tokens, or full delivery addresses.

## Current backend interface and adapter scope

The reviewed backend branch currently defines only `MenuRepository.get/list` and
`CartRepository.create/get/save`. A PostgreSQL adapter can implement those three
operations after the backend supplies owner context and a database connection.
Order, payment, webhook, status-history, and checkout repository methods are not
defined by the branch, so they remain documented persistence requirements rather
than guessed code.

Use `RETROBITES_DATABASE_URL` from the local environment, or separate
`RETROBITES_DB_HOST`, `RETROBITES_DB_PORT`, `RETROBITES_DB_NAME`,
`RETROBITES_DB_USER`, and secret-managed password variables. Never commit these
values or put passwords in SQL, source, logs, or command history.

Resolve menu/cart/order strings against their `public_id` columns; identity
integers remain internal. Map menu option public IDs into `MenuItem.option_ids`.
Persist `special_instructions` after backend validation. Cart `save` must update
only when the expected revision matches and must reconcile child rows in the same
transaction; a zero-row update maps to a conflict.

## API operation mapping

| Proposed operation | Required database work |
|---|---|
| `menu_list` | Select active categories/items and available options; map integer IDs to contract string IDs; return integer cents and USD. |
| `menu_availability` | Read an item by ID and current `is_available`; item existence is separate from unavailable state. |
| `cart_create` | Insert a cart for exactly one registered `user_id` or `guest_session_id`; persist the backend-generated UUID/string as `carts.public_id`, return it with revision 0, and store only a SHA-256 capability-token digest (in `guest_sessions.token_hash` or an agreed authenticated-cart credential store). |
| `cart_get` | Resolve/authorize cart by ID and token/user ownership; read items/options and revision. |
| `cart_add` | Lock active cart, verify menu item/options are active and belong to that item, insert the backend-generated cart-item UUID/string into `cart_items.public_id`, persist `specialInstructions` (maximum 500 characters), insert option selections, increment revision, commit. |
| `cart_update` | Authorize and update quantity; increment revision in same transaction. |
| `cart_remove` | Authorize and delete the item; increment revision in same transaction. |
| `pricing_quote` | Read current menu and option prices for the specified cart revision; return provisional calculation only. |
| `order_validate` | Read cart revision, item/option existence and availability; report issues without creating an order. |
| `fulfillment_validate` | Apply backend-owned hours, range, delivery fee and address rules; persistence supports address snapshots. |
| `checkout_create` | See atomic checkout sequence below. |
| `payment_get` | Authorize order owner/capability; read selected/latest payment attempt. |
| `payment_webhook` | After backend signature validation, deduplicate provider event, record event, update payment status transactionally. |
| `order_confirmation` | Authorize order; read order, item snapshots, totals, fulfillment and payment state. |
| `order_tracking` | Authorize order; read current order status and latest history timestamp. |
| `order_cancel` | Authorize and validate transition; update order status plus append history atomically. Refund policy/provider action is separate backend work. |
| `staff_orders` | Enforce staff role; query/filter orders and associated current payment/status data with stable pagination. |
| `staff_status` | Enforce staff role; compare `expectedStatus`, validate transition, update status and append history in one transaction. |

## Atomic checkout sequence

Use one database connection and transaction. The exact SQL may use a query builder,
but must preserve these guarantees:

1. Resolve the backend UUID/string cart ID through `carts.public_id`, then authorize
   using the authenticated user or guest capability;
   lock the active cart row (`SELECT ... FOR UPDATE`) and verify the requested
   `cartRevision`.
2. Claim the idempotency key with a unique insert into `customer_orders`. On
   unique conflict, load the existing order. If the request fingerprint matches,
   return its result; if not, return a conflict. Never create a second order.
3. Re-read current item/option prices and availability under the chosen isolation
   and locking strategy. Calculate authoritative totals in backend code.
4. Insert the order with contact and delivery address snapshots and amount fields.
   Insert every `order_items` row with the item name, unit price, quantity, and
   line total snapshot. Insert selected options into `order_item_options` with
   option-name and price snapshots.
5. Insert initial `order_status_history` (`from_status = NULL`,
   `to_status = 'pending'`) and a pending `payments` attempt with provider `mock`.
6. Mark the cart checked out and increment its revision; commit all database
   writes together.
7. Initiate/confirm the mock provider payment using a provider-side idempotency
   key derived from a stable order/payment ID. Since the provider call cannot be
   part of the SQL transaction, make retry/reconciliation safe. Do not hold an
   open database transaction while waiting on a remote provider.

Use `READ COMMITTED` plus explicit row locks/unique constraints or a stronger
isolation level with serialization retry handling. Backend owns the exact
implementation and concurrency tests.

## Status and payment writes

For an order status change, update `customer_orders.order_status` only when it
matches the expected current status, then insert the corresponding history row
before commit. If either statement fails, roll back both. The schema constrains
valid status names but intentionally does not encode the transition graph; product
and backend owners must define allowed transitions.

Payment status changes do not update order fulfillment status. Persist each
attempt in `payments`; deduplicate notifications using `(provider,
event_reference)` in `payment_events`; update a payment and add its event in the
same transaction. The backend must select and document the payment attempt used
for `Order.paymentStatus`.

## Index and retention notes

Indexes cover category/menu display, cart ownership and contents, customer/guest
order lookup, staff status queues, order history, payment lookup and webhook
deduplication. Foreign-key columns used in list/ownership paths have supporting
indexes where PostgreSQL does not automatically create one. Avoid hard-deleting
orders, payments, or history. Account erasure/retention and guest-session expiry
need an approved privacy policy; anonymize contact snapshots deliberately if
required rather than cascading order deletion.

## Remediation migration and adapter requirements

Migration `004_backend_integration_remediation.sql` adds public identity mapping
for users and guests, separate cart/order credential-digest tables, durable order
versions, owner-scoped idempotency indexes, complete customization/item snapshots,
and durable payment attempt/event identifiers. Credential lookup must require an
unexpired, non-revoked digest and match the resource owner. Order updates must
increment `order_version` with an expected-version predicate; a zero-row update
maps to a stale-write conflict. Idempotency lookup must scope a key to exactly one
registered user or guest session and compare the stored request fingerprint.

Migration 005 also persists source cart public ID/revision, complete source menu
and customization public IDs, backend status values, cancellation/audit fields,
and unique `(order_id, attempt_key)` payment reservations.

The branch still exposes only menu/cart repository protocols. Order, payment,
credential, and checkout repository methods remain backend-owned interfaces; no
adapter code was invented for them.

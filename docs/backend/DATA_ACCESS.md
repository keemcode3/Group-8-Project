# Backend data-access requirements

This document defines adapter behavior, not PostgreSQL tables or migrations. The
database developer owns schemas and may use integer primary keys internally. Every
backend port accepts and returns opaque string public IDs; internal keys must never
appear in API models or HTTP responses.

## Identity and ownership

`OwnerRef` has exactly one kind (`customer` or `guest`) and one trusted subject.
It is constructed by the authentication/session adapter, never from customer IDs
in request bodies. `CartRepository.create(cart, owner)` must persist the owner in
the same transaction as the cart and reject a mismatch between `cart.owner` and
the explicit trusted owner argument. Database constraints should additionally
prevent an ownerless or multiply owned record.

## Required cart operations

- `create(cart, owner)`: persist a new public cart ID and exactly one owner.
- `get_by_public_id(cart_public_id)`: resolve privately to any internal key.
- `save_by_public_id(cart, expected_revision)`: atomically compare and increment
  the revision; report a conflict when stale.

Menu lookups use public menu-item IDs. The adapter must return authoritative price,
currency, availability, and supported option IDs from a consistent read.

## Atomic checkout boundary

`OrderRepository.begin_checkout(order, idempotency_key, request_fingerprint,
owner)` must perform one transaction that:

1. Reserves uniqueness for `(owner, idempotency_key)`.
2. Rejects reuse of that key with a different request fingerprint.
3. Inserts the pending order and its customer, fulfillment, item, customization,
   unit-price, total, and estimated-completion snapshots.
4. Returns the original order on a matching retry without inserting another order.

The transaction commits before an external payment call. Payment initiation uses
its own provider idempotency key. `record_payment` then atomically applies the
verified result and confirms only paid orders using `expected_version`. Failures
leave an unconfirmed pending order. This avoids holding a database transaction
open across a network call while preserving recovery.

## Required order operations

- `get_by_public_id(order_public_id)`.
- `list_for_owner(owner)` with no cross-owner results.
- `list_confirmed_for_staff()`; pagination remains a production dependency.
- `record_payment(..., expected_version)` with optimistic concurrency.
- `transition_status(..., expected, target, expected_version)` atomically.
- `cancel(order_public_id, reason, expected_version)` atomically records the
  customer-supplied reason separately from payment/refund state.

Order item and price snapshots are immutable after checkout. Fulfillment status and
payment status remain separate. Production adapters must map database failures to
safe backend errors without exposing SQL or internal keys.

No `DATA_ACCESS.md` or `INTEGRATION.md` existed on any fetched remote branch when
these requirements were written. Reconcile future database documentation through
review rather than changing the database developer's schema.

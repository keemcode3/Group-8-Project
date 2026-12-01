# Proposed shared integration contract

Approval pending from backend and database developers. No merge is authorized by
this document. Database SQL remains database-owned.

Public IDs are opaque UUID/string values; integer primary keys stay private to
PostgreSQL adapters. Money is USD integer cents, bounded to 0..2147483647 including
computed totals. Quantities are 1..99. Raw special instructions are at most 500
characters. Delivery country is US.

Every cart/order has exactly one verified customer or guest-session owner. Identity
comes from trusted middleware, never body IDs. Guest-session, cart-access and
order-access credentials are independent secrets, stored only as digests. A
guest-session token resolves identity; resource tokens authorize their own resource.
No digest is returned in an API payload.

Cart mutations compare expected revision atomically. Every order mutation compares
expected version and increments it, including payment, cancellation, estimate and
fulfillment writes. Stale writes return Conflict without partial effects.

Checkout keys are scoped to owner and accompanied by a canonical request SHA-256
fingerprint. Matching retries return the original order; mismatches conflict.
Checkout transaction locks/validates the source cart ID, expected revision and
owner, checks active state, consistently reads current prices/options/availability,
persists order/item/option snapshots and initial history, and marks the cart checked
out. External payment calls happen after commit. Provider keys derive from stable
order and durable payment-attempt identity, never a bare client key.

Snapshots include item public ID, source menu ID, name, quantity, base unit price,
instructions and selected option public IDs, names and price adjustments. Totals
include option prices. Historical snapshots are immutable.

Fulfillment and payment states are separate. Payment: pending, paid, failed,
refunded. Pickup: pending -> confirmed -> accepted -> preparing -> ready_for_pickup
-> picked_up -> completed. Delivery: pending -> confirmed -> accepted -> preparing
-> out_for_delivery -> delivered -> completed. Only verified paid results confirm
orders. Owner cancellation is allowed from confirmed/accepted to cancelled;
refund handling is separate. Staff authorization is required for fulfillment steps.

Payment attempts must be durably reserved before network calls, use provider
idempotency, persist verified results, deduplicate provider events and recover
unresolved attempts. Order payment state is the atomically applied verified result;
paid state must never regress because an older attempt finishes later.

# PostgreSQL adapter handoff

This is the current adapter implementation checklist. All public IDs are strings;
resolve integer keys privately. The backend revision of begin_checkout below
supersedes the former draft-order signature. No database schema was modified.
Database migration 004 from fetched commit 98725f6 is now incorporated unchanged
in the local integration merge. It has not been executed. Schema reconciliation
remains the database owner's work. See [POSTGRESQL_ADAPTER_SETUP.md](POSTGRESQL_ADAPTER_SETUP.md)
for implementation locations, optional driver dependencies and composition setup.

## Interfaces and operations

| Interface / operation | Parameters | Return | Errors / requirements |
|---|---|---|---|
| MenuRepository.get | item_id: str | MenuItem or None | Missing returns None; authoritative price/currency/availability/options |
| MenuRepository.list | none | list[MenuItem] | IntegrationUnavailable on storage failure |
| MenuRepository.get_customizations | item_public_id: str | frozenset[str] or None | None means missing item; empty set means no options |
| CartRepository.create | cart: Cart, owner: OwnerRef | None | Conflict on duplicate public ID or owner mismatch; exactly one valid customer/guest owner |
| CartRepository.get_by_public_id | cart_public_id: str | Cart or None | Missing returns None |
| CartRepository.save_by_public_id | cart: Cart, expected_revision: int | None | Conflict on missing/stale revision; atomic compare-and-swap; owner immutable; reject checked-out carts; revision increments exactly once |
| OrderRepository.begin_checkout | cart_public_id: str, expected_revision: int, idempotency_key: str, request_fingerprint: str, owner: OwnerRef, build_order: Callable[[Cart, MenuRepository], Order] | CheckoutClaim | Replay before revision/state validation; otherwise lock active source cart, invoke builder with transaction menu view, atomically persist order/key/snapshots/history and consume cart. Conflict on mismatch, wrong owner, stale/missing/consumed cart or duplicate order ID. |
| OrderRepository.get_by_public_id | order_public_id: str | Order or None | Missing returns None |
| OrderRepository.list_for_owner | owner: OwnerRef | list[Order] | Only exact owner matches |
| OrderRepository.list_confirmed_for_staff | none | list[Order] | Exclude pending-payment orders; caller service enforces staff role |
| OrderRepository.record_payment | order_public_id: str, result: PaymentResult, expected_version: int | Order | Conflict on missing/stale version; payment and paid confirmation/history atomic |
| OrderRepository.transition_status | order_public_id: str, expected: OrderStatus, target: OrderStatus, expected_version: int | Order | Conflict on stale version/status; service validates fulfillment transition; append history atomically |
| OrderRepository.cancel | order_public_id: str, reason: str, expected_version: int | Order | Conflict on stale/missing order; persist reason and history atomically; payment state unchanged |
| OrderRepository.status_history | order_public_id: str | list[dict] | Chronological entries with status: str and at: UTC ISO string; absent order returns [] |
| OrderRepository.update_estimate | order_public_id: str, estimated_completion_at: str, expected_version: int | Order | Conflict on stale/missing order; UTC ISO string; increment version atomically |
| PaymentRepository.reserve_attempt | order_public_id: str, attempt_key: str | bool | True only for first atomic reservation; validate order existence in production |
| PaymentRepository.record_result | order_public_id: str, attempt_key: str, result: PaymentResult | None | Conflict if unreserved or different result already stored; exact replay succeeds |
| PaymentRepository.get_result | order_public_id: str, attempt_key: str | PaymentResult or None | None for absent/unresolved attempt |

All adapters map storage failures to IntegrationUnavailable without SQL, credentials,
or stack traces in customer responses. Invalid domain values raise ValueError at
construction; HTTP services translate input errors before invoking persistence.

## Value types and transaction rules

See backend/retrobites/models.py for exact dataclass fields. OwnerRef contains one
OwnerKind and subject resolved by trusted authentication. Cart includes owner,
token digest, items, revision and internal checked_out flag (not an HTTP field). Order includes owner, token digest, immutable
item snapshots, totals, customer/fulfillment snapshots, separate payment and
fulfillment state, estimate, update timestamp, cancellation reason and version.
PaymentResult contains status and provider reference, never card data.

Checkout must commit pending order plus idempotency reservation and snapshots
before any external provider call. Provider idempotency is a separate boundary.
PaymentRepository is the durable attempt contract for the production adapter;
current service orchestration still uses PaymentGateway and atomic
OrderRepository.record_payment. Recovery workers and provider webhook delivery
remain integration work requiring a selected provider.

Estimated completion times originate in FulfillmentService using configured pickup
and delivery minutes. Persist the calculated timestamp; update_estimate supports
subsequent authorized staff adjustments. Production policy values need agreement.

No production PostgreSQL, authentication or payment adapter is supplied here.
In-memory adapters exercise interface semantics only. Shared HTTP schema is
contracts/openapi.json v0.2.0; these persistence additions change no HTTP payload.

## Checkout transaction and concurrency checklist

- Resolve trusted owner subjects through user/session public IDs. Missing or invalid
  subjects must not create placeholder identities. HTTP services authenticate and
  verify the resource token before this repository call; the transaction independently
  checks cart.owner == owner. Never trust body user IDs or return credential digests.
- Scope replay lookup by (owner.kind, owner.subject, idempotency_key). The SHA-256
  fingerprint is canonical JSON of the complete checkout request. If found, compare
  fingerprints, return the stored order with created=False or raise Conflict. Do this
  before rejecting stale/consumed carts or inspecting changed menu data. Authorization
  still applies on every HTTP replay. Preserve consumed carts for authorized retries.
- For a new key, lock the source cart, check exact owner, active state and integer
  expected_revision (bool is invalid). Synchronize all cart writes with this lock.
  Cart saves must reject consumed carts and preserve immutable ownership/token digest.
- Supply build_order with the locked Cart and a MenuRepository whose repeated reads
  see a consistent transaction snapshot of menu items/options/availability/prices.
  The callback performs backend validation, pricing, snapshots and estimates; adapter
  must not reimplement business calculations. Use consistent isolation/locking so
  concurrent catalog updates cannot mix prices with snapshots.
- Persist the returned order with all item/option/customer/fulfillment snapshots,
  initial pending history, owner/key/fingerprint and source cart link; mark cart
  checked out and increment revision once, in the same transaction. Enforce one
  order per source cart even across different keys and adapter instances/processes.
- Recheck an owner-key replay after waiting on locks/unique conflicts: simultaneous
  identical requests return the winning order, while changed fingerprints conflict.
  Use database locks/unique constraints, not a process-local mutex. Deadlocks and
  serialization conflicts require bounded whole-transaction retries, never partial
  writes. Callback may run again on rollback; only committed order identity escapes.
- Callback validation errors, inserts, snapshots, history and cart-consumption
  failures roll back the entire unit, including key reservation. No gateway/network
  calls occur in this transaction. New CheckoutClaim has created=True; replays False.
- Payment calls happen after commit with checkout:{order.id}:initial. Retry uses
  retry:{order.id}:{client-key}; provider and mock adapters scope attempts to order.
  Matching concurrent verified results may converge after version Conflict only when
  persisted reference AND payment status match. Do not hide unrelated stale writes.

## Other methods: transaction, ownership and error checklist

- Menu get/list must materialize Money and complete Customization names, public IDs,
  adjustments and availability; get_customizations returns selectable IDs only.
  Missing item returns None; existing item with no selections returns empty frozenset.
- Cart create persists owner and independent resource digest plus initial revision
  atomically. Save replaces children/options and increments revision in one atomic
  compare-and-swap; missing/stale/consumed cart or owner mismatch raises Conflict.
- Order lookup returns full immutable snapshots and current version. Owner listing
  filters exact kind/subject. Staff queue excludes pending-payment orders; services
  enforce staff role before listing or transitions. Repository lookup is internal,
  not an unauthenticated HTTP endpoint. Cancellation and estimate writes likewise
  require service-level authorization.
- Every order write compares expected_version and increments once. Status writes
  compare expected status and append history atomically. Payment write updates paid
  confirmation/history atomically, must not regress a paid result or reset advanced
  fulfillment from an older attempt. Reject stale writes with Conflict, no effects.
- status_history is chronological, with status and UTC at; missing returns [].
  update_estimate persists UTC estimated completion time. cancel persists reason,
  leaves payment state unchanged, and atomically appends history.
- Payment reserve_attempt must enforce order existence and unique(order, attempt_key)
  atomically; False means already reserved, not permission to initiate another call.
  record_result requires reservation, exact replay succeeds, changed replay conflicts.
  get_result returns None for absent/unresolved attempts. Reserve/result transactions
  never span provider calls. Recovery policy for unresolved reservations is required.
- Storage/connectivity errors map to IntegrationUnavailable without SQL, connection
  strings, tokens or stack traces. Missing read returns None/[] as listed; missing
  write target and optimistic conflicts raise Conflict. Domain validation failures
  propagate without partial effects. Use parameterized SQL and least privilege.

## Completeness boundaries and acceptance checklist

The synchronous menu/cart/order service interfaces now carry enough information
for transactional cart checkout. PaymentRepository describes durable attempts but
is **not yet wired into service orchestration**. These ports are not a complete
provider-event/recovery system: no event ingestion/deduplication, unresolved-attempt
listing, verified event application or recovery-claim interface exists. Backend and
payment owners must agree those operations and provider verification rules before
adapter implementation; do not invent them as database-only APIs.

Database owner must reconcile expanded states, order versions, independent resource
credentials, source public-ID snapshots, non-null fingerprints, owner-scoped keys
and durable attempt identity with approved migrations. Existing option snapshot row
IDs are not substitutes for source customization IDs. No SQL changes are authorized
by this checklist. Production composition must read environment variables and fail
closed on absent/unreachable PostgreSQL; no in-memory fallback.

Adapter acceptance requires an isolated synthetic database and multi-connection
checks of all method rows above, same/different-key concurrent checkout, cart write
races, catalog read consistency, write-failure rollback at each checkout step,
optimistic versions, unauthorized access, payment replay, history/snapshot round-trip
and persistence after rebuilding the application. Mock tests are a reusable semantic
reference, not evidence of PostgreSQL locks, rollback, restart or durability.

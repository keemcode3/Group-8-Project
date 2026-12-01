# PostgreSQL adapter handoff

The requested origin/feature/database-phase3 ref was unavailable during review.
Its schema and database documentation therefore remain unverified. This contract
requires no schema changes; reconcile it with the database developer before adapter
implementation. All public IDs are strings (UUIDs for backend-created resources).
Resolve internal integer keys privately. Never accept owner IDs from HTTP bodies.

## Interfaces and operations

| Interface / operation | Parameters | Return | Errors / requirements |
|---|---|---|---|
| MenuRepository.get | item_id: str | MenuItem or None | Missing returns None; authoritative price/currency/availability/options |
| MenuRepository.list | none | list[MenuItem] | IntegrationUnavailable on storage failure |
| MenuRepository.get_customizations | item_public_id: str | frozenset[str] or None | None means missing item; empty set means no options |
| CartRepository.create | cart: Cart, owner: OwnerRef | None | Conflict on duplicate public ID or owner mismatch; exactly one valid customer/guest owner |
| CartRepository.get_by_public_id | cart_public_id: str | Cart or None | Missing returns None |
| CartRepository.save_by_public_id | cart: Cart, expected_revision: int | None | Conflict on missing/stale revision; atomic compare-and-swap; owner immutable |
| OrderRepository.begin_checkout | order: Order, idempotency_key: str, request_fingerprint: str, owner: OwnerRef | CheckoutClaim | One transaction inserts order, snapshots and owner-scoped key; matching replay returns original with created=False; different fingerprint raises Conflict |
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
token digest, items and revision. Order includes owner, token digest, immutable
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

# Breaking change register

## Pending review: trusted cart ownership and expanded order states

Cart creation and cart-bound operations now require a trusted authenticated
customer or secure guest session in addition to the existing cart capability.
Request bodies cannot select an owner. Frontend consumers that create anonymous
carts without session middleware must add `X-Guest-Session` or a verified customer
bearer credential. This intentional security correction requires affected
frontend/auth review before merge.

The order-state enum adds `accepted`, `picked_up`, and `delivered` for the approved
pickup and delivery state machines. Existing values were not removed. Order item
responses now use immutable item/price snapshots instead of the cart-item schema.
New additive operations provide owned order history and idempotent payment retry.
Contract version is `0.2.0`; no changes are merged or deployed.

No established application API existed at the initial analysis. Version 0.1.0
is a proposed baseline; every operation remains proposed until supported by code.

For each later incompatible or conservatively flagged change, record:

- Affected operation IDs and old/new request, response, status or auth behavior.
- Root cause, frontend/backend/configuration/database-interface owner, severity,
  and why a compatible integration fix is insufficient.
- Consumer migration, rollout order, tests and rollback plan.
- Affected frontend/backend developers' approval references from PR reviews.

The checker flags any changes to existing operation signatures or shared
components, security or base URLs. Its conservative output is a review gate,
not a complete semantic compatibility proof. Documentation-only operation edits
and new standalone routes do not change existing signatures. Baseline/shared
schema evolution may need a scoped detector refinement reviewed by the affected
developers. Do not delete the baseline or weaken checks silently to obtain green CI.

## Backend persistence interface revision ? checkout remediation

OrderRepository.begin_checkout now takes source cart public ID, expected revision,
owner-scoped key/fingerprint, trusted owner and a transaction-local order builder,
rather than a precomputed Order. InMemoryOrderRepository now requires the shared
cart and menu repositories. This is an internal adapter signature change; HTTP
OpenAPI and SQL are unchanged. Database implementers must adopt the new signature
and transaction rules in docs/backend/PERSISTENCE_HANDOFF.md. Backend/database
review of this interface is required before merge; no approval is claimed here.
# Neon menu Phase 1 contract extension

MenuItem now permits optional `category` (public id/name) and `customizations`
(public id/name, integer priceAdjustment with currency, availability). Existing
required fields and route signatures are unchanged. The provider emits
customizations on all items and category when present. Strict consumers of the
previous additionalProperties:false schema must update their schema. This shared
schema change is subject to the conservative CI gate and affected developers'
PR review before merge; approval is not claimed. No database schema changed.

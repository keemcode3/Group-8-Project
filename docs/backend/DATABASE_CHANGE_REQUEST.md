# Database change request — approval required

No SQL is modified. Reconcile database commit c18c4f1 with the proposed shared
integration contract before implementing a migration.

| Required change | Reason / owner |
|---|---|
| Add order version with atomic compare/increment | All order mutation ports use expected_version; database owner |
| Persist distinct cart and order token digests | Guest-session hash cannot substitute for either resource credential; database/auth owners |
| Expand order and history states with accepted, picked_up, delivered | Backend fulfillment graph; database owner after joint approval |
| Enforce exactly one order owner | Match cart and trusted backend ownership; database owner |
| Owner-scoped unique checkout key and non-null fingerprint | Match backend replay scope; database owner |
| Persist immutable order instructions and option public IDs | Historical API round-trip; database owner |
| Durable payment attempt ID/key, provider, result and recovery state | Reservation before provider calls; unique(order_id, attempt_key); shared |
| Payment event fingerprint and unique(provider,event_reference) | Existing event table supports foundation; adapter must reject conflicting replay; shared |
| Preserve menu source public IDs on historical deletion | Current nullable menu FK loses API source ID; database owner |
| Define customer/session subject resolution | No arbitrary request-body IDs; auth/database owners |
| Preserve cancellation reason and trusted audit actor | Existing history note may support reason; typed adapter mapping required; shared |

Checkout transaction must receive source cart public ID, expected cart revision,
verified owner, client key and fingerprint. Lock active cart, claim key, read
authoritative menu/options consistently, validate and calculate totals, persist
complete immutable snapshots, initial history/payment attempt, and consume cart in
one commit. Existing replay must be checked before rejecting a consumed cart.
Network calls occur after commit. Provider keys derive from order/attempt identity.
All payment/status/estimate/cancellation writes compare order version and append
history where appropriate. Retry serialization failures safely; translate database
errors without exposing SQL. Existing ownership/queue/history indexes should be
retained and new key indexes reviewed with actual query plans.

Current backend still needs the checkout unit-of-work implementation and durable
payment orchestration integration. This document does not claim those are done.

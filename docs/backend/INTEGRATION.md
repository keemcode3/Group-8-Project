# Backend integration requirements

## Production composition

`create_app` requires explicit implementations of `Authenticator`,
`MenuRepository`, `CartRepository`, `OrderRepository`, and `PaymentGateway`, plus
pricing, operations, and security configuration. It never silently selects the
in-memory repositories or mock payment gateway.

The authentication adapter must derive `AuthContext` from verified middleware:

- authenticated customers use a verified bearer credential;
- guests use a cryptographically random, server-managed `X-Guest-Session`;
- staff routes require a verified `staff` role.

Request bodies cannot choose customer, guest, or staff identities. Cart operations
also require `X-Cart-Token`. Guest order access may use the matching guest session
or `X-Order-Token`; customer history and order access use trusted identity. Public
resource IDs are UUID strings and remain separate from database integer keys.

## Payment boundary

The provider adapter receives a server-side order snapshot and an idempotency key.
It must never accept or persist raw card numbers or security codes through these
interfaces. `MockPaymentGateway` is deterministic test infrastructure only. A real
provider, signed webhook payload, replay protection, refund rules, and sandbox E2E
tests remain unimplemented and require review after provider selection.

## Business-policy dependencies

Production values are still required for tax, delivery fee/area, discounts,
currency, preparation estimates, cancellation/refund rules, operating hours, and
notification behavior. Configuration points exist; no restaurant policy is
invented by the backend.

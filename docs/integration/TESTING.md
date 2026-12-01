# Testing

Python 3.12 is tooling only, not a chosen application backend. No application
framework exists. The local structural checker and toolkit tests use the standard
library. Complete OpenAPI validation requires the listed development dependency.

```text
python -m pip install -r tools/integration/requirements.txt
python -m openapi_spec_validator contracts/openapi.json
python -m unittest discover -s tests/backend -v
python -m unittest discover -s tests/integration_agent -v
python tools/integration/check.py
python tools/integration/check.py --base BASE_COMMIT_SHA
```

Run from the repository root. The last command needs local Git history. CI checks
out full history. Missing/unreadable comparison refs fail rather than silently
omitting breaking-change detection. Initial branch pushes with no predecessor get
a full review without comparison. Generated reports are ignored by Git and
published as CI artifacts; check step outcomes for actual validation/test results.

## Current verification levels

- **Backend unit/mocked integration tests:** cover cart ownership/mutation,
  authoritative pricing, validation, pickup/delivery checkout, snapshots,
  idempotency, mock payment success/failure/retry, customer/order access, staff
  authorization and fulfillment-specific transitions. Mocked WSGI tests exercise
  route composition. They do not prove PostgreSQL, authentication, payment-provider
  or deployed HTTP integration.
- **Toolkit tests:** contract structure, references, metadata, path parameters,
  schema mismatch detection, money types, payloads, bindings, literal URL/method
  detection, changed-operation mapping and conservative breaking-change checks.
- **Mocked HTTP contract test:** synthetic provider on loopback with ephemeral
  port checks HTTP transport and success/auth-error response schemas. It has no
  database, real authentication, payment or restaurant business logic.
- **Complete OpenAPI validation:** third-party validator runs in CI; a structural
  checker alone is not a standards-complete OpenAPI validator.
- **Real application integration/E2E:** unavailable until team code exists. Do not
  list mocked tests as evidence that checkout, auth or persistence works.

The fixture validator supports local refs, type, enum, required/properties,
additionalProperties, items, oneOf, numeric bounds, string length and array size.
Unsupported validation keywords fail closed. Extend it with tests or adopt the
team's complete runtime JSON Schema validator when more schema features arrive.

## Reusable application test matrix (pending implementation)

| Area | Required runtime checks | Dependencies/owner |
|---|---|---|
| Availability | Every implemented route reachable; correct method and not-found response | Backend routes |
| Consumer/provider | Actual requests and success/error responses validate against OpenAPI | Frontend client and backend adapter |
| Validation | Missing fields, wrong types, unavailable items, invalid quantities/options | Backend rules; mocked menu adapter |
| Checkout | Valid order, authoritative price, changed-price handling, rollback/recovery | Backend; mocked database/payment ports |
| Invalid orders | Reject bad/stale carts and invalid fulfillment without placing order | Backend |
| Payments | Decline, timeout, pending, signed notification, invalid signature, replay | Provider sandbox or mock only |
| Fulfillment | Pickup and delivery happy/failure cases, hours, boundaries, fees | Approved business rules and address data |
| Authentication | Missing/expired/wrong cart/order/staff credential | Agreed auth implementation |
| Authorization | Another customer's cart/order denied; customer cannot use staff routes | Backend object ownership and roles |
| Status | Every allowed transition; forbidden transition; concurrent stale update | Backend state rules and persistence interface |
| Duplicate prevention | Parallel same-key checkouts and duplicate webhook deliveries create one effect | Atomic database interface and backend |
| Configuration | API base URLs, CORS preflight/origin/credentials policy, imports/dependencies | Frontend/backend configuration |
| E2E | Complete UI order through persisted confirmation/tracking in isolated test environment | All team layers ready |

Use invented customers and in-memory/mock persistence until the database developer
supplies a test adapter. Never invoke production payments. Sandbox integration
tests, when added, must be explicitly isolated from untrusted PR workflows and
clearly labeled separately from mock tests.

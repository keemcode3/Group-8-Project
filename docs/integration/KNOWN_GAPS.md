# Known gaps and pending dependencies

| Severity | Layer/owner | Evidence / gap | Next action |
|---|---|---|---|
| Medium | Project/team | Phase 1 uses dependency-free Python WSGI; the deployment/runtime stack is not yet selected | Agree production server and deployment composition without rewriting domain services |
| High | Backend | 7 Phase 1 operations are partial; checkout, payment, fulfillment and order processing remain proposed | Continue approved later phases and retain truthful operation status |
| High | Frontend | No API client or connected user flow | Supply consumers and bind operations |
| High | Database interface | Menu/cart ports exist but production adapters, atomicity and idempotency guarantees do not | Database owner implements the ports and agrees concurrency guarantees |
| High | Backend/frontend | Opaque cart capability is implemented; staff/order auth and browser transport policy remain undecided | Review credential contracts and implement/test remaining protection |
| High | Backend | Payment provider/signature format not selected | Replace generic proposal through reviewed contract change, add sandbox/mock adapter |
| High | Backend/product | Pricing, tax, fees, delivery area, hours, cancellation/refunds and transition rules undecided | Obtain team business decisions before runtime implementation |
| Medium | Integration | Static scanner only recognizes a small set of literal JS patterns | Add stack-specific adapters and runtime tests when framework is known |
| Medium | Integration | Mocked WSGI coverage exists but no deployed runtime/end-to-end validation | Follow TESTING.md matrix as other layers arrive |
| Low | Tooling | Direct validator dependency pinned, transitives not locked | Lock tooling environment once project dependency policy is agreed |
| Medium | Owner | Required checks and developer review policies are external settings | Enable Actions and protect default branch with review/status requirements |

No current evidence supports a Critical finding. These are missing capabilities
and decisions, not confirmed vulnerabilities in implemented application code.
# Phase 1 backend dependencies

- **High — database owner:** production `MenuRepository` and `CartRepository`
  adapters do not exist. The in-memory adapters are isolated test/development
  doubles and must not be selected in production.
- **High — product/backend owner:** tax rate, delivery fee, discount policy and
  currency configuration require approval. Defaults are zero rather than invented
  restaurant rules.
- **High — frontend owner:** no consumer exists for the cart, quote, or validation
  endpoints, and no deployed API base URL or CORS policy has been agreed.
- **Medium — backend/infrastructure owner:** production WSGI server, environment
  configuration, observability and deployment composition remain pending.
- **Medium — affected developers:** the opaque `X-Cart-Token` capability is now a
  concrete Phase 1 mechanism, but its browser storage/transport policy requires
  frontend and security review before production use.

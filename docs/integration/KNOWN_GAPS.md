# Known gaps and pending dependencies

The current class-project MVP is documented in [MVP_GUIDE.md](MVP_GUIDE.md) and
[MVP_REPORT.md](MVP_REPORT.md). PostgreSQL menu/cart/checkout/confirmation adapters
and a simulated payment flow now exist. The historical production gap list below
does not define college-project acceptance: real payments, advanced auth and
production infrastructure are explicitly out of scope. The user confirmed successful
manual Neon end-to-end verification; backend MVP development is complete. Frontend
UI wiring remains with the frontend developer using MVP_GUIDE.md.

| Severity | Layer/owner | Evidence / gap | Next action |
|---|---|---|---|
| Medium | Project/team | Dependency-free Python WSGI is implemented; the deployment/runtime stack is not selected | Agree production server and deployment composition without rewriting domain services |
| High | Backend/integration | 19 operations are partial; the provider webhook remains proposed | Supply production adapters and verify real integrations before any implemented claim |
| High | Frontend | No API client or connected user flow | Supply consumers and bind operations |
| High | Database interface | Menu/cart/order ports exist but no PostgreSQL adapter has been supplied | Implement `docs/backend/DATA_ACCESS.md` against database-owned schema and verify transactions |
| High | Authentication | Trusted identity and role ports exist only as test doubles | Supply customer/guest/staff authentication adapter and review browser credential transport |
| High | Backend | Payment provider/signature format not selected | Replace generic proposal through reviewed contract change, add sandbox/mock adapter |
| High | Backend/product | Pricing, tax, fees, delivery area, hours, cancellation/refunds and transition rules undecided | Obtain team business decisions before runtime implementation |
| Medium | Integration | Static scanner only recognizes a small set of literal JS patterns | Add stack-specific adapters and runtime tests when framework is known |
| Medium | Integration | Mocked WSGI coverage exists but no deployed runtime/end-to-end validation | Follow TESTING.md matrix as other layers arrive |
| Low | Tooling | Direct validator dependency pinned, transitives not locked | Lock tooling environment once project dependency policy is agreed |
| Medium | Owner | Required checks and developer review policies are external settings | Enable Actions and protect default branch with review/status requirements |

No current evidence supports a Critical finding. These are missing capabilities
and decisions, not confirmed vulnerabilities in implemented application code.
# Backend production dependencies

- **High — database owner:** production `MenuRepository`, `CartRepository`, and `OrderRepository`
  adapters do not exist. The in-memory adapters are isolated test/development
  doubles and must not be selected in production.
- **High — product/backend owner:** tax rate, delivery fee, discount policy and
  currency configuration require approval. Defaults are zero rather than invented
  restaurant rules.
- **High — frontend owner:** no consumer exists for ordering endpoints
  endpoints, and no deployed API base URL or CORS policy has been agreed.
- **Medium — backend/infrastructure owner:** production WSGI server, environment
  configuration, observability and deployment composition remain pending.
- **Medium — affected developers:** cart/order tokens and trusted guest sessions
  now have concrete backend contracts, but their browser storage/transport requires
  frontend and security review before production use.

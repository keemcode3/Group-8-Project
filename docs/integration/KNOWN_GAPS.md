# Known gaps and pending dependencies

| Severity | Layer/owner | Evidence / gap | Next action |
|---|---|---|---|
| High | Project/team | GitHub repository initially empty; no application stack | Team contributes existing or selected frontend/backend structure |
| High | Backend | All 18 operations proposed; no callable routes | Implement approved business logic and route adapters |
| High | Frontend | No API client or connected user flow | Supply consumers and bind operations |
| High | Database interface | No persistence or menu-data interfaces | Database owner agrees read/write, atomicity and idempotency guarantees |
| High | Backend/frontend | Auth, roles and order/cart ownership undecided | Review proposed credential contracts; implement and test real protection |
| High | Backend | Payment provider/signature format not selected | Replace generic proposal through reviewed contract change, add sandbox/mock adapter |
| High | Backend/product | Pricing, tax, fees, delivery area, hours, cancellation/refunds and transition rules undecided | Obtain team business decisions before runtime implementation |
| Medium | Integration | Static scanner only recognizes a small set of literal JS patterns | Add stack-specific adapters and runtime tests when framework is known |
| Medium | Integration | No real runtime/end-to-end validation | Follow TESTING.md matrix as code arrives |
| Medium | Configuration | Full OAS validator not installed in initial restricted environment | Run pinned validator in CI; record actual result |
| Low | Tooling | Direct validator dependency pinned, transitives not locked | Lock tooling environment once project dependency policy is agreed |
| Medium | Owner | Required checks and developer review policies are external settings | Enable Actions and protect default branch with review/status requirements |

No current evidence supports a Critical finding. These are missing capabilities
and decisions, not confirmed vulnerabilities in implemented application code.

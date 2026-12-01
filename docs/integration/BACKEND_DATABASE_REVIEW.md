# Backend/database integration review — 2026-12-01

Merge readiness: **blocked**. The available code cannot be composed into a
PostgreSQL-backed application. No production persistence claim is supported.

## Evidence and assessment scope

Reviewed local `integration/backend-database` at `66e0e6a`, backend remediation
`ad297ce`, and fetched database remediation `98725f6`. Fetch succeeded. There is
no remote integration/backend-database ref; the local merge includes database
`c18c4f1`, not its newer remediation. No branch was merged, pushed, or reset.

Analyzed AGENTS.md, repository integration skill, integration README/TESTING/REPAIR,
contracts/openapi.json and integration-map.json, backend app/config/controllers,
models/ports/services/adapters, backend tests and persistence/shared-contract/change
request documents, database schema/seeds/verification SQL and data-access/integration
documents. Reviewed migration 004 directly from fetched commit 98725f6; it is not
in the working tree and was not applied. Neither fetched developer branch contains
a PostgreSQL adapter. Reviewed all 20 HTTP operations: menu list/availability,
cart create/get/add/update/remove, quote, order/fulfillment validation, checkout,
history, payment get/retry/webhook, confirmation/tracking/cancel, staff list/status.

Previous score: **46/100 (user-supplied)**. Updated comparable score:
**not calculable**. The original assessment, weights, and high-priority issue list
are absent from the repository and fetched developer branches. No invented rubric
or replacement numeric score is presented. Supply that assessment to recalculate
using identical criteria; findings below independently establish blocking gaps.

## Resolved or partially resolved concerns

- Backend now supplies trusted OwnerRef on cart creation; rejects body-selected
  ownership; uses public string IDs and separate resource token digests.
- Backend models include integer USD money, option price/name snapshots, order
  versions, estimates, expanded pickup/delivery states, and owner-scoped checkout
  keys in the in-memory double. These are not durable persistence evidence.
- Fetched migration 004 adds user/session public IDs, separate resource credential
  tables, order_version, exactly-one order owner, owner-scoped idempotency indexes,
  order instructions, and payment/event public IDs. These are reviewed SQL changes,
  not verified runtime resolutions, and are not integrated into the local branch.

## Remaining findings

| Severity | Root owner | Evidence and required action |
|---|---|---|
| Critical | Database / integration | No PostgreSQL MenuRepository, CartRepository, OrderRepository or PaymentRepository exists. Supply the database-owned implementation before integration can bind it. |
| Critical | Backend | begin_checkout receives no source cart ID or expected cart revision; Order has neither. It cannot atomically lock/validate/consume the source cart through this interface. Validation, pricing and repeated snapshot reads occur outside a database transaction. Define the backend unit-of-work input and matching adapter interface. |
| High | Backend | Reproduced: one cart checked out with two different keys produces two distinct orders in the current mock composition. Cart consumption is absent. Require an atomic one-order-per-cart boundary and retries checked before consumed-cart rejection. |
| High | Backend / payment | Reproduced: two different guest owners using the same client key receive the same payment reference; MockPaymentGateway is called only once for two distinct orders. Checkout provider key is checkout:{client-key}, unlike owner-scoped order reservation. Use stable order/attempt identity and durable attempt reservation before provider calls. |
| High | Backend / integration | create_app takes explicit ports, but no production composition or environment database configuration exists. Environment-variable names are documentation only. No observed production entry point silently selects in-memory storage; equally, nothing proves a deployed application uses PostgreSQL. Bind the actual adapter and fail startup on missing/invalid DB config; never add an in-memory fallback. |
| High | Database | Local schema lacks order versions and resource credentials. Even fetched 004 leaves status CHECKs in orders/history excluding accepted, picked_up and delivered; leaves request_fingerprint nullable; no unique(order_id, attempt_key) durable reservation. Database developer must propose reviewed migrations. |
| High | Database / backend | Option public_id added by 004 identifies the order-option row, not the source menu option; nullable source FK can lose source identity. Item source ID also disappears after source deletion. Preserve immutable source public IDs and verify total/line semantics including option adjustments. |
| High | Backend / payment | PaymentRepository exists only as a test double and is not wired into checkout/retry. No webhook route, verified event ingestion, durable dedup/recovery or stale-attempt non-regression implementation exists. Unique SQL event keys alone do not prove safe processing. |
| Medium | Backend / frontend | MenuController omits customization catalog/prices; get_customizations returns IDs only. Frontend cannot discover priced choices through the current public menu response. Owners must agree on an additive contract proposal before implementing it. |
| High | Backend / security | Only test authentication exists. Trusted session/customer/staff resolution, credential lifecycle, expiry/revocation and database role enforcement remain unverified. Credential owner shape in SQL does not enforce equality with the referenced resource owner; adapter must enforce it. |
| Medium | Integration / documentation | Database docs describe older ports/statuses; shared integration contract remains proposed. Reconcile owner approvals and refresh handoff/source bindings once actual adapter files exist. |

No shared API contract, schema, business rule or persistence implementation was
changed. Missing functionality requires the designated owners; inventing a new
adapter would exceed the repository's integration ownership. Integration changes
in this review are this evidence report and generated static checker artifacts.

## Executed verification

| Check | Result | Limit |
|---|---|---|
| python -m unittest discover -s tests/backend -v | 31 passed | In-memory repositories and mock payments only |
| python -m unittest discover -s tests/integration_agent -v | 26 passed | Toolkit plus synthetic loopback HTTP |
| python tools/integration/check.py | Exit 0; 20 operations, 76 findings, 0 static blocking violations | Does not validate runtime compatibility |
| Checker with --output docs/integration/generated/backend-database | Exit 0 | JSON/Markdown evidence generated |
| python -m openapi_spec_validator contracts/openapi.json | Not executed successfully: module missing | Full standards validation remains pending |
| Install pinned validator requirements into .tmp/integration-deps | Unavailable: this Python has no pip | No dependency installed |
| TCP probe 127.0.0.1:5432, 2-second timeout | No reachable listener (connect_ex 10035) | Not an authenticated database connectivity test |
| Different checkout keys for same synthetic cart | Required invariant failed: two orders | Ad hoc reproduction against current test composition |
| Same client checkout key for two synthetic guest owners | Required invariant failed: shared payment reference, one gateway call | Mock-only reproduction; no real charge |

There were zero failures in the existing 57-test suite; the two additional
invariant probes above exposed defects outside its coverage.

## Required runtime matrix

| Requested behavior | Available evidence | PostgreSQL result |
|---|---|---|
| Database connectivity | Local TCP probe failed; no RETROBITES/PG connection variables present | Not executed against authenticated isolated DB |
| Menu retrieval | Mock menu/HTTP tests passed | Not executed |
| Customization retrieval and pricing | Selection validation exists; catalog response missing; charged customization pricing not established by current suite | Not executed |
| Registered and guest cart creation | Trusted owner/service and guest HTTP tests pass; registered PostgreSQL flow unverified | Not executed |
| Cart ownership; insertion/update/removal | Mock tests passed | Not executed |
| Optimistic cart revisions | Compare-and-swap implementation inspected; stale checkout validation tested; concurrent database write unverified | Not executed |
| Checkout validation | Mock tests passed | Not executed |
| Atomic order creation / duplicate prevention | Same-key mock replay passed; different-key same-cart probe failed | Not executed |
| Order/customization snapshots | Basic item/instructions snapshot mock test passed; durable option round-trip unverified | Not executed |
| Mock payment processing | Success/failure/retry tests passed; cross-owner key probe failed | Not executed with DB |
| Payment event deduplication | No runtime event ingestion implementation | Not executed |
| Order status transitions | Mock pickup/delivery and staff tests passed; schema state mismatch remains | Not executed |
| Optimistic order versions | Version checks inspected in double; PostgreSQL conflict behavior unverified | Not executed |
| Staff authorization | Mock role denial and authorized transitions passed | Not executed with real auth/DB |
| Pickup/delivery | Mock fulfillment/state tests passed | Not executed |
| Application restart persistence | No persistent adapter | Not executed |
| Transaction rollback | SQL verification script inspected, not run | Not executed |
| Concurrent checkout requests | No database adapter or isolated DB | Not executed |

## Dependencies and next action

Database owner: provide adapter commit, approved remediation migration, supported
driver/dependency configuration, least-privileged isolated database connection and
executed migration evidence. Backend owner: checkout transaction interface,
order/attempt-scoped provider keys, durable orchestration/recovery, event handling,
trusted authentication and approved transition alignment. Integration can then wire
those existing implementations through environment configuration, add actual
source bindings, and run PostgreSQL rollback/concurrency/restart tests.

Frontend owner: no consumer exists; agree customization discovery, guest/session
and resource headers, staff credentials, revision/version conflicts, checkout replay
and API base URL/CORS policy. API payload changes require affected-owner review.

Security concerns remain authentication, resource credential lifecycle, cross-owner
payment key collisions, stale payment updates, safe error mapping/parameterized
SQL and least-privileged database access. SQL/runtime security is unverified without
an adapter. All executed inputs were synthetic and payments mocked. No schema was
applied and no customer information or real payment endpoint was used.

This branch is **not ready to merge or for frontend end-to-end integration**.
Review can continue when the missing adapter/combined commit and original score
rubric are available. The user's requested fully functional persisted backend has
not been achieved by the supplied branch.


## Backend blocker remediation follow-up

The earlier sections preserve the original review. This follow-up supersedes its
checkout and mock-reference findings for backend code only; database behavior is
still unverified. Work remains on integration/backend-database, with no merge/push.

Fixed: one checkout per source cart, owner-scoped exact request replay, changed
request rejection, different-key rejection after checkout, atomic cart revision
check/consumption and order insertion in the test persistence implementation.
The port now supplies source cart/revision and a transaction-local builder so the
PostgreSQL adapter can implement these guarantees across processes. Menu validation,
pricing and snapshots run through the builder's consistent menu view. Matching
replays bypass consumed-state/current-menu validation. Cart writes reject consumed
carts. Concurrent identical payments converge only on the exact persisted result.

Fixed: checkout provider keys include order identity and initial attempt identity;
mock gateway references hash the (order ID, attempt key) tuple and its attempt
lookup is protected by a lock. References are stable across gateway recreation,
distinct across orders and attempts, and independent of call order. This does not
make the mock gateway a durable production payment system.

New regression coverage: consumed cart/different keys and mutation rejection,
replay after catalog changes, two-thread same/different-key checkout, failed builder
rollback/retry, stale revision/wrong owner denial, two registered customers using
the same client key, and stable/distinct mock references. Existing changed-payload
replay and identical replay tests also pass. The rollback test demonstrates callback
failure isolation in the test double, not SQL rollback.

Validation: 39 backend tests (31 existing + 8 new) passed; 26 toolkit tests passed;
65 total, zero failed. Standard checker regenerated: 20 reviewed operations,
76 findings, zero static blocking issues. git diff --check passed. Complete OpenAPI
validator could not execute because openapi_spec_validator is not installed.
PostgreSQL adapter/runtime, multi-connection rollback/concurrency, restart persistence,
provider event processing and real authentication tests were not executed.

Changed files: backend/retrobites/models.py, ports.py, services/orders.py,
adapters/in_memory.py; tests/backend/test_order_processing.py and test_phase1.py;
contracts/integration-map.json (source bindings only); docs/backend/PERSISTENCE_HANDOFF.md;
docs/integration/BREAKING_CHANGES.md; this report. No SQL or shared HTTP schema changed.
The handoff lists every existing repository method, parameters, return/error semantics,
transaction/concurrency/ownership requirements and outstanding interface gaps.

### Compatibility rubric retained

These are conservative engineering assessment points, not a percentage of mocked
checks passing. The supplied category weights are retained exactly. No credit is
given for PostgreSQL execution without evidence. Historical 3/5 database evidence
could not be reproduced here and is not carried forward as verified evidence.

| Category | Previous | Updated | Reason |
|---|---:|---:|---|
| IDs, ownership, carts | 12/20 | 12/20 | Typed ownership/revision support; production identity and adapter remain missing |
| Menu, customization, pricing | 8/20 | 8/20 | Transaction menu view specified; public discovery and durable mapping unresolved |
| Checkout, orders, snapshots | 9/25 | 12/25 | Source-cart transaction interface and backend dedup defects fixed; SQL durability/snapshot round-trip absent |
| Payments and reliability | 6/15 | 7/15 | Order/attempt identity collision fixed; durable attempts, recovery/events remain absent |
| Fulfillment, staff, history | 8/15 | 8/15 | No new persisted/authenticated evidence; state mismatch remains |
| Executed database integration evidence | 3/5 | 0/5 | No authenticated PostgreSQL run evidenced in this session |
| Total | 46/100 | 47/100 | Backend implementation progress; no production readiness claim |

Remaining High/Critical blockers and owners: database-owned PostgreSQL adapter and
schema reconciliation; integration-owned environment composition once that adapter
exists; backend/payment-owned durable reservation/orchestration/recovery/event APIs;
backend-owned production authentication and credential lifecycle. Menu customization
HTTP discovery requires frontend/backend/API owner agreement. SQL and HTTP contract
changes must be proposed/reviewed by their owners, not inferred from this repair.

The synchronous checkout interface is now implementable, but the entire payment
and recovery interface set is not complete. The handoff explicitly identifies those
missing decisions rather than claiming all production interfaces are ready.
Merge readiness remains blocked on these dependencies and actual database evidence.


## Collaborative adapter branch preparation

Fetched origin and inspected origin/feature/database-phase3 at full commit
98725f63647bc88246c2852dcf6d92ab397ea8e7. Ran git merge --no-commit --no-ff on
integration/backend-database. Git reported a clean merge and stopped before commit;
there are no unmerged index entries. All seven incoming database files match that
remote branch exactly, including sql/004_backend_integration_remediation.sql.
Existing uncommitted backend fixes, tests and this report remain preserved. Main
was not checked out or changed. Commit and push await the user's requested approval.

Reviewed incoming files: database README, ERD, DATA_ACCESS and INTEGRATION guides,
003 seeds, new 004 remediation migration and 900 verification queries. No incoming
backend or shared HTTP contract edits were present. SQL was incorporated unchanged,
not executed. Textual merge compatibility is not schema/business compatibility.

Added docs/backend/POSTGRESQL_ADAPTER_SETUP.md, backend/requirements-postgres.txt
and empty backend/.env.example. Updated backend README and persistence handoff to
link setup and reflect migration availability. Added local .env ignore rules while
retaining the empty template. Optional driver specification is Psycopg 3 binary
extra (>=3.3,<4); it is a development constraint, not a tested deployment lock.
No driver, pool, production bootstrap or adapter is claimed installed/implemented.
Reserved locations: adapters/postgresql.py (or package), retrobites/bootstrap.py,
and tests/postgresql/. The setup guide documents environment URL/separate-fields
precedence, stable token secret, fail-closed startup, shared transaction composition,
trusted auth and explicit mock-only development payments.

Verification after local merge: 39 backend tests and 26 contract/toolkit tests passed
(65 total), zero failures. Checker regenerated with 20 operations, 76 findings,
zero static blocking violations. Both staged and unstaged diff whitespace checks
passed. git diff origin/feature/database-phase3 -- database is empty, and git
ls-files -u is empty. Verified local .env is ignored and .env.example is not.
Complete OpenAPI validator remains unavailable (missing openapi_spec_validator).
No database connectivity, migrations, SQL rollback/concurrency or restart tests were
executed; no real payments/customer data used. Runtime readiness remains blocked.

Unresolved disagreements (owners): High database/backend status checks omit accepted,
picked_up/delivered; High database/backend nullable checkout fingerprint, missing
durable attempt keys and source public-ID snapshots; High auth/backend/database
credential-to-resource ownership/lifecycle enforcement. Medium database documentation:
900 describes itself as read-only and omits 004 in its header although it performs
write probes and references 004 tables. The setup guide records these without
rewriting the database developer's work. Frontend customization discovery and real
authentication/payment orchestration dependencies remain as previously reported.
The 47/100 assessment remains unchanged: this step supplies collaboration inputs,
not new executed PostgreSQL integration evidence.


## Publication approval

The owner approved committing and pushing the prepared integration/backend-database
foundation with message `feat: prepare shared PostgreSQL integration foundation`.
The setup guide now specifies the isolated retrobites_adapter_test database,
separate migration/application roles, process environment configuration, explicit
test opt-in and target verification requirements. This is documentation only; no
PostgreSQL runtime result is inferred. Migration 004 and all handoff/report files
are included. The optional driver is declared in backend/requirements-postgres.txt
with installation instructions in POSTGRESQL_ADAPTER_SETUP.md.

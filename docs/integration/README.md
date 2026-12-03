# RetroBites API integration agent

## Current college-project demo

The complete MVP entry point is `python -m backend.retrobites.demo_app`: Neon
menu/cart/order storage, totals, simulated payment and confirmation. Use the
[consolidated startup, frontend API and manual verification guide](MVP_GUIDE.md).
The [MVP report](MVP_REPORT.md) distinguishes offline tests from pending manual
Neon evidence. The older production-readiness discussion below is historical;
production infrastructure, advanced authentication and real payments are outside
the class-project scope.

## Current backend

The repository now contains a dependency-free Python modular backend under
`backend/`. Cart ownership/mutation, authoritative integer-money pricing, order
validation, atomic idempotent checkout reservation, mocked payment orchestration,
fulfillment estimates, order ownership, cancellation, staff authorization hooks,
and status transitions have route and business-logic implementations. Their
contract status is `partial`: production authentication, PostgreSQL/payment
adapters, deployment composition, approved policy, and frontend consumers do not
exist. In-memory and mock adapters are explicitly test/development only. See
`backend/README.md` and `docs/integration/KNOWN_GAPS.md` for current boundaries.

This is a persistent Codex workflow plus deterministic review tooling, not an
always-running AI service. `AGENTS.md` supplies repository instructions;
`.agents/skills/retrobites-api-integration/SKILL.md` supplies the reusable skill.
GitHub Actions runs automated, read-only checks as new code arrives. No OpenAI
API account or API key is required.

The repository skill location follows the installed Codex skill convention;
see the official [local skill discovery documentation](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills).
OpenAPI follows the [OpenAPI 3.1 specification](https://spec.openapis.org/oas/v3.1.1.html).
Workflow permissions and PR isolation follow GitHub's
[secure use guidance](https://docs.github.com/en/actions/reference/security/secure-use).

## Architecture at initial inspection

The verified repository is `https://github.com/keemcode3/Group-8-Project` with
default branch name `main`. GitHub returned an empty-repository response: no
commits, application files, framework, routes, clients, environment configuration,
authentication implementation, database interface or tests existed. The original
local RetroBites directory held only an empty, untracked-by-Git `main.js`; it was
preserved outside this isolated integration work directory.

Direct shell GitHub network access was unavailable in the implementation
environment. Repository reads/publication use the connected GitHub API instead;
do not claim a successful `git fetch` or `git push` when API publication is used.
An empty repository needs an owner-authorized baseline before a feature PR can
target its default branch. Consult the PR for the actual publication outcome.

## Contract source of truth

`contracts/openapi.json` is OpenAPI 3.1.0 JSON. The 18 initial operations plus two
additive operations are tracked individually as partial or proposed.
Every operation declares its path, method, purpose, path/query/header parameters,
JSON bodies and types, authentication proposal, success/error codes,
`x-implementation-status`, and frontend/backend/database dependencies.

Coverage includes menu and availability, cart operations, price quote, validation,
checkout, pickup/delivery validation, payment session initiation through checkout,
payment state and webhook, confirmation, tracking, cancellation, staff orders and
status updates. Route spellings, fields, guest capability credentials, staff auth,
provider payloads and status names are design proposals requiring team review.
No user registration/login or database endpoints have been invented.

Money uses nonnegative integer minor units plus currency. Quote totals are
provisional; checkout must revalidate and calculate authoritative totals. The
idempotency header documents a required boundary, not an implemented guarantee.
The generic webhook cannot integrate with a provider until that provider's raw
payload and verification requirements are agreed. No raw card fields are defined.
The contract has no live server URL; do not use its proposals against production.

## Source bindings and review

Add one binding in `contracts/integration-map.json` per operation as code arrives:

```json
{
  "operationId": "menu_list",
  "backendFiles": ["backend/routes/menu.js"],
  "frontendFiles": ["frontend/api/menu.js"],
  "fixtures": [
    {"side": "response", "status": 200, "value": {"items": []}}
  ]
}
```

These example paths do not exist. Bindings are review evidence, not generated
application code. Fixtures check payload shape only. Add real provider/consumer
tests with the team's framework when it exists; retain mocked dependencies until
database/payment adapters are available.

The checker reports changed files and affected operation IDs, missing/invalid
bindings, known literal routes/requests absent from the contract, URL candidates,
invalid fixture shapes, proposed functionality, and conservative breaking changes.
It recognizes literal `fetch`, `axios.method` and `app/router/server.method`
patterns. Mounted routes, aliases, other frameworks, dynamic URLs/options, and
payload/auth/CORS/import semantics need manual inspection and runtime tests.
Every nonempty application source is marked as needing that review. A green
tooling run never proves the restaurant application works.

## Automation and ownership

`.github/workflows/api-integration.yml` runs on every push and PR opening/update,
including contract modifications, and manually. It uses PR base or previous push
SHA to identify changed files, validates the complete OpenAPI document with
`openapi-spec-validator`, runs toolkit/mocked tests, generates JSON/Markdown
reports, uploads artifacts, and fails on validation errors or detected violations.
Initial proposed endpoints remain visible High-severity nonblocking gaps; otherwise
an empty application could never establish a review baseline. New unbound source
changes and unsupported implemented claims block the check. No working live
integrations are inferred by static review.

The breaking-change detector is conservative: removing operations or changing
existing signatures, shared components, security or server URLs triggers review.
Some compatible changes also trigger it. Record the migration and obtain affected
developers' PR approval; the owner must review any narrowly justified gate update.
There is no silent approval file or automatic bypass. See `BREAKING_CHANGES.md`.

The repository owner must enable Actions, allow the pinned official Actions,
configure `API integration review / integration` as a required check if desired,
and require affected-developer reviews. The workflow itself has `contents: read`,
retains no checkout credential, accesses no application secrets and never commits,
comments, repairs or merges. Fork PRs may require owner approval to run. Full
validation installs a pinned direct Python dependency; transitive versions are
not locked yet. Runtime/application dependencies are not introduced.

See `TESTING.md`, `KNOWN_GAPS.md`, `BREAKING_CHANGES.md`, `INITIAL_REPORT.md` and
`REPAIR.md`. Optional repairs are a separately authorized branch-and-PR procedure,
not a privileged automated workflow.

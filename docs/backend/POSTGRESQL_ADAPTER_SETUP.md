# Collaborative PostgreSQL adapter development

Start feature/postgresql-adapter from the published integration/backend-database
commit after fetching origin; do not branch from the old origin/main tracking ref.
Main is unchanged. Publication of this foundation has been approved by the owner.

## Implementation locations and dependencies

- Implement database-owned synchronous repositories in
  `backend/retrobites/adapters/postgresql.py` (split into a `postgresql/` package
  if needed). This location is reserved; no stub is presented as an implementation.
- Implement exactly the interfaces in `backend/retrobites/ports.py` using the
  dataclasses in `models.py`, errors in `errors.py` and the checklist in
  [PERSISTENCE_HANDOFF.md](PERSISTENCE_HANDOFF.md). In particular use the new
  source-cart/revision/order-builder checkout signature, not the old draft-order port.
- Add isolated, explicitly enabled database tests under `tests/postgresql/`.
  Keep the existing 65 tests runnable without a database or driver.
- Use Python 3.12 or later (the backend uses StrEnum and datetime.UTC). Optional
  adapter dependency specification is `backend/requirements-postgres.txt`:
  Psycopg 3 with its binary development extra. Install in a virtual environment
  with `python -m pip install -r backend/requirements-postgres.txt`. Core backend
  tests have no third-party runtime dependencies. Contract tooling dependencies
  remain separate in `tools/integration/requirements.txt`.
- The version range is a development compatibility constraint, not a lock or
  verified PostgreSQL compatibility claim. Resolve/pin the tested driver and
  transitive dependencies before deployment. No driver was installed here.
  Pooling is optional and would need a separately declared pool dependency.

Psycopg's [official installation guide](https://www.psycopg.org/psycopg3/docs/basic/install.html)
documents the `psycopg[binary]` extra, bundled client libraries, alternatives using
local libpq/build tools, and separate pool installation. Production packaging
must be reviewed for the actual host; this document does not mandate a new ORM.

## Environment and application composition

`backend/.env.example` contains empty connection/secret fields only. Copying it
does not configure the application: there is currently no .env loader or production
bootstrap. Local .env files are ignored; never commit actual URLs/passwords/tokens.
The adapter developer and integration owner must implement the following startup
contract in a new `backend/retrobites/bootstrap.py`:

1. Read `RETROBITES_DATABASE_URL`, or all of `RETROBITES_DB_HOST`,
   `RETROBITES_DB_PORT`, `RETROBITES_DB_NAME`, `RETROBITES_DB_USER`, and
   `RETROBITES_DB_PASSWORD`. URL takes precedence; reject incomplete/invalid
   configuration. Do not silently default to a local database or in-memory store.
2. Use an explicitly named isolated development database for migrations/tests,
   separate from any existing database with unknown data. Support required TLS and
   bounded connect/statement/lock timeouts through validated connection settings.
   Do not log the URL or secrets. Verify connectivity and expected schema on startup;
   fail startup on missing configuration/driver/schema or connection failure.
3. Construct all PostgreSQL repositories against the same connection factory or
   pool. Checkout must share ONE connection/transaction with cart and transaction
   menu reads. Each concurrent request gets its own unit of work. Never hold a
   transaction open while calling a payment provider. Dispose connections on errors.
4. Load `RETROBITES_ORDER_TOKEN_SECRET` into SecurityConfig using the chosen explicit
   byte encoding (UTF-8 for the template contract), require at least 32 bytes and
   preserve it across restarts. Obtain approved PricingConfig/OperationsConfig
   values rather than interpreting zero-valued defaults as approved business policy.
5. Call the existing keyword-only `app.create_app` with menu_repository,
   cart_repository, order_repository, payment_gateway, authenticator, pricing_config,
   operations_config and security_config. A real trusted authenticator is still a
   backend dependency. MockPaymentGateway is allowed only in explicitly isolated
   development/test composition. Never import test-only in-memory repositories into
   production bootstrap. PaymentRepository still needs service orchestration wiring;
   create_app currently has no payment_repository argument.
6. Expose the returned WSGI application using the deployment owner's selected server;
   no server/framework has been selected here. Keep normal imports and mocked tests
   usable without environment variables, driver imports or network connections.

## Isolated PostgreSQL test environment

Provision a fresh database named `retrobites_adapter_test` on a local development
PostgreSQL server or a disposable PostgreSQL instance. Use synthetic fixtures only.
An administrator should create a dedicated migration role/database and a separate
least-privileged adapter role; application startup must not create roles or apply
migrations. Do not reuse an existing database of unknown contents.

In the test process environment, set the following non-secret configuration:

```text
RETROBITES_DB_HOST=127.0.0.1
RETROBITES_DB_PORT=5432
RETROBITES_DB_NAME=retrobites_adapter_test
RETROBITES_DB_USER=retrobites_adapter_test_app
```

Supply `RETROBITES_DB_PASSWORD` and a synthetic `RETROBITES_ORDER_TOKEN_SECRET`
through a local secret mechanism; do not copy example passwords into source.
Leave `RETROBITES_DATABASE_URL` unset when using separate fields. Alternatively
supply a secret-managed URL identifying this same isolated test database.
Use the migration role to execute 001, 002, 003, 004, then 900, each with stop-on-error.
Run 900 with the migration/test role because it contains write probes. Grant the
adapter role only the table/sequence privileges its implementation needs.

Future `tests/postgresql/` tests must explicitly opt in, verify the configured
database is `retrobites_adapter_test` before any write/reset, and refuse unknown
targets. They must skip with a stated reason when unconfigured rather than report
mock results as database passes. Use separate connections for checkout races and
rollback probes, then recreate the app against the same database for restart
persistence checks. Teardown must target only this explicitly verified disposable
database. No database or roles were created, and none of these SQL steps ran during
foundation preparation. Test opt-in/config validation is an adapter implementation
requirement, not functionality supplied by this document.

## Reviewed database baseline and unresolved decisions

Latest fetched origin/feature/database-phase3 is
`98725f63647bc88246c2852dcf6d92ab397ea8e7`. Its seven database files were merged locally
without textual conflicts or changes to backend files. Migration 004 is included
unchanged; it has not been executed. Fresh isolated setup order: 001, 002, 003,
004, then 900. On an existing development schema verify migration history before
applying 004 once; these scripts are not rerunnable resets.

| Severity | Owner | Unresolved agreement |
|---|---|---|
| High | Database/backend | Orders/history CHECKs omit accepted, picked_up, delivered from backend enums. Agree names and migration before adapter status writes. |
| High | Database/backend | request_fingerprint remains nullable; durable payment attempt key/reservation and non-regressing verified result application are not supplied by 004. |
| High | Database/backend | Snapshot source item/option public IDs must survive source deletion; 004 option row public_id is not the source option identity. Agree mapping and option-inclusive line-total semantics. |
| High | Backend/auth/database | Credential owner must match resource owner; expiry/revocation and trusted subject resolution need implementation beyond SQL owner-count checks. |
| Medium | Database | 900 still calls itself read-only and mentions only 001–003, but references 004 tables and executes write probes. It is development verification, not production/read-only validation. |
| Critical | Database/integration | No PostgreSQL repository exists yet; database-backed transaction/restart behavior remains unverified. |

Keep owner-authored SQL unchanged in this preparation. Propose further migrations
with the database developer; do not silently adapt HTTP contracts or business rules.
The full historical findings remain in docs/integration/BACKEND_DATABASE_REVIEW.md.
Update source bindings when real adapter/bootstrap code arrives and run the handoff
acceptance matrix with synthetic data and mocked payments only.

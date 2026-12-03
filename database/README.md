# RetroBites database

Phase 2 schema target: PostgreSQL 19.x. The local client reports PostgreSQL
19.0. The terminal could not confirm the server version, so check it in pgAdmin
with `SELECT version();` before applying the script. The user reports the local
database `retrobites` already exists.

## Files

- `diagrams/retrobites-erd.mmd` — entity relationship diagram in Mermaid syntax.
- `sql/001_create_schema.sql` — initial tables, keys, constraints and indexes.
- `sql/002_seed_reference_data.sql` — synthetic roles, categories, menu items and options.
- `sql/003_seed_sample_data.sql` — synthetic registered/guest carts and a mock-paid order.
- `sql/900_test_queries.sql` — read-only checks and rollback/constraint probes.
- `sql/004_backend_integration_remediation.sql` — versioned backend compatibility migration.
- `docs/INTEGRATION.md` — execution, API mapping, and known contract gaps.
- `docs/DATA_ACCESS.md` — backend query/transaction operations.

Run the schema only against a fresh `retrobites` development database. The script
creates tables in PostgreSQL's `public` schema inside a transaction. It is not a
migration, does not drop data, and is not safe to re-run after successful
creation. Do not run it in production.

The schema uses integer generated identity primary keys. Serialize IDs as strings
where the OpenAPI contract expects `type: string`. All monetary columns are
nonnegative integer cents with `USD` currency checks. Account password hashes and
guest/order capability token hashes are stored; plaintext passwords/tokens,
payment card numbers, CVVs, and secrets are not.

## Local configuration safety

Keep connection credentials in a local ignored `.env` or user environment, not
SQL, source control, screenshots, or checked-in examples. No credentials are
needed to execute this schema in pgAdmin's Query Tool. Grant the backend role only
the privileges it needs after the team selects a runtime and deployment model.

This is a proposed application schema aligned to the current proposed contract.
No application database adapter or production API exists yet.

## Neon verification

The backend developer has confirmed a remote Psycopg connection and retrieval of
five menu items. That confirms remote connectivity and menu reads, but not
migration, constraint, checkout, payment, rollback, or concurrency behavior.
After running `900_test_queries.sql` in an isolated Neon development branch,
run `901_neon_deployment_verification.sql`. Save its result export without
credentials. It verifies the deployed table set, constraints, indexes, menu
customizations, cart ownership, source-cart revisions, payment attempts, and
order status history.

## Phase 3 execution order

On a fresh development database, apply `001_create_schema.sql`, then
`002_seed_reference_data.sql`, `003_seed_sample_data.sql`, and finally
`004_backend_integration_remediation.sql`. Run `900_test_queries.sql` last.
On an existing Phase 3 database, apply only migration 004 before verification.
The seed scripts are development fixtures and are not a production migration
strategy.

Neon deployment adds `sql/005_neon_backend_compatibility.sql` after migration
004. On a fresh isolated Neon branch, execute 001, 002, 003, 004, 005, then
900 in that exact order. Run 901 afterward for read-only Neon verification. On
an existing Phase 3 database, execute 004 and 005 once before 900 and 901.

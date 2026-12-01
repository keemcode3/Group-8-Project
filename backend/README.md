# RetroBites backend

The backend is a dependency-free Python modular monolith. It implements cart
ownership and mutation, authoritative pricing, order validation, atomic checkout
reservation, payment abstraction, fulfillment estimates, order access, and status
transitions through WSGI endpoints from `contracts/openapi.json`. Python was selected because it is
the only language already present in the repository; no runtime framework has
been introduced while the team stack is still undecided.

## Boundaries

- `app.py` is the WSGI composition and routing layer.
- `controllers.py` translates HTTP-shaped requests into service calls.
- `services/` owns cart, pricing, and validation business rules.
- `ports.py` defines menu, cart, order, authentication, and payment interfaces.
- `adapters/in_memory.py` is only a development/test adapter. It is not production
  persistence and the application factory never selects it implicitly.
- `config.py` holds owner-supplied pricing policy. Current defaults are deliberately
  zero because the tax, delivery-fee, and discount values have not been approved.
- `errors.py` centralizes public errors; the WSGI layer never returns stack traces.

Production composition must inject database-team implementations of
`MenuRepository`, `CartRepository`, and `OrderRepository`, plus production
`Authenticator` and `PaymentGateway` adapters. Public UUIDs resolve to internal
integer keys only inside database adapters. See `docs/backend/DATA_ACCESS.md` and
`docs/backend/INTEGRATION.md`.

## Phase 1 verification

```text
python -m unittest discover -s tests/backend -v
python -m unittest discover -s tests/integration_agent -v
python -m openapi_spec_validator contracts/openapi.json
python tools/integration/check.py
```

These are unit and mocked HTTP integration tests. They are not database-backed or
end-to-end tests.

## PostgreSQL development handoff

See [adapter setup](../docs/backend/POSTGRESQL_ADAPTER_SETUP.md) and
[repository checklist](../docs/backend/PERSISTENCE_HANDOFF.md). Optional driver
dependencies are in `requirements-postgres.txt`; `.env.example` is an empty template,
not an implemented environment loader. PostgreSQL composition is pending.

# RetroBites backend

Phase 1 is a dependency-free Python modular monolith. It implements cart business
logic, authoritative pricing, initial order validation, and the corresponding
WSGI endpoints from `contracts/openapi.json`. Python was selected because it is
the only language already present in the repository; no runtime framework has
been introduced while the team stack is still undecided.

## Boundaries

- `app.py` is the WSGI composition and routing layer.
- `controllers.py` translates HTTP-shaped requests into service calls.
- `services/` owns cart, pricing, and validation business rules.
- `ports.py` defines the menu and cart persistence interfaces owned by the
  database integration boundary.
- `adapters/in_memory.py` is only a development/test adapter. It is not production
  persistence and the application factory never selects it implicitly.
- `config.py` holds owner-supplied pricing policy. Current defaults are deliberately
  zero because the tax, delivery-fee, and discount values have not been approved.
- `errors.py` centralizes public errors; the WSGI layer never returns stack traces.

Production composition must inject database-team implementations of
`MenuRepository` and `CartRepository`. Cart writes use optimistic revisions so a
database adapter can preserve the same concurrency boundary. The frontend must
retain and send the opaque `X-Cart-Token`; only its SHA-256 digest is persisted.

## Phase 1 verification

```text
python -m unittest discover -s tests/backend -v
python -m unittest discover -s tests/integration_agent -v
python -m openapi_spec_validator contracts/openapi.json
python tools/integration/check.py
```

These are unit and mocked HTTP integration tests. They are not database-backed or
end-to-end tests.

# Breaking change register

No established application API existed at the initial analysis. Version 0.1.0
is a proposed baseline; every operation remains proposed until supported by code.

For each later incompatible or conservatively flagged change, record:

- Affected operation IDs and old/new request, response, status or auth behavior.
- Root cause, frontend/backend/configuration/database-interface owner, severity,
  and why a compatible integration fix is insufficient.
- Consumer migration, rollout order, tests and rollback plan.
- Affected frontend/backend developers' approval references from PR reviews.

The checker flags any changes to existing operation signatures or shared
components, security or base URLs. Its conservative output is a review gate,
not a complete semantic compatibility proof. Documentation-only operation edits
and new standalone routes do not change existing signatures. Baseline/shared
schema evolution may need a scoped detector refinement reviewed by the affected
developers. Do not delete the baseline or weaken checks silently to obtain green CI.

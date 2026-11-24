# Optional repair procedure (not enabled in Actions)

Initial automation is read-only. There is no token, API key, model service, scheduled
repair job or bot with write permissions. The persistent agent can assist a
developer during an explicitly authorized Codex session.

1. Inspect the integration report and actual caller/provider source. Reproduce the
   mismatch with synthetic data and reference the relevant OpenAPI operation.
2. Prepare the smallest fix within integration ownership. If schema, UI redesign,
   persistence or business rules must change, report to its owner.
3. For a breaking contract change, document it and obtain affected-developer
   approval through PR review. Existing code incompatibility alone is not permission
   to redefine the contract.
4. After separate authorization for the concrete repair, use a fresh feature branch
   from the latest default branch. Preserve work and avoid protected-branch writes.
5. Run relevant tests, update source bindings/status and docs, inspect the exact
   diff and secrets, and propose a PR. Report all modified files and unresolved gaps.
6. Stop at the PR. Never auto-merge or force-push.

If the owner later requests an executable repair workflow, it needs a separate
design and approval: trusted manual dispatch from the default branch, protected
environment reviewers, narrowly scoped temporary write credentials only in the
publication job, and no execution of PR code/artifacts while those credentials are
available. Do not implement that privileged workflow from this document alone.

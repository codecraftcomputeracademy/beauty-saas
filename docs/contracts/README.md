# Module Contract Register

These contracts make cross-group work independently buildable. They supplement the canonical requirements, architecture, database, API, RBAC and testing documents; they do not replace them. Each contract names the owning domain, authoritative data, interfaces, security scope, dependencies, and release gates.

## Contract status

- `platform-foundation.md` — Group A baseline; proposed contract, to be reconciled against generated OpenAPI and deployed schema before consumers rely on it.
- `workforce-setup.md` — Group B employee, employment, account-link and setup baseline; proposed contract pending API/schema reconciliation.
- `customer-growth.md` — Group C customer, contact and lead-conversion baseline; proposed contract pending API/schema reconciliation.
- `service-operations.md` — Group D service availability, allocation, appointments and billing handoff baseline; proposed contract pending API/schema reconciliation.
- `commerce-supply.md` — Group E service/retail billing, product/stock adjustments, transfers, cycle counts and basic purchasing/receiving contracts; valuation, membership, taxes and returns remain pending.
- `finance-data-channels.md` — Group F sales reporting and later finance/data/channel ownership baseline; current metrics are explicitly limited to existing invoice/payment records.

## Change rules

1. The owning group proposes changes and notifies all known consumers.
2. Review API/event and persistence changes for compatibility, tenant/branch scope, permissions, audit, idempotency and failure behavior.
3. Update the contract and canonical docs in the same change package; record material decisions in the implementation log/ADR.
4. Keep mocks and fixtures aligned with the accepted schema. A contract is not production-ready until implementation evidence and consumer review are recorded.

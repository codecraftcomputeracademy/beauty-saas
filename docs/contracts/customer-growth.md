# Group C — Customer & Growth Contract

**Status:** Proposed baseline; reconcile schemas and generated OpenAPI before treating routes as stable.  
**Owner:** CRM Product/Backend Lead. **Approvers:** Product Owner, Privacy, Principal Architect.  
**Scope:** customer identity and contact points, leads/enquiries, lead conversion, consent-ready CRM and downstream customer references. Campaign delivery and loyalty balances remain owned by their later phases.

## Ownership and data rules

- Customer owns the salon relationship record. Contact points are normalized tenant-scoped values linked to customers; do not copy contact details into unrelated user/account records.
- Lead owns pre-customer enquiry state, source attribution, service interest, follow-up and captured contact information. Conversion creates one Customer and links the original Lead; keep the Lead and its source/history for attribution.
- Consent is purpose/channel specific and must be checked at send time by any future campaign module. Capturing an email or phone number does not imply marketing consent.
- Customer and contact data are tenant-scoped. Shared contact points may be linked to more than one customer only within the same organization.
- Group C owns CRM tables and state transitions. Booking, billing and marketing modules consume customer IDs and approved events/contracts; they do not write CRM tables directly.

## Current interface surface

| Operation | Route | Contract behavior |
|---|---|---|
| List/create/update customers | `GET/POST /customers`, `PATCH /customers/{customer_id}` | Tenant-scoped search and mutation; contacts are represented through normalized contact point links. |
| Change customer status | `PATCH /customers/{customer_id}/status` | Active/inactive lifecycle; preserve historical invoices, appointments and visit references. |
| List/create/update leads | `GET/POST /leads`, `PATCH /leads/{lead_id}` | Tenant-scoped enquiry lifecycle with source and follow-up fields. |
| Update lead status | `PATCH /leads/{lead_id}/status` | Validated status transition; a lost lead cannot be converted. |
| Convert lead | `POST /leads/{lead_id}/convert` | Idempotently create/link one Customer, attach captured phone/email, and retain the Lead source/history. |

Permission codes are `CUSTOMER_VIEW/CREATE/UPDATE` and `LEAD_VIEW/CREATE/UPDATE`. APIs enforce permissions server-side; navigation visibility is not authorization. Responses containing PII require the corresponding customer/lead read permission and must not expose unrelated tenant data.

## Conversion transaction and retry behavior

1. Lock the tenant-scoped Lead row before checking whether it is already converted.
2. If linked, return the existing customer ID without creating another customer.
3. Reject conversion from `LOST`; otherwise create Customer, attach normalized phone/email contact points, set `customer_id`, and mark the Lead `CONVERTED` in one transaction.
4. A uniqueness conflict rolls the transaction back and returns a recoverable conflict. The caller may retry after resolving the customer code/contact conflict.

The Lead remains the historical record for its original source and enquiry context. Conversion must never drop contact values or create an unlinked duplicate customer under concurrent requests.

## Dependencies and consumer gates

- Depends on Group A tenant identity, permission checks, audit and future outbox conventions.
- Group D booking consumes active customer IDs and may provide a walk-in customer flow; customer merge/status changes must not invalidate historical booking references.
- Group E billing snapshots customer identity/contact as required for receipts; financial records remain intact if a customer is later inactive or merged.
- Group F analytics consumes versioned lead/customer conversion and source semantics; do not infer consent from contact presence.
- Any campaign send depends on a consent/suppression contract and delivery logs, even if CRM contact fields already exist.

## Release acceptance

- Lead conversion preserves phone, email, source and service interest; source remains on the linked Lead.
- Concurrent retries create exactly one linked Customer; repeat requests return the same ID.
- A lost lead cannot be converted; invalid or duplicate customer code/contact conflicts leave no partial customer.
- All customer, contact and lead reads/writes are tenant-scoped and permission-gated.
- Inactive customers remain available to authorized historical workflows without being offered as new active selections.
- No contact value is treated as consent or as a login/recovery identity.

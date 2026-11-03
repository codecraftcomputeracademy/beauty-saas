# Master Roadmap

**Baseline:** dependency-ordered, business-driven delivery. Calendar estimates are provisional pending team capacity, provider discovery and jurisdiction selection. Use two-week sprints as a planning unit; do not commit a fixed completion date from these ranges alone.

## Phase and release map

| Phase | Business milestone | Release | Estimate (2-week sprints) | Exit signal |
|---:|---|---|---:|---|
| 1 | Foundation & platform readiness | R0 | 2–3 | Tenant isolation and deploy/restore gates pass |
| 2 | Master data management | R1 | 2–3 | Catalog and setup data validated/versioned |
| 3 | User, role & employee management | R1 | 3–4 | Joiner/mover/leaver and branch RBAC pass |
| 4 | Customer & CRM management | R1/R2 | 2–3 | Contact-safe lead/customer journey passes |
| 5 | Service operations | R2 | 2 | Branch service, staff/resource and price publish |
| 6 | Appointments & bookings | R2 | 4–5 | Concurrent safe booking-to-completion pilot |
| 7 | POS, billing & payments | R3 | 4–5 | Service checkout/payment reconciles |
| 8 | Memberships & packages | R4 | 2–3 | Sale, balance, redemption and refund reconcile |
| 9 | Inventory & procurement | R5 | 4–5 | Stock ledger reconciles; product POS enabled |
| 10 | HR & performance management | R6 | 3–4 | Attendance/commission is traceable and approved |
| 11 | Financial management | R6/R7 | 3–4 | Close reports reconcile to financial ledgers |
| 12 | Marketing & customer retention | R7 | 3–4 | Consent-aware campaign results are measurable |
| 13 | Reporting & analytics | R8 | 3–4 | KPI definitions reconcile; scope controls pass |
| 14 | Mobile applications | R9 | 4–6 | Staff/customer journeys pass device release gates |
| 15 | AI & enterprise features | R10 | 4–6 | Governed forecast/enterprise controls meet evaluation |

**Serial critical-path estimate:** approximately 45–61 two-week sprints (20–28 months for one delivery group), excluding major market-specific integration surprises. Independent documentation, design-system, threat-model and test-automation work can run in parallel, but domain dependencies remain sequential. A smaller 12-month launch should scope to R0–R3 (foundation through reliable service-to-cash), with later releases explicitly post-launch.

## Delivery group ownership and parallel planning

Use the bounded ownership and contract-first workflow in [`delivery-groups.md`](delivery-groups.md). The proposed groups are A Platform & Enablement (Phase 1 and shared capabilities), B Business Setup & Workforce (2, 3, 10), C Customer & Growth (4, 12), D Service Operations (5, 6), E Commerce & Supply (7, 8, 9), and F Finance, Data & Channels (11, 13, 14, 15). Group ownership is a planning boundary, not a change to the phase dependency gates.

After Phase 1 contracts and integration environment are ready, groups may design and implement independent slices in parallel using mocks. The critical path still controls when capabilities can be integrated, enabled and released. Parallel staffing may shorten elapsed time, but no revised duration is committed until team capacity, shared QA/SRE allocation and interface readiness are estimated. Integrate continuously; do not reserve wiring for the final phase.

## Milestones

1. **M0 — Safe platform baseline:** no P0 tenant/security/migration risks; staging backup restore and deployment runbook.
2. **M1 — Salon setup complete:** org/branch, catalog, workforce, role and customer migration.
3. **M2 — Pilot operations:** service configuration, staff/resource schedules, booking, walk-in and lifecycle.
4. **M3 — First sellable product:** service checkout, supported payment route, tax/refund policy and reconciled daily close.
5. **M4 — Repeat revenue:** membership/package and inventory with ledgers.
6. **M5 — Financial and retention control:** commission/payroll output, finance close and consent-based marketing.
7. **M6 — Scale readiness:** governed reporting, observability, performance/restore evidence.
8. **M7 — Mobile/enterprise/AI:** after workflow and data maturity, not as a substitute for core operations.

## 12-month planning horizon

Months 0–2: R0 foundation. Months 2–5: R1 setup. Months 5–8: R2 booking operations. Months 8–12: R3 service-to-cash pilot. If staffing and scope support acceleration, begin Phase 8 design, but do not activate memberships before payment/accounting rules are done. Inventory, payroll, finance, campaigns, analytics, mobile and AI are subsequent release trains unless two or more delivery pods and integration readiness are confirmed.

## Roadmap governance

Delivery Manager refreshes estimates monthly and at sprint reviews. Product Council approves scope tradeoffs; security, finance/privacy and domain owners approve their policy gates. Rebaseline when actual throughput deviates by more than 20%, an external provider slips, or a P0 risk is found. Keep milestone outcomes stable; negotiate feature scope before date or quality gates.

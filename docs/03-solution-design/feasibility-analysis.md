# Feasibility analysis

| Area | Status | Validation |
|---|---|---|
| ERPNext self-hosting | Unverified locally | Start pinned compatible Docker deployment |
| REST read access | Expected, unverified | Authenticate least-privilege account |
| PO/receipt/invoice relationships | Unverified | Create linked submitted records and inspect payloads |
| Mock adapter | Proposed | Repeatable fixtures and contract tests |
| AI extraction | Proposed | Synthetic PDFs and labeled expected fields |
| Tenant isolation | Proposed | Negative authorization tests |

## Risks and mitigations
Docker resources or architecture incompatibility: inspect host and supported versions; use mock while resolving. ERP schema/version drift: pin versions and contract-test mapping. API pagination and permission limits: test completeness and deny unsafe decisions. Stale or concurrent changes: revalidate and record evidence. AI hallucination: schema and deterministic checks plus human review. Secrets or sensitive data exposure: synthetic data only, ignored env files, least privilege. Scope creep: no ERP replacement or real payment.

## Gate
POC passes only when a real local ERP instance returns authenticated linked records, a partial receipt can be distinguished from full receipt, and failure cases are demonstrated. Record actual versions, payload shapes, resource use and blockers. No feasibility claim until evidence exists. Capacity, SLOs, cost and retention remain open HLD decisions.

---

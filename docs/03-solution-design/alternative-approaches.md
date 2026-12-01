# Alternative approaches

| Criterion | A: ERP replacement | B: Direct ERP integration | C: Mock + self-hosted ERP |
|---|---|---|---|
| Scope | Entire financial lifecycle | Intelligence layer | Intelligence layer |
| Independent tests | Easy | External dependency | Deterministic fixtures |
| Real integration learning | Limited | High | High after POC |
| Effort | Very high | Moderate | Moderate plus adapter/fixtures |
| Main risk | Accounting scope | Access and availability | Mock drift and deployment effort |

A is rejected for MVP: rebuilding accounting and inventory diverts effort from AI and introduces financial correctness obligations. B is the product direction but relying exclusively on an external ERP makes development and failure testing harder. C is the selected implementation strategy for B: use mock fixtures for unit tests and self-host ERPNext for integration tests. It is not a separate product category.

## Data access alternatives
- Live-only: fresh reads but high dependency and latency; reads can still race with updates.
- Local replica only: fast but stale records can permit incorrect decisions.
- Hybrid (proposed): versioned evidence for review, fresh authoritative reads before approval and simulated posting. Fail closed if evidence unavailable. No claim of atomicity across systems; real posting would need ERP-side validation and reconciliation.

Revisit if POC fails or integration constraints materially change. See ADR-001.

---

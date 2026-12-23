# C4 Level 1 — System context

```mermaid
flowchart TB
  Analyst[Finance analyst] -->|Upload and review| PQ[ProcureIQ]
  Manager[AP manager] -->|Approve or reject| PQ
  Auditor[Auditor] -->|Read scoped history| PQ
  PQ <-->|Sign-in| Identity[Identity provider]
  Admin[Tenant administrator] -->|Manage access| PQ
  Buyer[Purchasing and warehouse staff] -->|Maintain orders and receipts| ERP[ERPNext: external system of record]
  PQ -->|Authenticated read requests| ERP
  ERP -->|Supplier, PO, receipt, invoice data| PQ
  PQ -->|Authorized document inference| AI[LLM provider]
  AI -->|Untrusted structured output| PQ
```

ProcureIQ is the system under design. ERPNext is an independently deployed external system, even when both run on one development machine. Mock adapter is an internal test substitute, not a second authoritative system. Posting is simulated locally in MVP. Notifications and future RAG/agents are deferred from this MVP context. See the [high-level design](../high-level-design.md) for runtime containers and the invoice processing sequence.

---

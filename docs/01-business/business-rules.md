# Business rules
| ID | Rule |
|---|---|
| RULE-001 | Confirmed duplicate invoices cannot proceed; suspected duplicates require review. |
| RULE-002 | Validate supplier authorization and tenant ownership. |
| RULE-003 | Reconcile totals, line items, taxes and currency using decimal arithmetic. |
| RULE-004 | Match cumulative billed quantities against accepted receipts and PO limits; tolerances configurable and approved. |
| RULE-005 | Uncertain or missing extraction fields require review. |
| RULE-006 | Approver must have authority and cannot approve their own restricted actions. |
| RULE-007 | Changed invoice data invalidates affected approvals. |
| RULE-008 | Posting requires valid approval and idempotency key; ambiguous ERP results require reconciliation. |
| RULE-009 | Audit actor, timestamp, change and reason; restrict sensitive content. |
| RULE-010 | AI output cannot bypass authorization or deterministic validation. |
| RULE-011 | Supplier bank changes require independent verification; no automatic changes. |
Tax, tolerance and approval thresholds remain open decisions.

---


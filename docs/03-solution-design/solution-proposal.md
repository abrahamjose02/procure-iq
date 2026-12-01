# Solution proposal

## Problem and outcome
Finance teams manually transcribe invoices, compare procurement records and investigate exceptions. ProcureIQ complements an existing ERP with document intelligence and controlled review, not a replacement ledger. Measure review time, extraction accuracy, duplicate precision/recall, match accuracy and unauthorized approvals blocked (BR-001–009). Targets remain TBD.

## MVP workflow
1. Authorized analyst uploads a synthetic PDF; store original and create processing record.
2. Queue extraction; AI returns structured fields with evidence where available. Validate schema and arithmetic; uncertain fields require correction.
3. Resolve supplier and PO through ERP adapter; obtain accepted receipts and prior invoices.
4. Run deterministic duplicate and cumulative quantity/price/tax checks; record evidence and exceptions.
5. Analyst resolves exceptions; authorized independent approver reviews a versioned invoice and fresh ERP evidence.
6. Simulate posting with an idempotency key; retain audit trail. No real payment or production ERP write.

## Proposed implementation
Next.js UI, Node.js/TypeScript modular backend, Python AI service, PostgreSQL, Redis/BullMQ and object storage. These are candidates, not accepted technology ADRs. Start with a vertical slice before adding RAG, MCP, agents, evaluation dashboards and private deployment. Basic evaluation and security begin in MVP.

## Acceptance
Demonstrate valid invoice, partial receipt, duplicate, changed receipt, unavailable ERP, unauthorized approval and cross-tenant denial. Link tests to FR-001–007 and NFR-001–006. See [boundaries](system-boundaries.md) and [integration](erp-integration-strategy.md).

---

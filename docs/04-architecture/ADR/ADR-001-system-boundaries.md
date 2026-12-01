# ADR-001: Enterprise intelligence layer with replaceable ERP integration

- Date: 2026-12-01
- Status: Proposed — direction selected; technical acceptance pending POC

## Context
ProcureIQ needs authoritative procurement records for invoice intelligence without building an entire ERP or relying on access to a commercial customer environment. BR-003, BR-007 and FR-003, FR-007 drive this decision.

## Decision
Complement ERP systems. Use self-hosted ERPNext with synthetic enterprise data for integration and a fixture-backed adapter for independent development. ERP owns supplier, PO, receipt and posted financial records; ProcureIQ owns document processing, matching evidence, exceptions and approvals. MVP posting remains simulated. Use fresh ERP evidence for critical transitions and hold when verification fails.

## Alternatives
A: ERP replacement — rejected due to scope and accounting complexity. B: direct-only ERP integration — product direction retained, but external-only development rejected. C: replaceable integration with mock and real ERP — selected.

## Consequences
Adds adapter contracts, data normalization, integration testing, credential management and freshness handling. Mock drift and deployment overhead require mitigation. Enables future ERP adapters without assuming all vendors share identical semantics.

## Acceptance and revisit
Accept after POC evidence confirms deployment, read permissions, linked records, partial receipt handling and failure behaviour. If blocked, document cause and revise integration plan; do not silently expand ERP scope. Technology stack and deployment topology are separate decisions.

---

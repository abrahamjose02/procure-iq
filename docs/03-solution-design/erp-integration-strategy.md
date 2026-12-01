# ERP integration strategy

## Contract (conceptual)
Define tenant-scoped operations to resolve supplier, fetch PO, list accepted receipts and list relevant prior posted invoices. Normalize vendor-specific fields into domain DTOs with source IDs, status, currency, quantities, decimal monetary values, retrieval timestamp and source revision when available. Exact signatures and mappings follow POC. Inject adapter into matching service; no ERP-specific types in domain logic.

MockERPAdapter uses deterministic JSON fixtures; ERPNextAdapter uses authenticated REST. Run shared contract tests against both where feasible. Mock fixtures include partial/full receipts, cancelled records, duplicates, missing records and errors. Do not build a separate mock ERP server unless needed for network testing.

## Read and decision flow
Retrieve all relevant pages; exclude draft/cancelled records as appropriate to verified ERP semantics. Compare line references, accepted receipts, prior billed quantities and PO limits (RULE-004). Store immutable evidence with invoice version and match result. Re-fetch before approval and simulated posting; if relevant facts change, invalidate affected decision and route to review. Local snapshots can support display but never authorize stale financial decisions. Concurrent changes remain possible; future real posting needs ERP-side atomic checks or reconciliation.

## Failure handling
Timeouts and transient errors: bounded retries with backoff/jitter; respect rate limits. Authentication/permission errors: stop and alert; do not retry blindly. Missing or incomplete data: explicit exception, not zero quantity. ERP unavailable: accept/extract documents but hold dependent transitions. Record correlation IDs without secrets. Circuit breaker and caching policy to be decided in HLD.

## Security and posting
Tenant-specific credentials in secret storage, restricted endpoints, TLS outside local development, no direct ERP DB reads. MVP simulated posting uses local idempotency and audit; no ERP write. Future write adapter requires separate ADR, reconciliation for ambiguous responses and independent approval. Relevant rules: RULE-001–011; FR-003, FR-007; NFR-001–005.

---

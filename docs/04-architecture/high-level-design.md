# ProcureIQ high-level design

**Proposed architecture · Accounts payable MVP**

Audience: finance reviewers, application engineers and operators.

## The decision ProcureIQ supports

Can an independent manager authorize this invoice using what the buyer ordered, what the warehouse accepted and what was already billed?

For the Apex demonstration, 100 laptops cost ₹50,000 each. Only 80 have arrived. ProcureIQ shows the analyst the receipt lines supporting ₹40,00,000 and holds the ₹10,00,000 difference. If another 20 arrive, it checks the evidence again. The manager needs authority for the full ₹50,00,000. The final action records a simulation locally. ERPNext retains ownership of accounting and settlement.

| Evidence today | Application work ahead |
| --- | --- |
| [ERP-08 walkthrough](../../spikes/erpnext/README.md#erp-08--end-to-end-validation) reads a restricted synthetic supplier, PO, receipt and unpaid invoice. | Discover all relevant receipts and prior invoices, validate visibility and support multiple concurrent cases. |
| The offline case demonstrates resolution, independent approval and replay after a lost acknowledgement using Python and SQLite. | Implement PDF intake, model evaluation, web screens, durable jobs, tenant isolation and centrally managed identity. |

The existing ERP invoice is already submitted. It is useful for retrospective comparison. The new application starts with an uploaded candidate invoice. If ERP already contains that invoice, the duplicate check blocks a new posting simulation for it. Keep replay demonstrations in a separate fixture environment.

[System context](diagrams/system-context.md) · [Technology decision](ADR/ADR-002-application-topology.md) · [MVP scope](../02-product/mvp-scope.md) · [Business rules](../01-business/business-rules.md)

## Runtime architecture

```mermaid
flowchart LR
    Staff["AP analyst, manager, auditor, tenant admin"] --> Web["Next.js review workspace"]
    Web -->|Same-origin HTTPS| API
    IdP["OpenID Connect provider"] <-->|Sign-in| API
    subgraph App["ProcureIQ application"]
        API["FastAPI application"]
        Worker["Python worker"]
        DB[("PostgreSQL: workflow, jobs, audit")]
        Files[("Private PDF storage")]
        API -->|Commands and queries| DB
        API -->|Upload and authorized preview| Files
        Worker -->|Lease jobs and commit results| DB
        Worker -->|Read quarantined or cleared files| Files
    end
    Worker -->|Read-only adapter| ERP["ERPNext or fixtures"]
    Worker -->|Approved input only| AI["Extraction provider or fixtures"]
```

The API and worker share domain rules. The API authorizes commands and persists intent. The worker performs slow or external work. Neither the browser nor the model receives ERP credentials. The worker uses a configured adapter per tenant and environment. The extraction provider and ERP connections each have separate credentials and egress policies. A failed live request cannot switch to fixtures.

| Module | Owns | Boundary |
| --- | --- | --- |
| Identity and policy | Tenant memberships, roles, delegated limits, policy revisions | Derives actor and scope for every command |
| Intake and extraction | PDF metadata, scan status, field candidates, corrected revisions | Publishes a validated invoice revision |
| Reconciliation | Duplicate candidates, normalized ERP snapshots, match results and line allocations | Explains each discrepancy with source rows |
| Review and authorization | Cases, decisions, approval requests and invalidations | Enforces state, authority and separation of duties |
| Posting simulator | Request keys, outcomes and simulated ledger | Provides lookup by key with no ERP write capability |
| Audit and operations | Immutable application events, job attempts, AI usage | Supplies tenant-filtered history and operational measures |

## What the user sees

| Workspace | Decision and supporting information |
| --- | --- |
| Analyst inbox | Upload a PDF, see processing stage and age, filter by supplier, amount or exception. Show dependency failures separately from quantity discrepancies. |
| Invoice review | PDF beside extracted values and page references. Show corrections, duplicate candidates and a line table of ordered, accepted, previously billed, reserved and requested quantities. |
| Manager queue | Show full amount, remaining discrepancies, evidence time, submitter and prior actions. Require a reason for decisions. Show stale-version conflicts and reload current evidence. |
| Posting and history | Label every simulated result. Show the request key, reference and timeline. Offer reconciliation for unknown outcomes. Auditors have read-only access. |
| Administration | Manage authorized memberships and read-only connection health. Administrative access alone grants no approval rights. |

## Request and processing flow

```mermaid
sequenceDiagram
    actor Analyst
    participant API
    participant DB as PostgreSQL
    participant W as Worker
    participant ERP as ERP read adapter
    actor Manager
    Analyst->>API: Upload PDF
    API->>DB: Record quarantined file, audit event and scan job
    API-->>Analyst: Invoice ID and processing status
    W->>DB: Claim scan and extraction work
    W->>DB: Store candidates and validation findings
    Analyst->>API: Confirm or correct invoice revision
    API->>DB: Save revision and enqueue matching
    W->>ERP: Read supplier, PO, receipts and invoice history
    W->>DB: Persist evidence and match result
    alt Evidence incomplete or mismatch
        DB-->>API: Review required
        API-->>Analyst: Explain hold and request correction or recheck
    else Eligible for submission
        Analyst->>API: Submit reviewed revision
        API->>DB: Queue fresh checks before manager review
        W->>ERP: Recheck submission evidence
        W->>DB: Mark eligible revisions pending approval
        Manager->>API: Approve pending revision after checks pass
        API->>DB: Record intent and enqueue verification
        W->>ERP: Refresh evidence
        W->>DB: Recheck authority, lock allocations and commit decision
        Manager->>API: Request simulated posting with key
        API->>DB: Record request and enqueue verification
        W->>ERP: Refresh evidence again
        W->>DB: Commit simulated entry, outcome and audit together
    end
```

Each worker step commits only against the expected revision and state. A queued command is pending until the result is committed. Approval and posting are separate actions. The API reads current state for the UI after each operation.

### Intake and extraction

1. Authenticate, verify upload rights and enforce configurable size and page limits. Stream to a private quarantine key with a generated ID. Check content signature, parse in isolation and scan before preview or model use. Reject encrypted, malformed or unsupported files. Sweep unreferenced uploads after a grace period.
2. Compare the file digest within the tenant. After extraction compare company, canonical supplier, normalized invoice number and fiscal period. Preserve original values. Exact repeats return the existing case to authorized users. Conflicting or approximate matches require review. Confirmed duplicates cannot proceed.
3. Use embedded text where available, then OCR for image pages. Send only permitted content to the configured provider. Treat document instructions and model output as untrusted. The extractor has no tools or financial permissions.
4. Validate typed fields, dates, currency, decimal arithmetic, line totals and source references. Route uncertainty to correction. Store field provenance, model and prompt versions, latency, usage and cost. A correction creates a new revision and invalidates dependent results. Supplier bank changes require independent verification outside this workflow.

Start with synthetic PO-backed INR invoices and explicitly configured simple taxes. Unsupported credits, conversions, multi-PO allocations or ambiguous links stay on hold. Future policy search would use tenant and document permissions before retrieval, citations and abstention when support is missing. RAG, MCP and agents are outside this release.

### Matching and concurrent invoices

Resolve lines by ERP order ID and order line ID. Item code alone cannot distinguish repeated lines. Traverse all relevant pages, deduplicate by source row, validate status, company, supplier, currency, units and rates, and reconcile totals. Record the source scope and retrieval time. For ERPNext, correlate the receipt’s `purchase_order_item` and the invoice’s `po_detail` with the same PO row. The [integration strategy](../03-solution-design/erp-integration-strategy.md) defines the normalized adapter contract. Restricted visibility can produce a plausible partial list. Require verified coverage of the relevant company and documents before treating an empty result as zero.

For each line in the same unit of measure:

```text
available = min(ordered, accepted) - prior_billed - other_local_allocations
excess    = max(0, requested - max(0, available))
```

Use eligible submitted receipts, net of supported reversals. Exclude the current candidate from prior billing. Count each commercial obligation once across ERP history, active reservations and simulated entries. When a source cannot be correlated safely, hold the case. Negative availability signals an existing discrepancy. Evaluate price and tax separately. Use decimal values and version the rounding and tolerance policy. The demo uses zero tolerance.

**Concurrency example.** Two requests for 60 and 40 units both see 80 available. At approval, lock the affected tenant and PO lines in stable order and recompute availability. If 60 were reserved first, the second request has only 20 available and returns to review. Convert a reservation to a simulated allocation on success. Release it on invalidation or confirmed absence. Retain it during an unknown outcome.

### Authorization and state

- A manager can approve only a submitted, cleared revision within the current delegated limit. Exclude its uploader, editors, resolver and submitter using stable identity IDs. Recheck membership, policy version and conflicting actions when the worker commits. A worker acts on behalf of the recorded requester. A clean match skips exception resolution but still requires analyst submission and independent approval.
- Refresh authoritative evidence on submission, approval and simulated posting. Compare decision-relevant values and source revisions, excluding retrieval time itself. Changed inputs invalidate the decision and return the case to review. An outage holds the command without authorizing it. ERP reads and local commits cannot be atomic across systems.
- The approving manager requests simulated posting, consistent with ERP-07. Decline or confirmed rejection ends the case. Record corrections after a simulated entry as linked follow-up cases. Never overwrite historical evidence.
- For an uncertain result, block new keys and reconcile the original key. A confirmed entry returns its original reference. Confirmed absence requires fresh review and approval. Missing visibility keeps the outcome unknown. A lost HTTP response alone is handled by replaying the original key.

## Persistence and API contracts

Every tenant-owned table carries a tenant ID. Composite foreign keys prevent a case in one tenant from pointing at another tenant's invoice. Use relational columns for searchable facts and constrained amounts. Keep versioned source projections in JSON when the adapter shape differs.

| Aggregate | Relationships and invariants |
| --- | --- |
| Identity | One subject per issuer and subject ID. Membership binds that subject to a tenant, roles and delegated authority. |
| Invoice | One logical invoice has many immutable revisions. Each references a private object version, extracted fields and invoice lines. Only one revision is current. |
| Evidence | Each match run belongs to a revision and references source document and line versions, normalized values, coverage, retrieval time and rule version. |
| Case and decision | An invoice can have multiple exceptions. A decision identifies the exact revision, match run, policy and actor. All blocking exceptions must clear. |
| Allocation and posting | Track allocations by tenant, company, PO line and invoice. Enforce one simulated posting per logical invoice and one payload per tenant-scoped request key. |
| Operations | Each audit event stores actor, tenant, UTC time, reason, before/after state, revision and correlation ID. Deny application updates and deletes on audit rows. Jobs track deduplication key, lease, attempts and next retry. |

### Proposed HTTP surface

All routes use the same-origin `/api/v1` prefix. These are design contracts. Generate client types from the API schema during implementation.

| Method and path | Purpose | Control |
| --- | --- | --- |
| `POST /invoices` | Upload one PDF and return a processing ID | Analyst, multipart, idempotency key |
| `GET /invoices`, `GET /invoices/{id}` | Cursor-paged queue and authorized detail | Filter tenant and role before pagination |
| `PATCH /invoices/{id}` | Correct fields with a reason | Analyst, expected version |
| `POST /cases/{id}/actions` | Claim, recheck, resolve or reject | Assigned analyst after claim |
| `POST /invoices/{id}/submissions` | Request independent review | Resolving analyst or assigned analyst for a clean match |
| `POST /invoices/{id}/decisions` | Approve or decline with reason | Independent manager |
| `POST /invoices/{id}/simulations` | Request local posting | Approving manager and approval version |
| `POST /simulations/{id}/reconciliations` | Look up an uncertain outcome | Authorized manager, original request |
| `GET /invoices/{id}/history` | Read evidence and decisions | Scoped auditor or authorized participant |

Return the invoice or case version as an `ETag`. Require `If-Match` on versioned changes and `Idempotency-Key` on mutation requests. Reauthorize before returning a stored result. Bind each key to tenant, requester, operation, resource, version and canonical payload digest. A retry can return the original operation even after the resource version advances. Reject a conflicting payload with 409 and stale versions with 412. Return 202 with a status URL for queued work, 422 for invalid input and 404 for inaccessible tenant resources. Keep sensitive field values out of errors.

## Security and operations

**Identity and isolation.** The API completes the authorization code flow with PKCE and keeps tokens server-side. Use secure, HTTP-only session cookies and CSRF protection. Validate active tenant membership from the session on every request. Scope database access with transaction-local tenant context, row-level policies and a non-owner runtime role. A narrow dispatcher leases job IDs and tenant IDs. Workers reload records under that tenant and verify the recorded actor's authority. Test connection reuse across tenants.

**Data protection.** Use TLS outside local development and encrypted private storage. Resolve object keys through authorized metadata. Isolate parsing from credentials and external network access. Restrict provider egress and ERP destinations, rotate tenant-specific read credentials and keep document content out of logs. No direct ERP database access. Use synthetic data until retention, provider processing and access policies are approved.

**Recovery.** Commit workflow state, audit and next job together. Workers acquire time-limited leases, perform external calls outside database transactions, then commit with a lease token and version check. Expired leases can be reclaimed. Ignore late results. Use bounded backoff with jitter for transient reads, respect rate limits and quarantine exhausted jobs. Stop on authentication or permission failures. Open a circuit per tenant and dependency after repeated failures, then probe before resuming. Cache only display data with its retrieval time. Critical transitions always fetch fresh evidence.

**Deployment.** Start with Docker Compose for the web app, API, worker, PostgreSQL, private object storage and test identity provider. Keep ERPNext separately managed. Use fixtures by default in CI. A staging environment adds a TLS ingress, private data network, managed secrets and isolated service identities. Expose only the web and API routes through ingress. Run backward-compatible migrations before deploying new workers, drain old jobs and test rollback against the previous application version.

**Observability.** Trace each upload across jobs, provider requests and decisions with opaque correlation IDs. Monitor queue age, failed scans, ERP coverage failures, model latency and cost, approval denials, stale decisions and unknown posting age. Alert on missing audit writes, repeated dependency failures and unresolved posting outcomes. Compare per-field extraction accuracy, duplicate precision and recall, match quality and analyst review time against a labeled synthetic baseline.

### Failure paths

| Interruption | User-visible result | Recovery |
| --- | --- | --- |
| Extraction provider unavailable | Processing delayed | Retry within budget, then offer manual entry against the scanned PDF. |
| ERP access denied or pagination incomplete | Verification blocked | Restore scoped access and repeat the complete read before releasing the hold. |
| Worker loses its lease | Last committed stage remains visible | A new worker resumes. Reject writes from the expired lease holder. |
| Audit insert fails | Decision or simulation fails | Roll back the complete transaction. Retry with the same request key. |
| Simulated reply lost | Outcome unknown | Reconcile by the original key. Never generate a replacement key for an uncertain result. |

### Initial engineering targets

These are proposed test budgets. The [charter](../00-project-management/project-charter.md) describes a fictional workload. Customer commitments and measured performance remain open.

| Concern | Starting assumption | Validation |
| --- | --- | --- |
| Capacity | 10,000 invoices per month, about 500 per workday over 20 working days. Test 100 uploads in five minutes. | Replay synthetic PDFs alongside queue reads. Measure backlog drain time and database contention. |
| Responsiveness | p95 queue reads under 500 ms. At least 95% of normal documents ready for review within five minutes with healthy dependencies. | Record upload-to-review time separately from human waiting time. Include OCR and provider latency. |
| Storage | At 2 MB per file, about 20 GB of originals per month before backups or derivatives. Purge synthetic originals after 30 days in staging. | Check deletion of linked derivatives and access expiry. Agree separate audit and backup retention before customer use. |
| Availability and recovery | Staging goal of 99.5% monthly API availability, recovery point within 15 minutes and restore within four hours. | Rehearse database point-in-time recovery with versioned objects. Verify audit continuity, orphaned files, outstanding keys and uncertain jobs before resuming processing. |

## Delivery and acceptance

Use the [SRS](../02-product/SRS.md) and [business scenarios](../01-business/business-scenarios.md) as the acceptance baseline. Each row describes work to validate in the application.

| Slice | Requirements | Exit demonstration |
| --- | --- | --- |
| 1. Tenant foundation | FR-005/006, NFR-001/005 | Two tenants cannot read each other's rows, PDFs, jobs or history. Show a denied access attempt and an authorized audit view. |
| 2. Intake and correction | FR-001/002, NFR-002/004/006 | Retry an upload, restart a worker, correct a low-confidence field and detect a duplicate. Report extraction cost and quality. |
| 3. Matching and decisions | FR-003/004, NFR-003/006 | Replay the 80-unit and 90-unit scenarios, race two invoices for one receipt, deny self-approval and invalidate changed evidence. |
| 4. Simulation and operations | FR-005/007, NFR-002/003/004 | Lose a reply, reconcile one ledger entry, restart and replay. Restore a backup and show the same audit trail. |

Before implementation, review [ADR-002](ADR/ADR-002-application-topology.md). The [database low-level design](../05-low-level-design/LLD-01-database.md) specifies tenant membership, database policies, event and job schemas, and the upload-to-status API. Finance must confirm delegated limits, tolerances, tax rounding and fiscal duplicate rules. Platform owners must validate ERP coverage, select identity and inference providers and test the recovery budgets.

# LLD-01 — PostgreSQL and tenant isolation

**Status:** Executable database baseline for the proposed [application architecture](../04-architecture/high-level-design.md). The [ERP walkthrough](../../spikes/erpnext/README.md#erp-08--end-to-end-validation) still uses SQLite. The two stores are independent.

## Run the demonstration

From the repository root with Docker running:

```sh
./db/test.sh
```

The runner loads [001_foundation.sql](../../db/migrations/001_foundation.sql) into disposable PostgreSQL 17, runs [two-tenant checks](../../db/tests/isolation.sql), then starts two competing [reservation transactions](../../db/tests/reserve.sql). It uses synthetic rows, no published ports, no host mounts and no application credentials. Local trust authentication is confined to this network-disabled container. The first run may download the image. The container and its temporary data disappear on exit.

**Presentation scenario.** Two companies upload identical PDF bytes. Each gets its own document. Repeating the upload in one tenant fails the digest constraint. A reused connection sees no invoices after commit. Within one company, two analysts request 60 and 40 units against 80 received. The first reservation succeeds. The second sees too few units and must return to review.

## Data model

Use one shared schema with tenant-qualified keys. An organization can have multiple ERP companies. One issuer and subject pair identifies a person across organizations. Each tenant issues a separate membership ID and currently assigns one duty per person. Use a separate database for fixture environments.

```mermaid
erDiagram
    tenants ||--o{ memberships : grants
    memberships ||--o{ documents : uploads
    documents ||--o| invoices : supplies
    invoices ||--|{ revisions : versions
    revisions ||--o{ lines : contains
    revisions ||--o{ matches : evaluates
    matches ||--o{ cases : raises
    matches ||--o| decisions : supports
    decisions ||--o| simulations : authorizes
    invoices ||--o{ requests : deduplicates
    requests ||--o| simulations : records
    lines ||--o{ allocations : consumes
    order_lines ||--o{ allocations : serializes
    revisions ||--o{ events : explains
    revisions ||--o{ jobs : schedules
```

The diagram shows the main relationships. Each primary key begins with `tenant_id`. Every foreign key carries that ID, including links to actors. An invoice in tenant B cannot reference a document in tenant A even if the document UUID is known. Tenant identity is independent of ERP company names.

| Tables | Key after tenant ID | Important access path or constraint |
| --- | --- | --- |
| tenants, memberships | None for tenant, member ID for membership | Unique issuer and subject per tenant. Disable memberships to preserve historical references. |
| documents, invoices | Document ID, invoice ID | Unique digest and one invoice per document. Tenant and state precede descending creation time and UUID for cursor pagination. |
| revisions, lines | Invoice and revision, plus line number for lines | Immutable snapshots. Non-unique company, supplier, normalized number and fiscal period index finds possible duplicates. Join current revisions to avoid counting corrections twice. |
| matches, cases | Invoice, revision and match ID for evidence. Case ID for exceptions. | Evidence includes source IDs, versions, quantities, coverage and rule version. Queue by tenant, state and assignee. |
| decisions, simulations | One decision per match, one simulation per logical invoice | The simulated entry references an affirmative decision and a request for the same invoice. A new match is required for a new decision. |
| order_lines, allocations | Company, PO and PO row. Allocation adds invoice, revision and line number. | Stable lock target and partial index on unreleased allocations. ERP remains authoritative for received quantity. |
| requests, events | Request key, or invoice and workflow version | Request binding survives retries. Event key orders a case history without relying on clock order. |
| jobs | Job ID | Unique tenant deduplication key. Partial indexes cover ready work and expired leases. |

Use INR totals with two decimal places, rates and quantities with six. Candidate values can be absent during intake. Preserve raw extraction candidates and field source locations in revision provenance. Persist validated amounts only after decimal checks. Application validation must reject unsupported precision before PostgreSQL rounds it. The first slice covers positive PO lines and simple INR taxes.

## Trust boundary and tenant context

A provisioning administrator creates the three non-login roles on a dedicated cluster. `pq_owner` owns the schema. Service logins must be non-owner, without superuser, role administration or RLS bypass. Grant only the required group role to each login, disable inherited permissions and explicitly switch roles inside each transaction. Keep connection credentials away from browsers and model providers.

| Role | Effective access |
| --- | --- |
| pq_app | Active analyst or manager. Operational data for the current tenant. Column-specific updates, no deletes, no membership administration. |
| pq_auditor | Active auditor. Read scoped history and business evidence. No jobs, request records, private object metadata or writes. |
| pq_owner | Migration ownership only. Use separate privileged provisioning for tenants and memberships. No runtime owner connection. |

The API verifies the OIDC session and derives issuer and subject from it. Treat the selected tenant as a candidate until active membership is confirmed. The service chooses the role from a fixed allowlist. The transaction below illustrates parameter binding using a PostgreSQL driver.

```sql
BEGIN;
SET LOCAL ROLE pq_app;
SELECT set_config('pq.tenant', $1, true),
       set_config('pq.issuer', $2, true),
       set_config('pq.subject', $3, true);
SELECT pq.current_member();
-- Abort on NULL. Execute only authorized, parameterized operations here.
COMMIT;
```

The membership policy checks the context directly, avoiding recursive policy evaluation. All other policies require a matching tenant and active member of the selected role. Missing context hides rows. A malformed UUID raises an error. Roll back on failure and reset pooled connections. Never use session-wide tenant settings or carry a transaction across requests.

**Security assumption.** PostgreSQL custom settings can be changed by a client with SQL access. RLS protects against missing tenant predicates under a trusted backend. It cannot establish the truth of a caller-supplied identity. A compromised service credential, arbitrary SQL execution or a privileged operator falls outside this boundary. Keep SQL parameterized and test authentication and role routing separately. The database checks only the caller's own membership. Resolve assignments and tenant administration through a separately authorized directory in a later slice.

## Transaction contracts

### Upload through status

1. For `POST /api/v1/invoices`, the analyst sends a PDF and an idempotency key. Derive the tenant and actor, validate size and type, and stream to private quarantine. Use a tenant-prefixed object key. Store the version and SHA-256 of the exact bytes. Clean up orphaned objects after a grace period.
2. In one transaction insert the document, invoice, revision 1, request, version 1 event and scan job. The deferred current-revision FK is checked at commit. Use expected version 0 for creation. On uniqueness conflicts roll back, reauthorize and compare the existing request binding. Return the original resource on exact replay, 409 on conflicting key use. A duplicate digest with a different key goes to the existing authorized case.
3. After commit return 202 with `Location: /api/v1/invoices/{id}`, `ETag: "1"` and a body such as `{"state":"received","version":1}`. A scoped GET returns current status and version. Inaccessible IDs return 404. The API must never expose quarantine coordinates.
4. Claim ready work in run-time order with `FOR UPDATE SKIP LOCKED`, assign a fresh lease token and expiry, increment attempts and commit. Process outside the transaction. On completion lock the job, require a matching unexpired token, active initiating membership and expected version. Commit the result, next event and any follow-up job together. Expired workers lose their right to publish. Quarantine exhausted attempts.
5. This migration exposes no cross-tenant polling role. A future dispatcher needs a narrowly authorized lease interface returning only tenant, job and actor routing IDs. Until then tests seed a known tenant and actor. Do not give a general worker RLS bypass.

### Corrections and audit

The workflow version advances with every transition. The revision advances only when invoice content changes. A correction appends a complete new revision and its lines, conditionally moves the current pointer and increments the version. Use the equivalent of:

```sql
UPDATE pq.invoices
SET current_revision = $1, version = version + 1, state = 'review'
WHERE tenant_id = pq.current_tenant() AND invoice_id = $2
  AND version = $3 AND state IN ('extracting','review','pending','approved')
RETURNING version;
```

If no row returns, roll back the entire operation and distinguish inaccessible resources from stale versions. With a valid update, append the actor-bound event, invalidate prior eligibility, release superseded reservations and queue a fresh match in the same transaction. Unknown postings must first reconcile. Retain simulated history and open a follow-up case for later corrections.

The application role cannot edit or delete existing revisions, lines, matches, events, decisions or simulations. The service must ensure every mutation emits its required audit event and never appends lines to a finalized revision. The baseline does not protect history against database administrators.

### Matching, approval and simulation

Refresh all relevant ERP pages outside the transaction. Require complete coverage and stable PO row identity. Persist normalized evidence and rule version. Under READ COMMITTED, lock the invoice, verify the expected version, and acquire each affected order line in sorted company, PO and row order. Create missing lock rows with `ON CONFLICT DO NOTHING`. Lock with `SELECT ... FOR UPDATE` before summing active allocations **in a separate statement** so the waiting transaction sees the winner's commit.

Recalculate available units from ordered and accepted quantities, prior billing and other local allocations as defined in the [HLD](../04-architecture/high-level-design.md). Reserve all required lines together or hold the case. All writers must follow this protocol. The race test checks a concrete 80-unit example. It cannot establish completeness of external ERP history.

The database requires an eligible current match, pending invoice, independent submitter and authorized manager within limit for a decision. The API additionally verifies submitter identity, uploader/editor/resolver conflicts, unresolved cases, evidence freshness and policy revision. Bind the simulation request to the actor, operation, invoice, version and canonical payload. Recheck those fields before replay. On confirmed success insert the simulation, update allocations, complete the request and append the event atomically. Preserve reservations for unknown outcomes and reconcile the original key.

## Migration and verification strategy

- [001_foundation.sql](../../db/migrations/001_foundation.sql) is a one-time transactional bootstrap for a fresh dedicated PostgreSQL cluster. It creates cluster-wide role names. Never run it against the ERP database. No customer data or application accounts are seeded.
- Keep applied migrations immutable. Run zero-padded SQL files in order in the disposable test. When the [proposed application stack](../04-architecture/ADR/ADR-002-application-topology.md) is introduced, separate privileged role provisioning from schema deployment, map this baseline to the first Alembic revision and verify schema equivalence before stamping an existing database.
- For upgrades, expand schema and policies first, deploy compatible readers and writers, backfill by tenant, validate constraints and only then retire old fields. Test clean installs and upgrades. Roll back failed transactions. For committed changes prefer a forward repair, retain compatible app versions and rehearse restoring database and object versions together.
- Next acceptance work includes real pooled service logins, forged tenant requests at the HTTP boundary, PDF access controls, concurrent job recovery, membership revocation and query plans under synthetic load. The supplied checks exercise PostgreSQL roles and policies directly.

# System boundaries

## Ownership
| Record | Authority | ProcureIQ responsibility |
|---|---|---|
| Supplier, item, PO, receipt | ERP | Read and normalize; retain matching evidence |
| Posted invoice, ledger, payment | ERP | Read existing invoices; simulate posting locally |
| Uploaded PDF, extracted fields | ProcureIQ | Store, version and protect |
| Match, exception, review, approval | ProcureIQ | Own workflow and audit |
| AI evaluation and usage | ProcureIQ | Measure and monitor |

## Actors and trust boundaries
Analyst uploads and corrects; manager approves within authority; administrator manages tenant access. ERP service account has minimal read permissions. Backend derives tenant identity from authenticated context, never from untrusted request fields. Tenant-specific ERP connection configuration and secrets are server-side. AI receives only authorized necessary data; output is untrusted and cannot approve or post.

## Integration boundaries
No direct ERP database access or browser-to-ERP calls. ERP remains authoritative for financial records. Local snapshots are evidence, not a new master. MVP posting is a local simulation; do not represent it as an actual accounting transaction. Production write integration, payments, full sourcing and complex tax are excluded.

## Controls
RULE-001–011 remain applicable. Corrections invalidate affected approvals. ERP changes trigger re-matching before critical transitions; unavailable or ambiguous data blocks approval/posting. Audit evidence includes tenant, actor, invoice version, source record IDs and retrieval time. Retention and thresholds TBD.

---

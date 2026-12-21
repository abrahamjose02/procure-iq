# ERP-01 findings — 2026-12-17

## Deployment evidence

On an arm64 host, the sibling frappe_docker checkout reported HEAD
0d38679e903d5ad416e9771f3649ca9100ffd65c. From that checkout reproduce with
`git rev-parse HEAD` and
`docker compose -p procureiq-erp -f pwd.local.yml ps --format '{{.Service}} {{.Image}} {{.State}} {{.Ports}}'`.

All nine services reported running. Backend, frontend, scheduler, websocket,
queue-long and queue-short used frappe/erpnext:v16.61.0. Frontend published
127.0.0.1:8080 to container 8080. DB used mariadb:11.8 and redis-cache and
redis-queue used redis:6.2-alpine. This verifies container state and image tags
for POC-01, not application health or the running build's internal version.
The owner reports browser access at http://localhost:8080, Apex Manufacturing
Pvt Ltd and initially zero active suppliers/items.

## Live REST checks — 2026-12-21

Confirmed the frontend binding again before running the [four probes](../../spikes/erpnext/README.md#manual-verification-after-setup).
The local sandbox initially blocked transport. The following results came from
the approved loopback run. All requests used GET. No raw payloads were stored.

| Path under /api/ | HTTP | Validated response fields | Probe exit |
|---|---|---|---|
| method/frappe.auth.get_logged_user | 200 | message matched procureiq-reader@example.invalid | prerequisite |
| resource/Supplier/{id} | 200 | data.doctype Supplier, name and supplier_name both Tech Source Solution Pvt Ltd, disabled 0 | 0 |
| resource/Company/Apex%20Manufacturing%20Pvt%20Ltd | 403 | exc_type PermissionError | 4 |
| resource/Supplier/PROCUREIQ-NONEXISTENT-ERP01 | 404 | exc_type DoesNotExistError | 5 |
| method/frappe.auth.get_logged_user with invalid secret | 401 | exc_type AuthenticationError | 3 |

The dedicated reader had level-0 Supplier Read and a Supplier User Permission.
Identity succeeded before each resource check. Negative exits were expected.
Company denial does not establish isolation from a second supplier or tenant.
No write operations were attempted. Both Bash syntax checks and 20 offline
scenarios passed. ShellCheck was unavailable.

POC-01 and POC-05 have evidence. POC-02 awaits the PO read. POC-03 and
POC-04 await receipts and prior invoices. POC-06 has simulated failures only.
POC-07 has reproduction notes and observed fields, with fixtures pending.
ADR-001 remains Proposed.

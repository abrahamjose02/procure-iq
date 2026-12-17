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
Pvt Ltd and initially zero active suppliers/items. No ERP data was inspected.

## REST evidence

Live tests blocked pending a synthetic supplier, dedicated reader, verified
restrictions and local credentials. No live status codes or payloads observed.
All examples below are invented offline test inputs. They do not establish
the site's permission model or response schema.

| GET path under /api/ | Mock only | Live HTTP |
|---|---|---|
| method/frappe.auth.get_logged_user | 200 message string, 401 AuthenticationError | Unobserved |
| resource/Supplier/{id} | 200 data with doctype, name, supplier_name and disabled | Unobserved |
| resource/Company/{Apex ID} | 403 PermissionError | Unobserved |
| resource/Supplier/PROCUREIQ-NONEXISTENT-ERP01 | 404 DoesNotExistError | Unobserved |

Proposed grant is level-0 Supplier Read restricted to one synthetic supplier.
Company Read must be absent for the negative probe. Actual required grants
and whether missing records are masked remain unknown.

[Setup and reproduction](../../spikes/erpnext/README.md). Both Bash syntax checks
and 19 offline scenarios passed. ShellCheck was unavailable. The stub exercises
client logic without sockets. It cannot establish wire behavior or tenant isolation.

POC-01 has runtime evidence. POC-02 still needs live supplier and PO reads.
POC-03 and POC-04 await linked receipts and prior invoices. POC-05 awaits live
denials. POC-06 has simulated client failures only. POC-07 has reproduction
notes but no live sanitized fixtures. ADR-001 remains Proposed.

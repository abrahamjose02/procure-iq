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

## ERP-02 — Offline preparation, 2026-12-21

[Setup and probe](../../spikes/erpnext/README.md#erp-02--one-submitted-laptop-order).
The combined suite passed 20 ERP-01 and 23 ERP-02 offline cases. The
[synthetic order](../../spikes/erpnext/fixtures/order.mock.json) models a submitted
INR order for 100 LAPTOP-001 units at INR 50,000. Its document IDs, fields and
permission outcomes are test assumptions. No live PO response has been captured.
Pending: saved item, submitted PO ID, restricted read grant, live parent/child
field verification, sanitized fixture and regression checks. POC-02 remains
partial and ADR-001 remains Proposed.

## ERP-02 — Before granting order access, 2026-12-22

Desk showed PUR-ORD-2026-00001 as To Receive and Bill, with 100 laptops
at INR 50,000 each and zero taxes. The existing reader passed the live
identity check (HTTP 200). GET /api/resource/Purchase%20Order/PUR-ORD-2026-00001
returned HTTP 403 with PermissionError (exit 4). This establishes a denial
before the PO grant. The submitted document fields and line ID still need
verification through the API after restricted read access is configured.

## ERP-02 — After granting order access

Desk showed both ProcureIQ PO Reader and ProcureIQ Supplier Reader on the
reader account and a User Permission for PUR-ORD-2026-00001. The PO Reader
rule showed level 0 Read only. An earlier Supplier Reader rule showed PO
Read and Export. Verify its removal before claiming effective read-only access.

From spikes/erpnext, each command verified the expected identity (HTTP 200).

| Command | Live result |
| --- | --- |
| `./verify-access.sh read` | Supplier HTTP 200, enabled and matched |
| `./verify-access.sh po PUR-ORD-2026-00001` | HTTP 200 twice, exit 0 |
| `./verify-access.sh denied` | Company HTTP 403, expected exit 4 |

The submitted order (docstatus 1) belongs to Apex Manufacturing Pvt Ltd
and Tech Source Solution Pvt Ltd. Its single LAPTOP-001 row dq04a73jba
links to the order through parent, parenttype and parentfield. The 100 Nos
at INR 50,000 reconcile to INR 5,000,000 for line amount, net amount,
net total and grand total, with zero taxes. Preserve the row ID for future
receipt matching because an item code can repeat.

The [sanitized fixture](../../spikes/erpnext/fixtures/order.live.json)
contains only validated fields with whole-rupee values normalized to integers.
POC-02 passed for this scenario. No second order, cross-tenant access or
write operation was tested. Minimum grants remain unknown. Receipt linkage
is pending and ADR-001 remains Proposed.

## ERP-03 — First partial receipt

The synthetic scenario changed from 90/10 to 80/20. With all three reader
roles assigned, `./verify-access.sh receipt MAT-PRE-2026-00001 PUR-ORD-2026-00001`
returned HTTP 200 for identity, order and receipt. Supplier read still passed
and Company returned HTTP 403 (exit 4).

The [receipt fixture](../../spikes/erpnext/fixtures/receipt.live.json) shows
submitted receipt row gbe17aqed5 linked by purchase_order_item to PO row
dq04a73jba and by purchase_order to PUR-ORD-2026-00001. Stores - AMPL accepted
80 LAPTOP-001 at INR 50,000 each with zero rejected. The total is INR 4,000,000.
The live PO reported received_qty 80, per_received 80 and per_billed 0.
The balance is 20 units worth INR 1,000,000.

POC-03 is partial. Direct ID retrieval does not establish receipt discovery,
isolation from other receipts, or aggregation after a second delivery.
No ERP writes were attempted by the integration.

## ERP-04 — Invoice access blocker

The supplier-filtered invoices probe returned identity HTTP 200 followed by
Purchase Invoice HTTP 403 (exit 4). Prior invoice data remains unknown.
The offline comparison demonstrates the quantity discrepancy and cumulative
acceptance with simulated inputs. Live invoice mapping and a second live
receipt remain unverified.

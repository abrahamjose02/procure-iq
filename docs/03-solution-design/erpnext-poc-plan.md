# ERPNext integration POC plan

## Goal
Prove that a self-hosted ERP can provide authoritative synthetic procurement records to ProcureIQ. No production data, real payment or write integration from ProcureIQ.

## Steps
1. Check Docker/Compose, host architecture, available memory and ports. Review official Frappe Docker instructions and select compatible pinned versions: https://github.com/frappe/frappe_docker . Record versions and deployment commands after verification.
2. Start ERPNext and complete setup for fictional Apex Manufacturing (INR). Create company, warehouse, supplier and stock item with required accounting defaults.
3. Create and submit PO for 100 laptops at INR 50,000 each (simplified tax-free test). Submit receipt for 80; retain record IDs. Create a second receipt for 20 later. Use UI for setup, not ProcureIQ write calls.
4. Create dedicated API user with minimal read permissions; generate token credentials and store outside Git. Verify resource endpoints using official REST docs: https://docs.frappe.io/framework/user/en/api/rest . Retrieve supplier, PO, linked receipts and prior invoices; inspect actual field names, statuses, pagination and relationship filters.
5. Capture sanitized response fixtures; demonstrate 80 received vs 100 invoiced, then 100 received. Verify missing record, invalid credentials, restricted access and unavailable ERP. Check prior invoice quantities using synthetic records if feasible.
6. Document findings, actual commands, sanitized payloads, mapping gaps and test outcomes; update ADR status only after gate review.

## Success criteria
| ID | Evidence |
|---|---|
| POC-01 | Running instance and recorded versions |
| POC-02 | Authenticated supplier and PO read |
| POC-03 | Linked accepted receipts distinguish 80 and 100 |
| POC-04 | Prior invoice retrieval or explicit documented blocker |
| POC-05 | Invalid credentials and restricted access denied |
| POC-06 | Unavailable ERP detected without false approval |
| POC-07 | Sanitized fixtures and reproducible notes; no secrets committed |

POC-01, POC-02 and POC-05 passed. POC-03, POC-06 and POC-07 have partial evidence. POC-04 has a documented HTTP 403 blocker. See [Integration findings](erpnext-poc-findings.md). POC is a feasibility exercise, not production integration or complete matching implementation.

---

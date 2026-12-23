# procure-iq
An Enterprise AI-powered Finance and Procurement Intelligence Platform for intelligent document processing, financial reconciliation, secure RAG, ERP integration and human-controlled automation.

## Application architecture

The [high-level design](docs/04-architecture/high-level-design.md) follows an
invoice from PDF intake to independent approval and simulated posting.
It includes the proposed service boundaries, data model, API, tenant controls
and delivery plan. The [technology decision](docs/04-architecture/ADR/ADR-002-application-topology.md)
explains the proposed stack and alternatives. The runnable proof of concept
below uses Python and SQLite.

### Database and tenant isolation

The [PostgreSQL design and ERD](docs/05-low-level-design/LLD-01-database.md)
explain invoice revisions, audit history and tenant boundaries. Run
`./db/test.sh` with Docker to test the migration, two-tenant isolation and
competing reservations in a disposable PostgreSQL instance.

## Start here — From invoice discrepancy to simulated posting

Run the full walkthrough from the repository root with Python 3. It needs no
ERPNext instance, credentials or third-party packages.

```sh
python3 spikes/erpnext/end_to_end.py
```

Watch the workflow block a ₹10,00,000 discrepancy, verify a second delivery,
reject self-approval and recover from a lost posting acknowledgement.
A passing run verifies **one simulated ledger entry and seven audit events**.
The [integration guide](spikes/erpnext/README.md#erp-08--end-to-end-validation)
covers the optional read-only ERPNext checks and the regression suite.

## Demo — Does the invoice match the delivery?

The [live ERPNext check](spikes/erpnext/README.md#erp-04--review-a-submitted-unpaid-invoice)
flagged ₹10,00,000 for review on a synthetic unpaid invoice. The offline
demo below also shows what changes when the remaining laptops arrive.

A buyer orders 100 laptops at ₹50,000 each. The warehouse accepts 80.
What happens if the supplier invoices all 100?

Run the example from the repository root with Python 3. No credentials,
ERPNext instance or third-party packages are needed.

```bash
cd spikes/erpnext
python3 match_demo.py
python3 -B -m unittest test_match_demo
```

| Delivery stage | Accepted | Invoiced | Quantity over accepted | Value to review |
| --- | ---: | ---: | ---: | ---: |
| First receipt | 80 | 100 | 20 | ₹10,00,000 |
| After simulated second receipt | 100 | 100 | 0 | ₹0 |

The demo uses sanitized records from a synthetic ERPNext order and first
receipt. The invoice and second receipt are simulated. It checks the order
line reference before summing accepted quantities. It covers one INR line
at a fixed rate and does not authorize payment or write to ERPNext.

## Demo — Review the ₹10,00,000 exception

From the repository root run `python3 spikes/erpnext/review.py demo`.
Follow the analyst from the first discrepancy through a second delivery.
The timeline preserves the original ₹10,00,000 and shows why the remaining
difference falls to zero. This simulation runs in memory. See the
[review guide](spikes/erpnext/README.md#erp-05--exception-review) for the persistent queue.

## Demo — Who can approve the invoice?

Run `python3 spikes/erpnext/review.py approval-demo` from the repository root.
The analyst reconciles two deliveries, submits the invoice and attempts
self-approval. The workflow blocks that attempt, then records the independent
manager’s decision for ₹50,00,000. The demo runs in memory with synthetic
identities and makes no ERP writes. See the [approval guide](spikes/erpnext/README.md#erp-06--independent-approval).

## Demo — Did the posting succeed after a timeout?

Run `python3 spikes/erpnext/review.py posting-demo` from the repository root.
A simulated ledger accepts the approved invoice but its acknowledgement is
lost. Reconciliation finds the original reference. Retrying returns that
same reference and the ledger still contains one entry. This in-memory demo
requires no setup and never contacts ERPNext. See the
[posting guide](spikes/erpnext/README.md#erp-07--simulated-posting).

See the [integration guide](spikes/erpnext/README.md) for the API checks
and the [findings](docs/03-solution-design/erpnext-poc-findings.md) for live evidence and limitations.

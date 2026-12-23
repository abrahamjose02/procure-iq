# ERPNext read-only integration spike

This local Bash spike needs Python 3, curl (tested with 8.14.1), jq (tested with 1.7.1)
and standard macOS utilities. jq validates JSON types and encodes path segments.
Run from the repository root. The offline suite needs no ERP access.

```bash
cd spikes/erpnext
bash -n verify-access.sh
bash -n test-access.sh
./test-access.sh
```

## Prepare ERPNext v16 manually

Use an administrator in Desk for setup only. Use the global search bar and select
the named list or page. Workspace menus and custom mandatory fields may differ.
These instructions have not been exercised on this site's UI.

1. Search **Company List**, open **Apex Manufacturing Pvt Ltd**. Confirm the
   document name exactly matches, Default Currency is INR and Country is India.
   Confirm it is an operating company, not a group. Stop if the identifier
   differs. This existing record is also the proposed negative control.
2. **Supplier List → Add Supplier**. Set Supplier Name to **Tech Source Solution Pvt Ltd**,
   Supplier Type to **Company**, Country to **India**, and Supplier Group to an
   existing appropriate group. Leave Disabled unchecked. Save, reopen and verify
   the name and enabled state. Copy the document ID from the form URL's last
   component, decoding spaces once. Naming series can produce a different ID.
   No item, bank details or accounting entry is needed.
3. **Role List → Add Role**. Save **ProcureIQ Supplier Reader**. In
   **Role Permission Manager**, select Document Type **Supplier**, then
   **Add A New Rule**, select that role and permission level 0. Retain only
   **Read**. Clear If Owner so the administrator-created fixture can be read.
   Leave write, create, delete, share, export, report and other actions off.
   Reload to verify. Do not edit existing shared roles.
4. **User List → Add User**. Enter a dedicated synthetic email such as
   procureiq-reader@example.invalid and first name ProcureIQ Reader. Clear
   Send Welcome Email. Save and open the full form. Verify Enabled and
   System User, then under **Roles & Permissions** assign only the reader role,
   without a broad role profile. Save and reopen. Check automatic roles such
   as All and Desk User too. Check User Permissions and document shares for
   exceptions. Never generate this token on the administrator's form.
5. **User Permission List → Add User Permission**. Select the reader, set
   Allow to **Supplier**, For Value to the saved ID and enable Apply To All
   Document Types. Save and reopen. This narrows permitted records within
   existing grants. A Supplier may be shared across companies. A Company
   restriction alone cannot establish supplier isolation. Where Company-linked
   access exists, add a separate Company restriction for Apex only, without
   granting Company read. Check the **Permitted Documents For User** report
   for Supplier if available. A second supplier denial remains unverified.
6. In **Role Permission Manager → Company**, verify none of the user's roles
   grants read and the Apex record is not shared with the reader. Verify the
   record exists as administrator. If accessible to the reader, stop and review
   grants before using it as a denial control. Confirm the missing test ID
   PROCUREIQ-NONEXISTENT-ERP01 is absent in Supplier List as administrator.
7. **User List → integration user → Settings → API Access → Generate Keys**.
   Save the one-time secret in a password manager and get API Key from the
   same section. Save if prompted. Regeneration can invalidate previous keys.
   Never put either value in chat, terminal commands, screenshots or tickets.
8. From this directory, verify Git exclusion and create a private file once.

```bash
git check-ignore -v .env && (umask 077; set -C; cat .env.example > .env)
ls -l .env
```

Expect mode -rw------- and the repository .env ignore rule. If the file exists,
inspect it privately instead of overwriting it. Use a local editor with backups,
sync and swap disabled, for example `vim -n -i NONE -u NONE .env`. Fill the key,
secret, exact user email and saved supplier ID. Use plain KEY=value lines,
no quotes, export, shell expansion or trailing whitespace. Do not source this file.
Only http://localhost:8080 and http://127.0.0.1:8080 are permitted. Use a trusted
local machine and verify the Compose port owner before testing. HTTP does not
encrypt tokens. Revoke the key after the spike.

## Manual verification after setup

Run individually, inspecting the printed stage and exit code after each command.

```bash
./verify-access.sh read; echo "$?"
./verify-access.sh invalid; echo "$?"
./verify-access.sh denied; echo "$?"
./verify-access.sh missing; echo "$?"
```

Read requires identity and supplier HTTP success plus exit 0. Invalid substitutes
a dummy secret. Look for explicit authentication rejection at identity (3).
Denied requires identity success followed by permission denial at restricted (4).
Missing requires identity success followed by missing record at missing (5).
An earlier failure never establishes a later check. A masked missing record or
unexpected identity is inconclusive for the intended negative control.
Record the stage, code and fixed diagnostic only. Never enable verbose curl,
shell tracing or raw response logging. Check grants and ID spelling in Desk
before changing validation. Do not grant more permissions to make a test pass.

| Exit | Meaning |
|---|---|
| 0 | Verified supplier |
| 2 | Usage, dependency or private configuration error |
| 3 | Authentication rejection or identity mismatch |
| 4 | Explicit permission error |
| 5 | Explicit missing-record error |
| 6 / 7 | Transport failure / timeout |
| 8 | Invalid payload, size or record |
| 9 | Redirect or unclassified response |
| 10 | Unexpected success on negative probe |

Only a recognized Frappe exc_type on a 4xx is classified as a specific server
denial. Other shapes fail closed. See the POC findings for observed mappings.
The script performs one attempt per request. No retries or persistent sessions.

References: [Frappe REST](https://docs.frappe.io/framework/user/en/api/rest),
[roles](https://docs.frappe.io/erpnext/permissions),
[user permissions](https://docs.frappe.io/erpnext/user-permissions).

## ERP-02 — One submitted laptop order

The PO probe and combined offline suite also use Python 3.9+ (standard library
only, tested on 3.9.6). Decimal preserves the original JSON numeric precision.
The existing reader token and supplier ID stay in this directory's ignored .env.
No new key or environment variable is needed.

### Manual Desk setup

1. Search **Item List** and check for LAPTOP-001 first. Use **Add Item** if
   absent. Set Item Code LAPTOP-001, Item Name Business Laptop, an existing
   non-group Item Group (Products if available), and Default Unit of Measure
   Nos. Enable Maintain Stock and Allow Purchase (Is Purchase Item). Use the
   full form if needed. Keep Disabled, fixed asset, serial and batch tracking
   off. Leave opening stock zero and skip price creation. Save and reopen to
   verify the code and UOM. If naming is automatic, record the generated code
   and resolve any mismatch before ordering. Do not change site naming rules.
2. In **Buying → Purchase Order → Add Purchase Order**, choose Apex Manufacturing
   Pvt Ltd, Tech Source Solution Pvt Ltd and INR. Set Required By after the PO
   date. Use an existing non-group receiving warehouse belonging to Apex.
   Add exactly one LAPTOP-001 row, 100 Nos at INR 50,000 each. Check stock UOM
   Nos and conversion factor 1. Use no discounts, taxes or extra charges for this
   synthetic case. Verify net and grand totals INR 5,000,000. If a template
   changes the totals, resolve it on this order only. Save, review, then Submit
   in the synthetic site. Record the exact PO ID. Stop before receipt or invoice.
3. As administrator create a dedicated **ProcureIQ PO Reader** role. In
   **Role Permissions Manager** select Purchase Order, add that role at level
   0 with only Read. Clear Only If Creator and Export. Keep existing roles intact.
   Before assigning the role, add **User Permission** for the reader, Allow
   Purchase Order, For Value the PO ID, Apply To All Document Types enabled.
   Preserve the existing Supplier restriction. Assign the role directly or via
   the reader's dedicated profile. Inspect the resulting roles and the
   **Permitted Documents For User** report with Show Permissions. Verify PO
   Read only and retain the Company denial. If access fails, inspect permissions
   before granting anything else. No separate Item, Company or child grant
   is assumed necessary. The live test verified combined access. Minimum grants remain unproven.

### Read and capture

From this directory run the offline suite, then use the actual order ID below.
Only default-style IDs containing letters, digits, underscores and dashes are
supported. The first character must be alphanumeric.

```bash
./test-access.sh
po_id=PUR-ORD-YYYY-00001
./verify-access.sh po "$po_id"
```

The validator requests identity and then GET /api/resource/Purchase%20Order/{id}.
Diagnostics go to stderr. Exit 0 emits a normalized, allowlisted JSON projection
on stdout. Exit 8 means the response failed the scenario checks. This checks
submission via docstatus 1, not whether an order is still open for receipt.
Inspect the output before keeping a fixture. To save a successful result once:

```bash
projection=$(./verify-access.sh po "$po_id") &&
  (set -C; printf '%s\n' "$projection" > fixtures/order.live.json)
```

Review this file before staging. Never save raw HTTP responses. The supplied
order.mock.json uses invented IDs. The child name identifies a specific PO row
even when future orders contain repeated item codes. See ERP-03 below for receipt linkage.
After permission changes rerun read and denied to check for access regressions.

References: [Item](https://docs.frappe.io/erpnext/item) and
[Purchase Order](https://docs.frappe.io/erpnext/purchase-order).

## ERP-03 — First partial receipt

From the submitted PO in Desk, create a Purchase Receipt for 80 accepted,
zero rejected at Stores - AMPL. Leave 20 outstanding and invoicing pending.
For the synthetic reader, configure a level 0 Read-only rule on Purchase
Receipt for ProcureIQ Purchase Receipt Reader. Set a User Permission for
the receipt ID before assigning the role. Preserve the supplier and PO restrictions.

Run from spikes/erpnext with the existing private configuration.

```bash
./test-access.sh
./verify-access.sh receipt MAT-PRE-2026-00001 PUR-ORD-2026-00001
```

The command checks identity and fetches the PO and receipt by ID using GET.
Exit 0 emits only the validated receipt projection. Exit 8 includes scenario
mismatches. This check expects the first delivery snapshot, including 80%
received and 0% billed. A later receipt or invoice requires a separate check.
The two GETs are independent reads. Rerun if an update occurs between them.

## ERP-04 — Invoice visibility and offline comparison

Run `./verify-access.sh invoices` to check whether the reader can see a
submitted invoice for the configured synthetic supplier. The GET requests
one result at most and prints no invoice IDs. Exit 4 indicates denied access.
An empty result only describes visible records. This probe cannot establish
prior billed quantities or link an invoice to a specific PO.

For the [offline demo](../../README.md), invoice.mock.json uses a simulated
draft invoice with po_detail referencing the PO row. The second receipt
fixture is also simulated.

## ERP-04 — Review a submitted, unpaid invoice

Give the reader the ProcureIQ Purchase Invoice Reader role with level 0 Read
only, scoped by a Purchase Invoice User Permission to the synthetic invoice.
Run from this directory with the local reader configuration.

```sh
./verify-access.sh match MAT-PRE-2026-00001 PUR-ORD-2026-00001 ACC-PINV-2026-00001
```

The arguments identify the receipt, order and invoice in that order.
Use this check after billing. The earlier receipt command deliberately
requires the pre-invoice snapshot (0% billed and To Bill).

In this single-line INR example the PO shows 80% received and 100% billed.
The receipt is Completed with 80 accepted. Its purchase_order_item and the
invoice's po_detail both reference the same PO row. The unpaid invoice bills
100 units at ₹50,000 each. The command reports 20 units and ₹10,00,000
for review. A successful exit means the fixture validated. Check
`review_required` for the discrepancy. The command only reads the three
specified records after checking identity. It cannot establish the full
billing history or place a payment hold.

## ERP-05 — Exception review

Run from `spikes/erpnext`. The offline demonstration uses the simulated
invoice and second receipt. It never touches the live queue.

```sh
python3 review.py demo
python3 -m unittest
./test-access.sh
```

For the live synthetic example, open a case from ERP-04 and inspect the queue.
Repeating the same check preserves the existing review.

```sh
invoice=ACC-PINV-2026-00001
python3 review.py open "$invoice" MAT-PRE-2026-00001 PUR-ORD-2026-00001
python3 review.py queue
python3 review.py history "$invoice"
```

Configure the local accounts once as described in [ERP-06](#erp-06--independent-approval).
Use the latest version from history for each decision. For example, an analyst
can claim version 1 and request delivery evidence.

```sh
python3 review.py claim "$invoice" 1 ana "Requested delivery evidence for 20 laptops"
```

Only the named reviewer can finish version 2. Choose one outcome.

- **Reject** with `python3 review.py reject "$invoice" 2 ana "Supplier confirmed only 80 shipped"`
  if the investigation supports that conclusion and the same discrepancy persists.
- **Resolve** with `python3 review.py resolve "$invoice" 2 ana "Verified remaining delivery" SECOND_RECEIPT_ID`
  after granting the reader access to the additional receipt. Replace the placeholder
  with its ERP ID. This spike expects distinct submitted Completed receipts for
  80 and 20 units against the same PO line, 100% received and billed, and the
  original unpaid invoice. This two-receipt path has synthetic test coverage only.

Both actions re-read ERPNext. A failed check leaves the case in review.
Terminal cases leave the active queue and remain in history. Rejection is
a local review decision. Neither outcome approves, cancels or pays an invoice.

The local SQLite journal in `.reviews/` records UTC time, reviewer label,
note, version and matching evidence per event. Use synthetic notes only.

## ERP-06 — Independent approval

Run `python3 review.py approval-demo` for a standalone simulation. It models
a submitted invoice using the offline fixture. No accounts or ERP access are needed.

For the persistent workflow, a trusted operator provisions one analyst and one
AP manager on a private workstation before the first claim. Use distinct
lowercase IDs and separate passphrases of at least 12 characters. Each person
enters their own passphrase at the prompt. Setup refuses to overwrite accounts.

```sh
python3 review.py setup ana sam 5000000
```

The final argument sets the manager's delegated limit in whole INR. This
example covers the full ₹50,00,000 invoice. The ₹10,00,000 discrepancy is
only the amount under investigation. No company-wide threshold is assumed.

After ERP-05 resolution, use the latest event version for each command.
The example assumes a case resolved at version 3. The resolving analyst
submits it and the manager inspects the evidence before deciding.

```sh
python3 review.py submit "$invoice" 3 ana "Reconciled both deliveries"
python3 review.py queue
python3 review.py history "$invoice"
python3 review.py approve "$invoice" 4 sam "Verified 100 accepted against 100 billed"
python3 review.py verify "$invoice" 5 sam
```

Alternatively, at version 4 the manager can run
`python3 review.py decline "$invoice" 4 sam "Supporting documents incomplete"`.
Decline ends this case. The journal retains the decision, actor, UTC timestamp,
reason and evidence. A second decision against the same version fails.

Submission, decision and explicit verification re-read the ERP records.
Changed match evidence or invoice modification time sends the case to
`NEEDS_REVIEW`. Claim it again and repeat reconciliation. Transport failures
block the operation. History alone cannot establish current validity.
Checks run on demand and cannot prevent concurrent changes inside ERPNext.
Older resolved snapshots without an invoice revision cannot authorize approval.

This single-company CLI assumes a trusted local operator. The account file
and SQLite journal are private to the OS user and excluded from Git. Anyone
with filesystem control can alter them or bypass the CLI. Queue and history
use OS file access. Production deployment would need a separate identity
service, tenant enforcement and protected audit storage. Approval records
a local decision only. No posting or payment is performed.

## ERP-07 — Simulated posting

Run `python3 review.py posting-demo` for the complete offline walkthrough.
The final two results should have the same `SIM-` reference and the ledger
count should be one. Run `python3 -m unittest test_posting` to check both
timeout scenarios, concurrent retries and transaction rollback.

### Persistent simulation

Start with an ERP-06 approval. Use its version from history and the approving
manager's account. The example assumes version 5 and the manager `sam`.
An open exception is ineligible. The local simulator never posts to ERPNext
or initiates payment. A new attempt uses the read-only ERP-04 match to
check both receipts and the approved invoice revision again.

```sh
invoice=ACC-PINV-2026-00001
key=demo-2026-00001-v5
python3 review.py post "$invoice" 5 sam "$key"
python3 review.py history "$invoice"
```

Choose one non-secret key per approval. Retain it across retries and restarts.
A retry with the same arguments returns the stored result without dispatching
again. The key cannot be reused for a different invoice or approval. A new
key cannot bypass a prior posting. Changed evidence sends the case back for
review. An unavailable evidence source blocks the attempt before dispatch.

### Recover from a timeout

To exercise recovery, append `--simulate-timeout after` or
`--simulate-timeout before` to the **first** post command for a fresh
approval. An unknown result appears in the queue. Reconcile with the same
key and original approval version, even though the history has advanced.

```sh
python3 review.py reconcile "$invoice" 5 sam "$key"
```

| Outcome | Meaning | Next action |
| --- | --- | --- |
| POSTING_UNKNOWN | The caller has no confirmation | Reconcile the original request |
| SIMULATED_POSTED | A local ledger entry exists | Retain its reference |
| NOT_POSTED | The simulator confirmed no entry | Review again and obtain fresh approval before using a new key |

Unknown and confirmed absent outcomes return exit code 2. Reconciliation
only inspects the simulated ledger. It cannot create a posting. The journal
records the actor, time, request key, evidence and result.

This single-company spike keeps requests, ledger entries and audit events in
one SQLite transaction. It serializes writers during evidence checks. The
two timeout modes model lost replies locally. A remote ERP would require its
own duplicate protection and authoritative reconciliation, since a local
transaction cannot cover a remote write.

## ERP-08 — End-to-end validation

From `spikes/erpnext` run the offline presentation with Python 3.

```sh
python3 end_to_end.py
```

The runner uses the existing ERP response validator, match calculation,
review journal, approval policy and posting simulator. It loads the sanitized
order and receipt, models the submitted invoice and billing progress in
memory, and adds a simulated second delivery. Reviewer identities are
synthetic. The demo bypasses interactive sign-in and exercises role checks.
Each run starts with an empty in-memory journal.

| Stage | What the audience should see |
| --- | --- |
| First receipt | 100 invoiced less 80 accepted leaves 20 units at ₹50,000 each. Posting is blocked. |
| Second receipt | The remaining 20 units reference the same order line. The difference falls to zero. |
| Authorization | The analyst and a manager below the full invoice limit are blocked. An independent manager approves ₹50,00,000. |
| Recovery | A lost acknowledgement leaves an uncertain result. Reconciliation finds the entry and replay returns its reference. |

### Include read-only ERPNext checks

With the local reader and ERP-04 data configured, run the following command.

```sh
python3 end_to_end.py --live
```

This checks identity, supplier access, the restricted company denial and
the original order, receipt and invoice. It expects invoice
`ACC-PINV-2026-00001` to remain unpaid with 80 accepted and 100 billed.
The live section stops at the open exception. The separate offline section
uses `PI-SIM-001` for resolution, approval and simulated posting.
Neither section changes the persistent review queue or ERP records.

The command exits nonzero on unexpected results. If the live data has
advanced beyond this example, use the offline command for presentations.
The live option never silently falls back to fixtures on a failed check.

### Run the regression suite

```sh
python3 -m unittest && ./test-access.sh
```

The shell suite uses a fake HTTP client and requires Bash and jq. The Python
suite also exercises invalid line references, authorization, stale evidence,
concurrent retries, rollback and both simulated timeout outcomes.

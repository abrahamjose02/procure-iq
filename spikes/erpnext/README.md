# ERP-01 — Verify one supplier read

This local Bash spike needs curl (tested with 8.14.1), jq (tested with 1.7.1)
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
2. **Supplier List → Add Supplier**. Set Supplier Name to **TechSource Solutions Pvt Ltd**,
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
denial. Other shapes fail closed. Confirm actual mappings during live testing.
The script performs one attempt per request. No retries or persistent sessions.

References: [Frappe REST](https://docs.frappe.io/framework/user/en/api/rest),
[roles](https://docs.frappe.io/erpnext/permissions),
[user permissions](https://docs.frappe.io/erpnext/user-permissions).

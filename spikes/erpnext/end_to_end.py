"""ERP-08: validate the procurement workflow without persistent writes."""
import argparse
from contextlib import closing
import json
import subprocess
import sys

from approval import Principal
from match_demo import load
from posting import post
from review import REASON, ROOT, history, journal, live, update

ORDER = "PUR-ORD-2026-00001"
RECEIPT = "MAT-PRE-2026-00001"
INVOICE = "ACC-PINV-2026-00001"
ANALYST = Principal("ana", "analyst")
MANAGER = Principal("sam", "manager", 5000000)


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def blocked(operation, reason):
    try:
        operation()
    except ValueError as error:
        if reason in str(error):
            return
        raise
    raise RuntimeError("Expected rejection: " + reason)


def snapshot(complete):
    """Model submitted documents, then use the same validator as live reads."""
    order = load("order.live.json")
    receipt = load("receipt.live.json")
    bill = load("invoice.mock.json")
    received = 100 if complete else 80
    order.update(per_received=received, per_billed=100)
    order["items"][0]["received_qty"] = received
    receipt["status"] = "Completed"
    bill.update(docstatus=1, status="Unpaid", is_paid=0, update_stock=0,
                outstanding_amount=bill["grand_total"], modified="2026-12-23 22:57:19")
    docs = [order, receipt, bill]
    args = [ORDER, order["supplier"], RECEIPT, bill["name"]]
    if complete:
        second = load("receipt.second.mock.json")
        second["status"] = "Completed"
        docs.append(second)
        args.append(second["name"])
    payload = "\0".join(json.dumps({"data": doc}) for doc in docs)
    output = subprocess.run([sys.executable, "-I", str(ROOT / "validate-order.py"), *args],
                            input=payload, text=True, capture_output=True, check=True)
    return json.loads(output.stdout)


def open_case(db, evidence):
    invoice = evidence["invoice"]
    check((evidence["ordered"], evidence["accepted"], evidence["invoiced"],
           evidence["excess_qty"], evidence["difference_inr"], evidence["review_required"])
          == (100, 80, 100, 20, 1000000, True), "Unexpected initial discrepancy")
    update(db, "open", invoice, "matcher", REASON, 0, lambda: evidence)
    blocked(lambda: post(db, invoice, 1, MANAGER, "premature", None), "approved invoice version")
    check(history(db, invoice)[-1]["state"] == "OPEN", "Exception should remain open")
    print(f"  {invoice}   100 ordered • 80 accepted • 100 invoiced")
    print("  OPEN   20 laptops • ₹10,00,000 under review • posting blocked")


def live_checks():
    print("ERPNext | Read-only checks", flush=True)
    script = str(ROOT / "verify-access.sh")
    subprocess.run([script, "read"], check=True)
    denied = subprocess.run([script, "denied"], text=True, capture_output=True)
    check(denied.returncode == 4 and "restricted HTTP 403" in denied.stdout.splitlines(),
          "Expected HTTP 403 for the restricted company")
    print("  Restricted company access denied (HTTP 403)", flush=True)
    with closing(journal(":memory:")) as db:
        open_case(db, live(RECEIPT, ORDER, INVOICE))


def workflow(db):
    print("Offline | Synthetic invoice and second delivery")
    first = snapshot(False)
    invoice = first["invoice"]
    open_case(db, first)

    def refresh():
        return snapshot(True)

    def act(action, version, user, reason):
        update(db, action, invoice, user.name, reason, version, refresh, user)

    act("claim", 1, ANALYST, "Check the remaining delivery")
    act("resolve", 2, ANALYST, "Verified the second receipt")
    cleared = json.loads(history(db, invoice)[-1]["evidence"])
    check(cleared["accepted"] == 100 and cleared["difference_inr"] == 0,
          "Second delivery did not clear the discrepancy")
    print("  RESOLVED   80 + 20 accepted • 100 invoiced • ₹0 difference")
    act("submit", 3, ANALYST, "Request independent approval")
    blocked(lambda: act("approve", 4, ANALYST, "Self-approval attempt"), "Self-approval")
    junior = Principal("junior", "manager", 4999999)
    blocked(lambda: act("approve", 4, junior, "Over limit"), "Manager authority")
    print("  BLOCKED   Self-approval and insufficient authority")
    act("approve", 4, MANAGER, "Both deliveries verified")
    print("  APPROVED   Independent manager • ₹50,00,000")

    args = (db, invoice, 5, MANAGER, "erp08-001", refresh)
    unknown = post(*args, timeout="after")
    check(unknown["outcome"] == "POSTING_UNKNOWN" and post(*args) == unknown,
          "Retry must preserve an uncertain result")
    print("  UNKNOWN   Simulated acknowledgement lost • retry held for reconciliation")
    confirmed = post(*args, reconcile=True)
    check(confirmed["outcome"] == "SIMULATED_POSTED" and confirmed["reference"]
          and post(*args) == confirmed, "Replay did not return the reconciled reference")
    ledger = db.execute("SELECT invoice, reference, total_inr FROM simulated_ledger").fetchall()
    check([tuple(row) for row in ledger] == [(invoice, confirmed["reference"], 5000000)],
          "Expected exactly one matching ledger entry")
    states = [row["state"] for row in history(db, invoice)]
    check(states == ["OPEN", "IN_REVIEW", "RESOLVED", "PENDING_APPROVAL", "APPROVED",
                     "POSTING_UNKNOWN", "SIMULATED_POSTED"], "Unexpected audit history")
    print("  RECONCILED   Replay returned the same reference • 1 simulated entry • 7 audit events")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Check local ERPNext first")
    args = parser.parse_args()
    if args.live:
        live_checks()
    with closing(journal(":memory:")) as db:
        workflow(db)
    print("PASS | No ERP writes or payments")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"FAIL | {error}")

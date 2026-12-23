"""Local review and approval journal for the single-line ERPNext spike."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess

from approval import Principal, authenticate, enroll, transition
from match_demo import compare, load
from posting import install, post

ROOT = Path(__file__).resolve().parent
STORE = ROOT / ".reviews" / "cases.sqlite3"
REASON = "Invoiced quantity exceeds accepted quantity"


def journal(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS events (
        invoice TEXT, version INTEGER, at TEXT, state TEXT, actor TEXT,
        note TEXT, evidence TEXT, PRIMARY KEY(invoice, version))""")
    install(db)
    return db


def history(db, invoice):
    return db.execute("SELECT * FROM events WHERE invoice=? ORDER BY version",
                      (invoice,)).fetchall()


def live(receipt, order, invoice, *second):
    result = subprocess.run(
        [str(ROOT / "verify-access.sh"), "match", receipt, order, invoice, *second],
        check=True, stdout=subprocess.PIPE, text=True)
    return json.loads(result.stdout)


def update(db, action, invoice, actor, note, version, fetch, user=None):
    if action != "open" and (user is None or actor != user.name or
            (action in ("claim", "resolve", "reject") and user.role != "analyst")):
        raise ValueError("Unauthorized reviewer")
    if not re.fullmatch(r"[A-Za-z0-9_.@-]{1,100}", actor):
        raise ValueError("Supply a reviewer name without spaces")
    if not note.strip() or not note.isprintable() or len(note) > 500:
        raise ValueError("Supply a short, single-line review note")
    with db:
        db.execute("BEGIN IMMEDIATE")
        events = history(db, invoice)
        if action == "open":
            evidence = fetch()
            if evidence["invoice"] != invoice or not evidence["review_required"]:
                raise ValueError("No matching exception")
            if events:
                if json.loads(events[-1]["evidence"]) != evidence:
                    raise ValueError("Evidence changed. Inspect the existing review")
                return
            state = "OPEN"
        else:
            if not events or len(events) != version:
                raise ValueError("Missing or stale review. Check history first")
            previous = events[-1]
            evidence = json.loads(previous["evidence"])
            if action == "claim" and previous["state"] in ("OPEN", "NEEDS_REVIEW"):
                state = "IN_REVIEW"
            elif (action in ("reject", "resolve") and previous["state"] == "IN_REVIEW"
                  and previous["actor"] == actor):
                fresh = fetch()
                for key in ("invoice", "order", "receipt", "ordered", "invoiced"):
                    if fresh[key] != evidence[key]:
                        raise ValueError("Review evidence no longer matches")
                if action == "reject":
                    if fresh != evidence:
                        raise ValueError("Recheck the changed discrepancy before rejection")
                    state = "REJECTED"
                else:
                    if fresh["review_required"] or fresh["excess_qty"] or fresh["difference_inr"]:
                        raise ValueError("The discrepancy is still open")
                    state = "RESOLVED"
                evidence = fresh
            elif action in ("submit", "approve", "decline", "verify") and user:
                try:
                    state = transition(action, events, user, fetch)
                except subprocess.CalledProcessError as error:
                    if error.returncode != 8:
                        raise
                    state = "NEEDS_REVIEW"
                if state is None:
                    return
                if state == "NEEDS_REVIEW":
                    note = "Evidence changed or failed validation during " + action
            else:
                raise ValueError("Invalid transition or reviewer")
        db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)",
                   (invoice, len(events) + 1, datetime.now(timezone.utc).isoformat(),
                    state, actor, note.strip(), json.dumps(evidence)))

    if state == "NEEDS_REVIEW":
        raise ValueError("Approval invalidated. Review the evidence again")


def show(db, invoice=None):
    if invoice:
        rows = history(db, invoice)
        if not rows:
            raise ValueError("Unknown invoice")
    else:
        rows = db.execute("""SELECT * FROM events e WHERE version =
            (SELECT MAX(version) FROM events WHERE invoice=e.invoice)
            AND state IN ('OPEN','IN_REVIEW','RESOLVED','PENDING_APPROVAL','NEEDS_REVIEW','POSTING_UNKNOWN') ORDER BY at""").fetchall()
        if not rows:
            print("No active reviews")
    for row in rows:
        event = dict(row)
        event["evidence"] = json.loads(event["evidence"])
        print(json.dumps(event, indent=2))


def demo(approval=False, posting=False):
    db = journal(":memory:")
    order, bill = load("order.live.json"), load("invoice.mock.json")
    if approval:
        bill["docstatus"] = 1
    receipts = [load("receipt.live.json")]
    invoice = bill["name"]

    def snapshot():
        accepted, excess, amount = compare(order, bill, receipts)
        return dict(invoice=invoice, order=order["name"], receipt=receipts[0]["name"],
                    **(dict(second_receipt=receipts[1]["name"], invoice_modified="2026-12-23 22:57:19",
                            total_inr=bill["grand_total"]) if approval and len(receipts) == 2 else {}),
                    ordered=order["total_qty"],
                    invoiced=bill["total_qty"], accepted=accepted, excess_qty=excess,
                    difference_inr=amount, review_required=excess > 0)

    print("Offline simulation • synthetic invoice and second delivery")
    update(db, "open", invoice, "matcher", REASON, 0, snapshot)
    analyst = Principal("analyst", "analyst")
    update(db, "claim", invoice, analyst.name, "Request proof of delivery for 20 laptops", 1, snapshot, analyst)
    receipts.append(load("receipt.second.mock.json"))
    update(db, "resolve", invoice, "analyst", "Second receipt accounts for all 20 laptops", 2, snapshot, analyst)
    if approval:
        manager = Principal("manager", "manager", 5000000)
        update(db, "submit", invoice, analyst.name, "Submit reconciled invoice", 3, snapshot, analyst)
        try:
            update(db, "approve", invoice, analyst.name, "Self-approval", 4, snapshot, analyst)
        except ValueError as error:
            print("Blocked:", error)
        update(db, "approve", invoice, manager.name, "Reviewed both receipts", 4, snapshot, manager)
        if posting:
            args = (db, invoice, 5, manager, "demo-001", snapshot)
            print("Simulated timeout:", post(*args, timeout="after")["outcome"])
            print("Reconciliation:", post(*args, reconcile=True))
            print("Replay:", post(*args))
            print("Simulated ledger entries:", db.execute("SELECT count(*) FROM simulated_ledger").fetchone()[0])
        for row in history(db, invoice):
            print(row["version"], row["state"], row["actor"], row["note"])
        return
    show(db, invoice)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("demo")
    commands.add_parser("approval-demo")
    commands.add_parser("posting-demo")
    for action in ("post", "reconcile"):
        cmd = commands.add_parser(action, help="Local simulation only")
        cmd.add_argument("invoice")
        cmd.add_argument("version", type=int, help="Original approval version")
        cmd.add_argument("actor")
        cmd.add_argument("key")
        if action == "post":
            cmd.add_argument("--simulate-timeout", choices=("before", "after"))
    setup = commands.add_parser("setup")
    setup.add_argument("analyst")
    setup.add_argument("manager")
    setup.add_argument("limit_inr", type=int)
    commands.add_parser("queue")
    for action in ("open", "history", "claim", "reject", "resolve", "submit", "approve", "decline", "verify"):
        cmd = commands.add_parser(action)
        cmd.add_argument("invoice")
        if action == "open":
            cmd.add_argument("receipt")
            cmd.add_argument("order")
        elif action != "history":
            cmd.add_argument("version", type=int)
            cmd.add_argument("actor")
            if action == "verify":
                cmd.set_defaults(note="Recheck approval")
            else:
                cmd.add_argument("note")
            if action == "resolve":
                cmd.add_argument("second_receipt")
    args = parser.parse_args()
    if args.action in ("demo", "approval-demo", "posting-demo"):
        return demo(args.action != "demo", args.action == "posting-demo")
    os.umask(0o077)
    STORE.parent.mkdir(exist_ok=True)
    accounts = STORE.parent / "accounts.json"
    if args.action == "setup":
        return enroll(accounts, args.analyst, args.manager, args.limit_inr)
    db = journal(STORE)
    if args.action == "queue":
        return show(db)
    if args.action == "open":
        update(db, "open", args.invoice, "matcher", REASON, 0,
               lambda: live(args.receipt, args.order, args.invoice))
    elif args.action != "history":
        user = authenticate(accounts, args.actor)

        def refresh():
            events = history(db, args.invoice)
            original = json.loads(events[0]["evidence"])
            extra = [args.second_receipt] if args.action == "resolve" else []
            if args.action in ("submit", "approve", "decline", "verify", "post"):
                extra = [json.loads(events[-1]["evidence"])["second_receipt"]]
            return live(original["receipt"], original["order"], args.invoice, *extra)

        if args.action in ("post", "reconcile"):
            response = post(db, args.invoice, args.version, user, args.key, refresh,
                            reconcile=args.action == "reconcile",
                            timeout=getattr(args, "simulate_timeout", None))
            print(json.dumps(response, indent=2))
            if response["outcome"] != "SIMULATED_POSTED":
                raise SystemExit(2)
            return
        update(db, args.action, args.invoice, args.actor, args.note, args.version, refresh, user)
    show(db, args.invoice)


if __name__ == "__main__":
    try:
        main()
    except (OSError, sqlite3.Error, subprocess.CalledProcessError, ValueError, KeyError) as error:
        raise SystemExit(f"Review failed: {error}")

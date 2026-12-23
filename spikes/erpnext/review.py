"""Local ERP-05 review journal for the single-line ERPNext spike."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess

from match_demo import compare, load

ROOT = Path(__file__).resolve().parent
STORE = ROOT / ".reviews" / "cases.sqlite3"
REASON = "Invoiced quantity exceeds accepted quantity"


def journal(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS events (
        invoice TEXT, version INTEGER, at TEXT, state TEXT, actor TEXT,
        note TEXT, evidence TEXT, PRIMARY KEY(invoice, version))""")
    return db


def history(db, invoice):
    return db.execute("SELECT * FROM events WHERE invoice=? ORDER BY version",
                      (invoice,)).fetchall()


def live(receipt, order, invoice, *second):
    result = subprocess.run(
        [str(ROOT / "verify-access.sh"), "match", receipt, order, invoice, *second],
        check=True, stdout=subprocess.PIPE, text=True)
    return json.loads(result.stdout)


def update(db, action, invoice, actor, note, version, fetch):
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
            if action == "claim" and previous["state"] == "OPEN":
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
            else:
                raise ValueError("Invalid transition or reviewer")
        db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)",
                   (invoice, len(events) + 1, datetime.now(timezone.utc).isoformat(),
                    state, actor, note.strip(), json.dumps(evidence)))


def show(db, invoice=None):
    if invoice:
        rows = history(db, invoice)
        if not rows:
            raise ValueError("Unknown invoice")
    else:
        rows = db.execute("""SELECT * FROM events e WHERE version =
            (SELECT MAX(version) FROM events WHERE invoice=e.invoice)
            AND state IN ('OPEN','IN_REVIEW') ORDER BY at""").fetchall()
        if not rows:
            print("No active reviews")
    for row in rows:
        event = dict(row)
        event["evidence"] = json.loads(event["evidence"])
        print(json.dumps(event, indent=2))


def demo():
    db = journal(":memory:")
    order, bill = load("order.live.json"), load("invoice.mock.json")
    receipts = [load("receipt.live.json")]
    invoice = bill["name"]

    def snapshot():
        accepted, excess, amount = compare(order, bill, receipts)
        return dict(invoice=invoice, order=order["name"], receipt=receipts[0]["name"],
                    receipts=[r["name"] for r in receipts], ordered=order["total_qty"],
                    invoiced=bill["total_qty"], accepted=accepted, excess_qty=excess,
                    difference_inr=amount, review_required=excess > 0)

    print("Offline simulation • draft invoice and simulated second delivery")
    update(db, "open", invoice, "matcher", REASON, 0, snapshot)
    update(db, "claim", invoice, "analyst", "Request proof of delivery for 20 laptops", 1, snapshot)
    receipts.append(load("receipt.second.mock.json"))
    update(db, "resolve", invoice, "analyst", "Second receipt accounts for all 20 laptops", 2, snapshot)
    show(db, invoice)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("demo")
    commands.add_parser("queue")
    for action in ("open", "history", "claim", "reject", "resolve"):
        cmd = commands.add_parser(action)
        cmd.add_argument("invoice")
        if action == "open":
            cmd.add_argument("receipt")
            cmd.add_argument("order")
        elif action != "history":
            cmd.add_argument("version", type=int)
            cmd.add_argument("actor")
            cmd.add_argument("note")
            if action == "resolve":
                cmd.add_argument("second_receipt")
    args = parser.parse_args()
    if args.action == "demo":
        return demo()
    os.umask(0o077)
    STORE.parent.mkdir(exist_ok=True)
    db = journal(STORE)
    if args.action == "queue":
        return show(db)
    if args.action == "open":
        update(db, "open", args.invoice, "matcher", REASON, 0,
               lambda: live(args.receipt, args.order, args.invoice))
    elif args.action != "history":
        def refresh():
            original = json.loads(history(db, args.invoice)[0]["evidence"])
            extra = [args.second_receipt] if args.action == "resolve" else []
            return live(original["receipt"], original["order"], args.invoice, *extra)

        update(db, args.action, args.invoice, args.actor, args.note, args.version, refresh)
    show(db, args.invoice)


if __name__ == "__main__":
    try:
        main()
    except (OSError, sqlite3.Error, subprocess.CalledProcessError, ValueError, KeyError) as error:
        raise SystemExit(f"Review failed: {error}")

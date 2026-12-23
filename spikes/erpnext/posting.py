"""Transactional, local-only posting simulator. No ERP write adapter."""
from datetime import datetime, timezone
import json
import re
import subprocess
import uuid

from approval import transition


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS posting_requests (
        request_key TEXT PRIMARY KEY, invoice TEXT NOT NULL, approval INTEGER NOT NULL,
        actor TEXT NOT NULL, outcome TEXT NOT NULL, UNIQUE(invoice, approval))""")
    db.execute("""CREATE TABLE IF NOT EXISTS simulated_ledger (
        invoice TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL,
        reference TEXT UNIQUE NOT NULL, total_inr INTEGER NOT NULL, at TEXT NOT NULL)""")


def record(db, previous, state, user, key, reason):
    db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)",
               (previous["invoice"], previous["version"] + 1,
                datetime.now(timezone.utc).isoformat(), state, user.name,
                f"{reason} (key {key})", previous["evidence"]))


def result(db, key):
    row = db.execute("""SELECT r.invoice, r.approval, r.request_key, r.outcome,
                        CASE WHEN r.outcome='SIMULATED_POSTED' THEN l.reference END AS reference
                        FROM posting_requests r LEFT JOIN simulated_ledger l
                        ON l.request_key=r.request_key WHERE r.request_key=?""", (key,)).fetchone()
    return dict(row)


def post(db, invoice, version, user, key, fetch, *, reconcile=False, timeout=None):
    """Version always identifies the original approval, including on replay."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}", key):
        raise ValueError("Supply a non-secret posting key of 1 to 100 letters, digits, _ or -")
    if timeout not in (None, "before", "after") or (reconcile and timeout):
        raise ValueError("Invalid simulation mode")
    with db:
        db.execute("BEGIN IMMEDIATE")
        events = db.execute("SELECT * FROM events WHERE invoice=? ORDER BY version",
                            (invoice,)).fetchall()
        if not 1 <= version <= len(events) or events[version - 1]["state"] != "APPROVED":
            raise ValueError("An approved invoice version is required")
        approval = events[version - 1]
        amount = json.loads(approval["evidence"])["total_inr"]
        if (user.role != "manager" or user.name != approval["actor"]
                or type(user.limit) is not int or user.limit < amount):
            raise ValueError("Only the authorized approving manager can simulate posting")
        request = db.execute("SELECT * FROM posting_requests WHERE request_key=?", (key,)).fetchone()
        if request:
            if (request["invoice"], request["approval"], request["actor"]) != (invoice, version, user.name):
                raise ValueError("Posting key already bound to a different request")
            if not reconcile or request["outcome"] != "POSTING_UNKNOWN":
                return result(db, key)
            if events[-1]["state"] != "POSTING_UNKNOWN":
                raise ValueError("Inconsistent posting history")
            # Reconciliation is a lookup only. Never dispatch another posting.
            entry = db.execute("SELECT * FROM simulated_ledger WHERE invoice=?", (invoice,)).fetchone()
            if entry and (entry["request_key"] != key or entry["total_inr"] != amount):
                raise ValueError("Conflicting simulated ledger entry")
            outcome = "SIMULATED_POSTED" if entry else "NOT_POSTED"
            db.execute("UPDATE posting_requests SET outcome=? WHERE request_key=?", (outcome, key))
            record(db, events[-1], outcome if entry else "NEEDS_REVIEW", user, key,
                   "Reconciled " + (entry["reference"] if entry else "without a ledger entry"))
            return result(db, key)

        if reconcile or len(events) != version:
            raise ValueError("Unknown posting request or stale approval")
        try:
            changed = transition("verify", events, user, fetch)
        except subprocess.CalledProcessError as error:
            if error.returncode != 8:
                raise
            changed = "NEEDS_REVIEW"
        if changed:
            record(db, approval, "NEEDS_REVIEW", user, key, "Posting blocked by evidence validation")
        else:
            outcome = "POSTING_UNKNOWN" if timeout else "SIMULATED_POSTED"
            db.execute("INSERT INTO posting_requests VALUES (?,?,?,?,?)",
                       (key, invoice, version, user.name, outcome))
            if timeout != "before":
                reference = "SIM-" + uuid.uuid4().hex
                db.execute("INSERT INTO simulated_ledger VALUES (?,?,?,?,?)",
                           (invoice, key, reference, amount, datetime.now(timezone.utc).isoformat()))
            record(db, approval, outcome, user, key,
                   "Simulated timeout. Reconcile before proceeding" if timeout else reference)
            return result(db, key)
    # Commit the invalidation even though the command fails.
    raise ValueError("Approval invalidated. Review the evidence again")

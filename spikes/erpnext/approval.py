"""Local approval policy for the single-company ERPNext demonstration."""
from dataclasses import dataclass
from getpass import getpass
import hashlib
import hmac
import json
import os
import re


@dataclass(frozen=True)
class Principal:
    name: str
    role: str
    limit: int = 0


def derive(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600000).hex()


def enroll(path, analyst, manager, limit):
    if path.exists():
        raise ValueError("Local accounts already configured")
    if (analyst == manager or limit <= 0 or
            not all(re.fullmatch("[a-z][a-z0-9_.-]{0,63}", name)
                    for name in (analyst, manager))):
        raise ValueError("Use distinct lowercase account IDs and a positive INR limit")
    accounts = {}
    for name, role in ((analyst, "analyst"), (manager, "manager")):
        password = getpass(f"New passphrase for {name}: ")
        if len(password) < 12 or password != getpass("Repeat passphrase: "):
            raise ValueError("Use matching passphrases of at least 12 characters")
        if name == manager:
            first = accounts[analyst]
            if hmac.compare_digest(derive(password, first["salt"]), first["digest"]):
                raise ValueError("Use different passphrases")
        salt = os.urandom(16).hex()
        accounts[name] = dict(role=role, limit=limit if role == "manager" else 0,
                              salt=salt, digest=derive(password, salt))
    with path.open("x") as out:
        json.dump(accounts, out)


def authenticate(path, name):
    if not path.exists():
        raise ValueError("Run review.py setup first")
    account = json.loads(path.read_text()).get(name)
    if not account or not hmac.compare_digest(
            derive(getpass(f"Passphrase for {name}: "), account["salt"]), account["digest"]):
        raise ValueError("Authentication failed")
    return Principal(name, account["role"], account["limit"])


def transition(action, events, user, fetch):
    previous = events[-1]
    evidence = json.loads(previous["evidence"])
    state = previous["state"]
    if action == "submit":
        if state != "RESOLVED" or user.role != "analyst" or user.name != previous["actor"]:
            raise ValueError("Only the resolving analyst can submit a cleared review")
        target = "PENDING_APPROVAL"
    elif action in ("approve", "decline"):
        if state != "PENDING_APPROVAL":
            raise ValueError("No pending approval")
        if user.name.casefold() in {e["actor"].casefold() for e in events
                                   if e["state"] in ("IN_REVIEW", "RESOLVED", "PENDING_APPROVAL")}:
            raise ValueError("Self-approval is prohibited")
        amount = evidence.get("total_inr")
        if (user.role != "manager" or type(user.limit) is not int
                or type(amount) is not int or user.limit < amount):
            raise ValueError("Manager authority for the full INR 5,000,000 is required")
        target = "APPROVED" if action == "approve" else "DECLINED"
    elif action == "verify" and state == "APPROVED" and user.role in ("analyst", "manager"):
        target = None
    else:
        raise ValueError("Invalid approval transition")
    if (evidence.get("review_required") is not False or evidence.get("difference_inr") != 0
            or evidence.get("excess_qty") != 0 or not evidence.get("invoice_modified")
            or not evidence.get("second_receipt") or evidence.get("total_inr") != 5000000
            or evidence.get("invoice") != previous["invoice"]
            or not evidence.get("ordered") == evidence.get("accepted") == evidence.get("invoiced") == 100):
        raise ValueError("Missing or uncleared invoice evidence")
    if fetch() != evidence:
        return "NEEDS_REVIEW"
    return target

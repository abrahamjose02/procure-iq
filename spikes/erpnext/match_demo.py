"""Offline quantity comparison for the synthetic single-line INR order."""
import json
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def compare(order, invoice, receipts):
    line, = order["items"]
    bill, = invoice["items"]
    if (invoice["doctype"] != "Purchase Invoice" or invoice["is_return"] != 0
            or invoice["docstatus"] not in (0, 1)
            or order["docstatus"] != 1 or order["doctype"] != "Purchase Order"):
        raise ValueError("Invalid order or invoice")
    seen = set()
    accepted = 0
    for doc in [invoice, *receipts]:
        row, = doc["items"]
        link = "po_detail" if doc is invoice else "purchase_order_item"
        if (any(doc[k] != order[k] for k in ("company", "supplier", "currency"))
                or row["purchase_order"] != order["name"] or row[link] != line["name"]
                or any(row[k] != line[k] for k in ("item_code", "uom", "rate"))
                or type(row["qty"]) is not int or row["qty"] <= 0
                or row["amount"] != row["qty"] * line["rate"]):
            raise ValueError("Unmatched or invalid item")
        if doc is invoice:
            continue
        if (doc["doctype"] != "Purchase Receipt" or doc["docstatus"] != 1
                or doc["is_return"] or doc["name"] in seen or row["parent"] != doc["name"]
                or row["qty"] + row["rejected_qty"] != row["received_qty"]
                or row["rejected_qty"] < 0):
            raise ValueError("Invalid or duplicate receipt")
        seen.add(doc["name"])
        accepted += row["qty"]
    if accepted > line["qty"] or bill["qty"] > line["qty"]:
        raise ValueError("Order quantity exceeded")
    excess = max(0, bill["qty"] - accepted)
    return accepted, excess, excess * line["rate"]


def load(name):
    return json.loads((FIXTURES / name).read_text())["data"]


if __name__ == "__main__":
    order = load("order.live.json")
    invoice = load("invoice.mock.json")
    receipts = [load("receipt.live.json")]
    print("Offline example with a simulated invoice for 100 laptops")
    for stage, batch in [("First delivery", receipts),
                         ("With simulated second delivery", receipts + [load("receipt.second.mock.json")])]:
        accepted, excess, amount = compare(order, invoice, batch)
        print(f"{stage}: {accepted} accepted, {excess} excess invoiced, INR {amount:,} difference")

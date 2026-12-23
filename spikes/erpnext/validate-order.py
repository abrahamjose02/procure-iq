"""Check the synthetic order and optional receipt and invoice. Emit only approved fixture fields."""
import json
import re
import sys
from decimal import Decimal, DecimalException


def require(condition, field):
    if not condition:
        sys.exit("Unexpected procurement field: " + field)


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate key")
        result[key] = value
    return result


def check_fields(record, expected):
    require(isinstance(record, dict), "object")
    for field, value in expected.items():
        actual = record.get(field)
        if isinstance(value, int):
            require(isinstance(actual, Decimal) and actual.is_finite(), field)
        require(actual == value, field)


def validate(order, order_id, supplier):
    header = {
        "doctype": "Purchase Order", "name": order_id, "docstatus": 1,
        "company": "Apex Manufacturing Pvt Ltd", "supplier": supplier,
        "currency": "INR", "total_qty": 100, "total_taxes_and_charges": 0,
        "net_total": 5000000, "grand_total": 5000000,
    }
    check_fields(order, header)
    items = order.get("items")
    require(isinstance(items, list) and len(items) == 1, "items")
    line = items[0]
    expected = {
        "doctype": "Purchase Order Item", "parent": order_id,
        "parenttype": "Purchase Order", "parentfield": "items", "idx": 1,
        "item_code": "LAPTOP-001", "uom": "Nos", "qty": 100,
        "rate": 50000, "amount": 5000000, "net_amount": 5000000,
    }
    check_fields(line, expected)
    line_id = line.get("name")
    require(isinstance(line_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,140}", line_id),
            "line name")
    require(line["qty"] * line["rate"] == line["amount"] == order["net_total"],
            "line reconciliation")
    # Normalize verified numbers to integers for this whole-rupee fixture.
    return {"data": {**header, "items": [{**expected, "name": line_id}]}}


def validate_receipt(receipt, receipt_id, order, billed=0, qty=80, received=80):
    line = order["items"][0]
    check_fields(order, {"per_received": received, "per_billed": billed})
    check_fields(line, {"received_qty": received})
    header = {
        "doctype": "Purchase Receipt", "name": receipt_id, "docstatus": 1,
        "is_return": 0, "status": "Completed" if billed else "To Bill", "total_qty": qty,
        "company": order["company"], "supplier": order["supplier"],
        "currency": order["currency"], "total_taxes_and_charges": 0,
        "net_total": qty * 50000, "grand_total": qty * 50000,
    }
    check_fields(receipt, header)
    items = receipt.get("items")
    require(isinstance(items, list) and len(items) == 1, "receipt items")
    row = items[0]
    fields = {
        "doctype": "Purchase Receipt Item", "parent": receipt_id,
        "parenttype": "Purchase Receipt", "parentfield": "items", "idx": 1,
        "purchase_order": order["name"], "purchase_order_item": line["name"],
        "item_code": line["item_code"], "uom": line["uom"], "warehouse": "Stores - AMPL",
        "received_qty": qty, "qty": qty, "rejected_qty": 0, "rate": 50000,
        "amount": qty * 50000, "net_amount": qty * 50000,
    }
    check_fields(row, fields)
    name = row.get("name")
    require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,140}", name),
            "receipt line name")
    require(row["qty"] * row["rate"] == row["amount"] == receipt["net_total"],
            "receipt reconciliation")
    return {"data": {**header, "items": [{**fields, "name": name}]}}


def match(order, receipt, invoice, invoice_id, second=None):
    # Isolated mode excludes the script directory from Python's import path.
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from match_demo import compare

    line = order["items"][0]
    header = {key: order[key] for key in (
        "company", "supplier", "currency", "total_qty", "total_taxes_and_charges",
        "net_total", "grand_total")}
    header.update(doctype="Purchase Invoice", name=invoice_id, docstatus=1,
                  is_return=0, update_stock=0, is_paid=0, status="Unpaid",
                  outstanding_amount=order["grand_total"])
    check_fields(invoice, header)
    items = invoice.get("items")
    require(isinstance(items, list) and len(items) == 1, "invoice items")
    row = {key: line[key] for key in (
        "item_code", "uom", "qty", "rate", "amount", "net_amount")}
    row.update(doctype="Purchase Invoice Item", parent=invoice_id,
               parenttype="Purchase Invoice", parentfield="items", idx=1,
               purchase_order=order["name"], po_detail=line["name"])
    check_fields(items[0], row)
    for key, expected in (("purchase_receipt", receipt["name"]),
                          ("pr_detail", receipt["items"][0]["name"])):
        require(items[0].get(key) in (None, "", expected), key)
    receipts = [receipt]
    if second:
        require(second["items"][0]["name"] != receipt["items"][0]["name"], "duplicate row")
        modified = invoice.get("modified")
        require(isinstance(modified, str) and re.fullmatch(
            r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(\.\d{1,6})?", modified), "invoice modified")
        receipts.append(second)
    accepted, excess, amount = compare(order, dict(header, items=[row]), receipts)
    return {"order": order["name"], "receipt": receipt["name"], "invoice": invoice_id,
            **({"second_receipt": second["name"], "invoice_modified": modified,
                "total_inr": header["grand_total"], "order_line": line["name"]} if second else {}),
            "ordered": line["qty"], "accepted": accepted, "invoiced": row["qty"],
            "excess_qty": excess, "difference_inr": amount, "review_required": excess > 0}


def parse(raw):
    payload = json.loads(raw, parse_int=Decimal, parse_float=Decimal,
                         parse_constant=Decimal, object_pairs_hook=unique_fields)
    require(isinstance(payload, dict), "envelope")
    return payload.get("data")


if __name__ == "__main__":
    try:
        # NUL separates the JSON documents without reformatting decimals.
        parts = sys.stdin.read().split("\0")
        require(len(parts) == len(sys.argv) - 2, "document count")
        order = parse(parts[0])
        result = validate(order, *sys.argv[1:3])
        require(1 <= len(parts) <= 4, "document count")
        if len(parts) >= 3:
            second = None
            if len(parts) == 4:
                require(sys.argv[5] != sys.argv[3], "duplicate receipt")
                second = validate_receipt(parse(parts[3]), sys.argv[5], order,
                                          billed=100, qty=20, received=100)["data"]
            receipt = validate_receipt(parse(parts[1]), sys.argv[3], order,
                                       billed=100, received=100 if second else 80)
            result = match(result["data"], receipt["data"], parse(parts[2]), sys.argv[4], second)
        elif len(parts) == 2:
            result = validate_receipt(parse(parts[1]), sys.argv[3], order)
        print(json.dumps(result, indent=2))
    except (ValueError, DecimalException, RecursionError):
        sys.exit("Invalid procurement payload")

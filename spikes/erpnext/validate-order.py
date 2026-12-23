"""Check the synthetic order and optional ERP-03 receipt. Emit only approved fixture fields."""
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


def validate_receipt(receipt, receipt_id, order):
    line = order["items"][0]
    check_fields(order, {"per_received": 80, "per_billed": 0})
    check_fields(line, {"received_qty": 80})
    header = {
        "doctype": "Purchase Receipt", "name": receipt_id, "docstatus": 1,
        "is_return": 0, "status": "To Bill", "total_qty": 80,
        "company": order["company"], "supplier": order["supplier"],
        "currency": order["currency"], "total_taxes_and_charges": 0,
        "net_total": 4000000, "grand_total": 4000000,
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
        "received_qty": 80, "qty": 80, "rejected_qty": 0, "rate": 50000,
        "amount": 4000000, "net_amount": 4000000,
    }
    check_fields(row, fields)
    name = row.get("name")
    require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,140}", name),
            "receipt line name")
    require(row["qty"] * row["rate"] == row["amount"] == receipt["net_total"],
            "receipt reconciliation")
    return {"data": {**header, "items": [{**fields, "name": name}]}}


def parse(raw):
    payload = json.loads(raw, parse_int=Decimal, parse_float=Decimal,
                         parse_constant=Decimal, object_pairs_hook=unique_fields)
    require(isinstance(payload, dict), "envelope")
    return payload.get("data")


if __name__ == "__main__":
    try:
        # NUL separates the two JSON documents without reformatting decimals.
        parts = sys.stdin.read().split("\0")
        require(len(parts) == len(sys.argv) - 2, "document count")
        order = parse(parts[0])
        result = validate(order, *sys.argv[1:3])
        if len(parts) == 2:
            result = validate_receipt(parse(parts[1]), sys.argv[3], order)
        print(json.dumps(result, indent=2))
    except (ValueError, DecimalException, RecursionError):
        sys.exit("Invalid procurement payload")

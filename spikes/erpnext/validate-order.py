"""Check the single synthetic ERP-02 order. Emit only approved fixture fields."""
import json
import re
import sys
from decimal import Decimal, DecimalException


def require(condition, field):
    if not condition:
        sys.exit("Unexpected order field: " + field)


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


if __name__ == "__main__":
    try:
        payload = json.load(sys.stdin, parse_int=Decimal, parse_float=Decimal,
                            parse_constant=Decimal, object_pairs_hook=unique_fields)
        require(isinstance(payload, dict), "envelope")
        result = validate(payload.get("data"), *sys.argv[1:])
        print(json.dumps(result, indent=2))
    except (ValueError, DecimalException, RecursionError):
        sys.exit("Invalid purchase order payload")

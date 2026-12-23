import unittest

from match_demo import compare, load


class ReceiptMatching(unittest.TestCase):
    def setUp(self):
        self.order = load("order.live.json")
        self.invoice = load("invoice.mock.json")
        self.first = load("receipt.live.json")
        self.second = load("receipt.second.mock.json")

    def test_partial(self):
        self.assertEqual(compare(self.order, self.invoice, [self.first]), (80, 20, 1000000))

    def test_completed(self):
        self.assertEqual(compare(self.order, self.invoice, [self.second, self.first]), (100, 0, 0))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            compare(self.order, self.invoice, [self.first, self.first])

    def test_invoice_line(self):
        self.invoice["items"][0]["po_detail"] = "other"
        with self.assertRaises(ValueError):
            compare(self.order, self.invoice, [self.first])

    def test_draft_receipt(self):
        self.second["docstatus"] = 0
        with self.assertRaises(ValueError):
            compare(self.order, self.invoice, [self.first, self.second])

    def test_rejected_units(self):
        self.second["items"][0].update(qty=19, rejected_qty=1, amount=950000)
        self.assertEqual(compare(self.order, self.invoice, [self.first, self.second]), (99, 1, 50000))

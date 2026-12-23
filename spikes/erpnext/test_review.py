from approval import Principal
import json
import unittest
from unittest.mock import Mock

from review import history, journal, update


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.db = journal(":memory:")
        self.addCleanup(self.db.close)
        self.snapshot = dict(invoice="PI", receipt="PR", order="PO", ordered=100,
                             invoiced=100, accepted=80, excess_qty=20,
                             difference_inr=1000000, review_required=True)
        self.fetch = Mock(return_value=self.snapshot)
        self.act("open", 0)

    def act(self, action, version, actor="Ana", note="Reviewed delivery"):
        update(self.db, action, "PI", actor, note, version, self.fetch, Principal(actor, "analyst"))

    def test_repeat_and_stale(self):
        self.act("open", 0)
        self.act("claim", 1)
        with self.assertRaises(ValueError):
            self.act("claim", 1, "Ben")
        self.assertEqual(len(history(self.db, "PI")), 2)

    def test_rejection(self):
        with self.assertRaises(ValueError):
            self.act("reject", 1)
        self.act("claim", 1)
        with self.assertRaises(ValueError):
            self.act("reject", 2, "Ben")
        with self.assertRaises(ValueError):
            self.act("reject", 2, note=" ")
        self.act("reject", 2)
        self.assertEqual(history(self.db, "PI")[-1]["state"], "REJECTED")
        with self.assertRaises(ValueError):
            self.act("claim", 3)

    def test_unavailable_or_mismatched(self):
        self.act("claim", 1)
        with self.assertRaises(ValueError):
            self.act("resolve", 2)
        self.fetch.return_value = dict(self.snapshot, order="OTHER")
        with self.assertRaises(ValueError):
            self.act("reject", 2)
        self.fetch.side_effect = OSError
        with self.assertRaises(OSError):
            self.act("resolve", 2)
        self.assertEqual(len(history(self.db, "PI")), 2)

    def test_resolution_preserves_history(self):
        self.act("claim", 1)
        self.fetch.return_value = dict(self.snapshot, accepted=100, excess_qty=0,
                                       difference_inr=0, review_required=False,
                                       second_receipt="PR2")
        self.act("resolve", 2)
        rows = history(self.db, "PI")
        self.assertEqual(rows[-1]["state"], "RESOLVED")
        self.assertEqual(json.loads(rows[0]["evidence"]), self.snapshot)
        self.assertEqual(json.loads(rows[-1]["evidence"]), self.fetch.return_value)

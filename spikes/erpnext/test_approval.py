import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from approval import Principal, authenticate, enroll
from review import history, journal, update

ANA = Principal("ana", "analyst")
SAM = Principal("sam", "manager", 5000000)


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        self.db = journal(":memory:")
        self.addCleanup(self.db.close)
        self.first = dict(invoice="PI", order="PO", receipt="PR", ordered=100, accepted=80,
                          invoiced=100, review_required=True, difference_inr=1000000, excess_qty=20)
        self.clear = dict(self.first, accepted=100, review_required=False, difference_inr=0,
                          excess_qty=0, invoice_modified="v1", second_receipt="PR2", total_inr=5000000)
        self.fetch = Mock(return_value=self.first)
        self.act("open", 0)

    def act(self, action, version, user=ANA):
        update(self.db, action, "PI", user.name, "Checked receipts", version, self.fetch, user)

    def pending(self):
        self.act("claim", 1)
        self.fetch.return_value = self.clear
        self.act("resolve", 2)
        self.act("submit", 3)

    def state(self):
        return history(self.db, "PI")[-1]["state"]

    def test_open_and_rejected_blocked(self):
        with self.assertRaises(ValueError):
            self.act("submit", 1)
        with self.assertRaises(ValueError):
            self.act("claim", 1, SAM)
        self.act("claim", 1)
        self.act("reject", 2)
        with self.assertRaises(ValueError):
            self.act("approve", 3, SAM)
        self.assertEqual(self.state(), "REJECTED")

    def test_authority(self):
        self.pending()
        for user in (ANA, Principal("ANA", "manager", 5000000),
                     Principal("admin", "admin", 5000000), Principal("sam", "manager", 4999999)):
            with self.subTest(user=user), self.assertRaises(ValueError):
                self.act("approve", 4, user)
        self.assertEqual(self.state(), "PENDING_APPROVAL")

    def test_one_decision_per_version(self):
        self.pending()
        self.act("approve", 4, SAM)
        with self.assertRaises(ValueError):
            self.act("decline", 4, SAM)
        self.act("verify", 5)
        self.assertEqual(len(history(self.db, "PI")), 5)
        self.assertEqual(self.state(), "APPROVED")

    def test_decline(self):
        self.pending()
        self.act("decline", 4, SAM)
        with self.assertRaises(ValueError):
            self.act("approve", 5, SAM)
        self.assertEqual(self.state(), "DECLINED")

    def test_outage_and_changed_evidence(self):
        self.pending()
        self.fetch.side_effect = subprocess.CalledProcessError(6, "match")
        with self.assertRaises(subprocess.CalledProcessError):
            self.act("approve", 4, SAM)
        self.assertEqual(self.state(), "PENDING_APPROVAL")
        self.fetch.side_effect = None
        self.fetch.return_value = dict(self.clear, invoice_modified="v2")
        with self.assertRaises(ValueError):
            self.act("approve", 4, SAM)
        self.assertEqual(self.state(), "NEEDS_REVIEW")
        self.act("claim", 5)
        self.act("resolve", 6)
        self.act("submit", 7)
        self.act("approve", 8, SAM)

    def test_invalid_after_approval(self):
        self.pending()
        self.act("approve", 4, SAM)
        self.fetch.side_effect = subprocess.CalledProcessError(8, "match")
        with self.assertRaises(ValueError):
            self.act("verify", 5)
        self.assertEqual(self.state(), "NEEDS_REVIEW")

    def test_local_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "accounts"
            with patch("approval.getpass", side_effect=["demo analyst"]*2 + ["demo manager"]*3):
                enroll(path, "ana", "sam", SAM.limit)
                self.assertEqual(authenticate(path, "sam"), SAM)
            with patch("approval.getpass", return_value="wrong"), self.assertRaises(ValueError):
                authenticate(path, "sam")
            with self.assertRaises(ValueError):
                enroll(path, "ana", "sam", 9999999)

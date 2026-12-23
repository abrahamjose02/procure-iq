import sqlite3
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock

from approval import Principal
from posting import post
from review import history, journal, update


class PostingTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "cases.db"
        self.db = journal(self.path)
        self.addCleanup(self.db.close)
        self.manager = Principal("sam", "manager", 5000000)
        self.fetch = self.approve("PI")

    def approve(self, invoice):
        analyst = Principal("ana", "analyst")
        first = dict(invoice=invoice, receipt="PR", order="PO", ordered=100, accepted=80,
                     invoiced=100, excess_qty=20, difference_inr=1000000, review_required=True)
        clear = dict(first, second_receipt="PR2", invoice_modified="v1", total_inr=5000000,
                     accepted=100, excess_qty=0, difference_inr=0, review_required=False)
        for version, action in enumerate(("open", "claim", "resolve", "submit", "approve")):
            user = self.manager if action == "approve" else analyst
            update(self.db, action, invoice, user.name, "Fixture review", version,
                   lambda: first if version < 2 else clear, user)
        return Mock(return_value=clear)

    def send(self, key="demo", **options):
        return post(self.db, "PI", 5, self.manager, key, self.fetch, **options)

    def count(self):
        return self.db.execute("SELECT count(*) FROM simulated_ledger").fetchone()[0]

    def test_retry_after_restart(self):
        receipt = self.send()
        self.assertTrue(receipt["reference"].startswith("SIM-"))
        self.db.close()
        self.db = journal(self.path)
        self.addCleanup(self.db.close)
        self.assertEqual(self.send(), receipt)
        self.fetch.assert_called_once()
        self.assertEqual(len(history(self.db, "PI")), 6)
        self.assertEqual(self.count(), 1)
        with self.assertRaises(ValueError):
            self.send("replacement")

    def test_no_key_or_authority_or_approval(self):
        with self.assertRaises(ValueError):
            self.send("")
        for version, user in [(4, self.manager), (5, Principal("ana", "analyst")),
                              (5, Principal("sam", "manager", 4999999)),
                              (5, Principal("other", "manager", 5000000))]:
            with self.assertRaises(ValueError):
                post(self.db, "PI", version, user, "demo", self.fetch)
        self.fetch.assert_not_called()
        self.assertEqual(self.count(), 0)

    def test_key_cannot_move_between_invoices(self):
        self.send()
        other = self.approve("PI2")
        with self.assertRaises(ValueError):
            post(self.db, "PI2", 5, self.manager, "demo", other)
        self.assertEqual(self.count(), 1)

    def test_lost_acknowledgement(self):
        unknown = self.send(timeout="after")
        self.assertEqual(unknown["outcome"], "POSTING_UNKNOWN")
        self.assertIsNone(unknown["reference"])
        self.assertEqual(self.send(), unknown)
        with self.assertRaises(ValueError):
            self.send("new")
        with self.assertRaises(ValueError):
            self.send("new", reconcile=True)
        confirmed = self.send(reconcile=True)
        self.assertEqual(confirmed["outcome"], "SIMULATED_POSTED")
        self.assertEqual(confirmed, self.send(reconcile=True))
        self.assertEqual(confirmed, self.send())
        self.fetch.assert_called_once()
        self.assertEqual(self.count(), 1)

    def test_timeout_before_entry_requires_new_review(self):
        self.send(timeout="before")
        self.assertEqual(self.send(reconcile=True)["outcome"], "NOT_POSTED")
        self.assertEqual(history(self.db, "PI")[-1]["state"], "NEEDS_REVIEW")
        self.assertEqual(self.send()["outcome"], "NOT_POSTED")
        self.assertEqual(self.count(), 0)

    def test_outage_then_changed_revision(self):
        self.fetch.side_effect = subprocess.CalledProcessError(6, "match")
        with self.assertRaises(subprocess.CalledProcessError):
            self.send()
        self.assertEqual(history(self.db, "PI")[-1]["state"], "APPROVED")
        self.fetch.side_effect = None
        self.fetch.return_value["invoice_modified"] = "v2"
        with self.assertRaises(ValueError):
            self.send()
        self.assertEqual(history(self.db, "PI")[-1]["state"], "NEEDS_REVIEW")
        self.assertEqual(self.count(), 0)

    def test_journal_failure_rolls_back_ledger_and_key(self):
        self.db.execute("""CREATE TRIGGER interrupt BEFORE INSERT ON events
                           BEGIN SELECT RAISE(ABORT, 'interrupted'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.send()
        self.assertEqual(self.count(), 0)
        self.db.execute("DROP TRIGGER interrupt")
        self.assertEqual(self.send()["outcome"], "SIMULATED_POSTED")

    def test_concurrent_retries(self):
        gate = Barrier(2)

        def worker():
            db = journal(self.path)
            try:
                gate.wait(timeout=5)
                return post(db, "PI", 5, self.manager, "demo", self.fetch)
            finally:
                db.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(worker) for _ in range(2)]
            self.assertEqual(futures[0].result(), futures[1].result())
        self.fetch.assert_called_once()
        self.assertEqual(self.count(), 1)

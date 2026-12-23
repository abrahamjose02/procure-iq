import io
import subprocess
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import end_to_end as demo
from review import journal


class EndToEndTests(unittest.TestCase):
    def setUp(self):
        self.db = journal(":memory:")
        self.addCleanup(self.db.close)
        output = redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def test_offline_workflow(self):
        with patch.object(demo, "live", side_effect=AssertionError("Unexpected ERP read")):
            demo.workflow(self.db)
        self.assertEqual(self.db.execute("SELECT count(*) FROM posting_requests").fetchone()[0], 1)
        self.assertEqual(self.db.execute("SELECT sum(total_inr) FROM simulated_ledger").fetchone()[0],
                         5000000)

    def test_unexpected_permission_failure_is_not_a_pass(self):
        denied = subprocess.CompletedProcess([], 4, stdout="identity HTTP 403\n")
        with patch.object(demo.subprocess, "run", return_value=denied), self.assertRaisesRegex(
                RuntimeError, "restricted company"):
            demo.live_checks()

    def test_invalid_link_stops_before_approval(self):
        def fixture(name):
            doc = original(name)
            if name == "receipt.second.mock.json":
                doc["items"][0]["purchase_order_item"] = "unrelated"
            return doc

        original = demo.load
        with patch.object(demo, "load", side_effect=fixture), self.assertRaises(subprocess.CalledProcessError):
            demo.workflow(self.db)
        self.assertEqual(self.db.execute("SELECT count(*) FROM simulated_ledger").fetchone()[0], 0)

    def test_replay_must_return_original_reference(self):
        original = demo.post

        def corrupt_replay(*args, **kwargs):
            result = original(*args, **kwargs)
            if not kwargs and result["outcome"] == "SIMULATED_POSTED":
                result["reference"] = "SIM-other"
            return result

        with patch.object(demo, "post", side_effect=corrupt_replay), self.assertRaisesRegex(
                RuntimeError, "Replay"):
            demo.workflow(self.db)

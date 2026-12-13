import concurrent.futures
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aegis import AegisStore, IntegrityError


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "aegis.db")
        self.db = AegisStore(self.path)
        self.limits = {"cpu_percent": {"warning": 70, "critical": 90},
                       "memory_mb": {"warning": 500, "critical": 750}}
        self.db.configure_policy("worker", "admin", self.limits)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_thresholds_sticky_and_kill_once(self):
        normal = self.db.evaluate_policy("worker", "monitor", {"cpu_percent": 69, "memory_mb": 499})
        self.assertEqual(normal["level"], "normal")
        warning = self.db.evaluate_policy("worker", "monitor", {"cpu_percent": 70, "memory_mb": 10})
        self.assertEqual(warning["level"], "throttle")
        low = self.db.evaluate_policy("worker", "monitor", {"cpu_percent": 0, "memory_mb": 0})
        self.assertEqual((low["observed_level"], low["level"]), ("normal", "throttle"))
        critical = self.db.evaluate_policy("worker", "monitor", {"cpu_percent": 90, "memory_mb": 0})
        self.assertEqual(critical["level"], "soft_kill")
        self.assertIsNotNone(critical["signal_id"])
        repeated = self.db.evaluate_policy("worker", "monitor", {"cpu_percent": 95, "memory_mb": 0})
        self.assertIsNone(repeated["signal_id"])
        self.assertEqual(len(self.db.pending_signals("worker")), 1)
        self.assertEqual(self.db.policy_status("worker")["level"], "soft_kill")
        self.db.verify_audit()

    def test_missing_and_invalid_are_critical(self):
        for sample in ({}, {"cpu_percent": True, "memory_mb": 1},
                       {"cpu_percent": float("nan"), "memory_mb": 1},
                       {"cpu_percent": float("inf"), "memory_mb": 1},
                       {"cpu_percent": -1, "memory_mb": 1},
                       {"cpu_percent": 10 ** 400, "memory_mb": 1}):
            with self.subTest(sample=sample):
                self.db.reset_policy("worker", "operator", "investigated")
                result = self.db.evaluate_policy("worker", "monitor", sample)
                self.assertEqual(result["level"], "soft_kill")
                self.assertIn("missing_or_invalid", [r["reason"] for r in result["reasons"]])

    def test_reconfiguration_does_not_clear_and_reset_does_not_cancel_signal(self):
        decision = self.db.evaluate_policy("worker", "monitor", {})
        configured = self.db.configure_policy("worker", "admin", self.limits)
        self.assertEqual((configured["level"], configured["revision"]), ("soft_kill", 2))
        self.db.reset_policy("worker", "admin", "risk reviewed")
        self.assertEqual(self.db.policy_status("worker")["level"], "normal")
        self.assertEqual(self.db.pending_signals("worker")[0]["id"], decision["signal_id"])

    def test_invalid_policy_is_rejected_without_change(self):
        cases = [{}, {"cpu": {"warning": 5, "critical": 5}},
                 {"cpu": {"warning": True, "critical": 5}},
                 {"cpu": {"warning": 1, "critical": float("nan")}},
                 {"cpu": {"warning": -1, "critical": 5}},
                 {"cpu": {"warning": 1}}, {"cpu": {"warning": 1, "critical": 2, "typo": 3}}]
        for invalid in cases:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.db.configure_policy("worker", "admin", invalid)
        self.assertEqual(self.db.policy_status("worker")["revision"], 1)
        self.assertEqual(self.db.verify_audit()["count"], 1)

    def test_critical_and_audit_rollback_together(self):
        with patch.object(self.db, "_audit", side_effect=RuntimeError("write failure")):
            with self.assertRaises(RuntimeError):
                self.db.evaluate_policy("worker", "monitor", {})
        self.assertEqual(self.db.policy_status("worker")["level"], "normal")
        self.assertEqual(self.db.pending_signals("worker"), [])
        self.assertEqual(self.db.verify_audit()["count"], 1)

    def test_concurrent_critical_samples_queue_one_signal(self):
        def evaluate(_):
            with AegisStore(self.path) as db:
                return db.evaluate_policy("worker", "monitor", {})
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(evaluate, range(20)))
        self.assertEqual(sum(r["signal_id"] is not None for r in results), 1)
        self.assertEqual(len(self.db.pending_signals("worker")), 1)
        self.assertEqual(self.db.verify_audit()["count"], 22)

    def test_cli_policy(self):
        def run(*args):
            return subprocess.run([sys.executable, "-m", "aegis", "--db", self.path, *args], capture_output=True, text=True)
        result = run("policy-evaluate", "--agent", "worker", "--actor", "monitor", "--sample", '{"cpu_percent": 100, "memory_mb": 0}')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["level"], "soft_kill")
        result = run("policy-status", "--agent", "worker")
        self.assertEqual(json.loads(result.stdout)["level"], "soft_kill")

    def test_anchor_prefix_survives_appends_and_detects_truncation(self):
        anchor = self.db.verify_audit()
        self.db.evaluate_policy("worker", "monitor", {})
        self.assertGreater(self.db.verify_audit(anchor["count"], anchor["head"])["count"], anchor["count"])
        newer = self.db.verify_audit()
        self.db.db.execute("DELETE FROM audit WHERE seq > ?", (anchor["count"],))
        self.db.verify_audit(anchor["count"], anchor["head"])
        with self.assertRaises(IntegrityError):
            self.db.verify_audit(newer["count"], newer["head"])
        with self.assertRaises(IntegrityError):
            self.db.verify_audit(anchor["count"], "f" * 64)
        with self.assertRaises(ValueError):
            self.db.verify_audit(anchor["count"], None)

    def test_cli_anchor(self):
        anchor = self.db.verify_audit()
        args = [sys.executable, "-m", "aegis", "--db", self.path, "verify-audit", "--anchor-count", str(anchor["count"]), "--anchor-head", anchor["head"]]
        result = subprocess.run(args, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.db.db.execute("DELETE FROM audit")
        result = subprocess.run(args, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("error", json.loads(result.stderr))


if __name__ == "__main__":
    unittest.main()

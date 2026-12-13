import concurrent.futures
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aegis import AegisStore, IntegrityError


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "state.db")
        self.store = AegisStore(self.path)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_round_trip_reopen_isolation_and_audit(self):
        data = b"\x00binary\xff state"
        cp = self.store.create_checkpoint("a", data, "operator", "initial")
        self.assertEqual(self.store.list_checkpoints("a"), [cp])
        self.assertEqual(self.store.list_checkpoints("b"), [])
        with self.assertRaises(KeyError):
            self.store.restore_checkpoint("b", cp["id"], "operator")
        self.store.close()
        self.store = AegisStore(self.path)
        self.assertEqual(self.store.restore_checkpoint("a", cp["id"], "runtime"), data)
        self.assertEqual(self.store.verify_audit()["count"], 2)
        self.assertEqual([e["event"] for e in self.store.audit_events()], ["checkpoint.created", "checkpoint.read_for_restore"])

    def test_corrupt_payload_fails_without_restore_event(self):
        cp = self.store.create_checkpoint("a", b"good", "op")
        self.store.db.execute("UPDATE checkpoints SET payload=? WHERE id=?", (b"bad", cp["id"]))
        with self.assertRaises(IntegrityError):
            self.store.restore_checkpoint("a", cp["id"], "op")
        self.assertEqual(self.store.verify_audit()["count"], 1)

    def test_audit_modification_and_interior_deletion_detected(self):
        self.store.create_checkpoint("a", b"1", "op")
        self.store.create_checkpoint("a", b"2", "op")
        self.store.db.execute("UPDATE audit SET actor='evil' WHERE seq=1")
        with self.assertRaises(IntegrityError):
            self.store.verify_audit()
        self.store.db.execute("DELETE FROM audit WHERE seq=1")
        with self.assertRaises(IntegrityError):
            self.store.verify_audit()

    def test_signals_are_persistent_scoped_and_acknowledged_once(self):
        sig = self.store.request_soft_kill("a", "op", "limit")
        self.assertEqual(self.store.pending_signals("b"), [])
        self.assertEqual(self.store.pending_signals("a")[0]["id"], sig["id"])
        with self.assertRaises(KeyError):
            self.store.acknowledge_signal("b", sig["id"], "runtime")
        self.store.acknowledge_signal("a", sig["id"], "runtime")
        self.assertEqual(self.store.pending_signals("a"), [])
        with self.assertRaises(KeyError):
            self.store.acknowledge_signal("a", sig["id"], "runtime")
        self.assertEqual(self.store.verify_audit()["count"], 2)

    def test_audit_failure_rolls_back_operations(self):
        with patch.object(self.store, "_audit", side_effect=RuntimeError("disk failure")):
            with self.assertRaises(RuntimeError):
                self.store.create_checkpoint("a", b"data", "op")
            with self.assertRaises(RuntimeError):
                self.store.request_soft_kill("a", "op", "reason")
        self.assertEqual(self.store.list_checkpoints("a"), [])
        self.assertEqual(self.store.pending_signals("a"), [])
        self.assertEqual(self.store.verify_audit()["count"], 0)

    def test_concurrent_writers_have_one_ordered_audit_chain(self):
        def write(i):
            with AegisStore(self.path) as db:
                return db.create_checkpoint("a", str(i).encode(), f"writer-{i}")
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            checkpoints = list(pool.map(write, range(40)))
        self.assertEqual(len(self.store.list_checkpoints("a")), 40)
        self.assertEqual(len({c["id"] for c in checkpoints}), 40)
        self.assertEqual(self.store.verify_audit()["count"], 40)

    def test_crash_uncommitted_transaction_rolls_back(self):
        program = '''import os, sqlite3, sys
c=sqlite3.connect(sys.argv[1], isolation_level=None)
c.execute("BEGIN IMMEDIATE")
c.execute("INSERT INTO checkpoints VALUES ('partial','a',1,NULL,?,?)", (b'data','bad'))
os._exit(3)
'''
        result = subprocess.run([sys.executable, "-c", program, self.path])
        self.assertEqual(result.returncode, 3)
        self.assertEqual(self.store.list_checkpoints("a"), [])
        self.assertEqual(self.store.verify_audit()["count"], 0)

    def test_cli_json_and_error(self):
        def cli(*args, data=None):
            return subprocess.run([sys.executable, "-m", "aegis", "--db", self.path, *args],
                                  input=data, capture_output=True)
        created = cli("checkpoint", "--agent", "a", "--actor", "op", "--file", "-", data=b"abc")
        self.assertEqual(created.returncode, 0, created.stderr)
        checkpoint = json.loads(created.stdout)
        restored = cli("restore", "--agent", "a", "--actor", "op", "--id", checkpoint["id"])
        self.assertEqual(json.loads(restored.stdout)["payload_base64"], "YWJj")
        missing = cli("restore", "--agent", "other", "--actor", "op", "--id", checkpoint["id"])
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("error", json.loads(missing.stderr))

    def test_input_validation(self):
        with self.assertRaises(ValueError):
            self.store.create_checkpoint("", b"a", "op")
        with self.assertRaises(TypeError):
            self.store.create_checkpoint("a", "not bytes", "op")
        with self.assertRaises(ValueError):
            self.store.audit_events(-1)
        self.assertEqual(self.store.verify_audit()["count"], 0)


if __name__ == "__main__":
    unittest.main()

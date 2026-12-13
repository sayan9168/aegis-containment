import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aegis import AegisStore


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "live.db"
        self.backup_path = Path(self.temp.name) / "backup.db"
        self.db = AegisStore(self.db_path)

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def test_backup_is_consistent_independent_and_private(self):
        checkpoint = self.db.create_checkpoint("agent", b"state", "operator")
        signal = self.db.request_soft_kill("agent", "operator", "stop")
        result = self.db.backup(self.backup_path)
        self.assertEqual(result["audit_count"], 2)
        if os.name == "posix":
            self.assertEqual(self.backup_path.stat().st_mode & 0o777, 0o600)
        self.db.create_checkpoint("agent", b"later", "operator")
        with AegisStore(self.backup_path) as backup:
            anchor = backup.verify_audit(result["audit_count"], result["audit_head"])
            self.assertEqual(anchor["count"], 2)
            self.assertEqual(len(backup.list_checkpoints("agent")), 1)
            self.assertEqual(backup.pending_signals("agent")[0]["id"], signal["id"])
            self.assertEqual(backup.restore_checkpoint("agent", checkpoint["id"], "operator"), b"state")

    def test_backup_refuses_existing_files_and_symlinks(self):
        self.backup_path.write_bytes(b"do not overwrite")
        with self.assertRaises(FileExistsError):
            self.db.backup(self.backup_path)
        self.assertEqual(self.backup_path.read_bytes(), b"do not overwrite")
        link = Path(self.temp.name) / "link.db"
        if hasattr(os, "symlink"):
            link.symlink_to(Path(self.temp.name) / "missing")
            with self.assertRaises(FileExistsError):
                self.db.backup(link)
        with self.assertRaises(FileExistsError):
            self.db.backup(self.db_path)

    def test_backup_failure_removes_partial_file(self):
        with patch("aegis.store.sqlite3.connect", side_effect=sqlite3.OperationalError("simulated")):
            with self.assertRaises(sqlite3.OperationalError):
                self.db.backup(self.backup_path)
        self.assertFalse(self.backup_path.exists())

    def test_cli_backup(self):
        result = subprocess.run([sys.executable, "-m", "aegis", "--db", str(self.db_path),
                                 "backup", "--output", str(self.backup_path)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["audit_count"], 0)
        duplicate = subprocess.run([sys.executable, "-m", "aegis", "--db", str(self.db_path),
                                    "backup", "--output", str(self.backup_path)], capture_output=True, text=True)
        self.assertEqual(duplicate.returncode, 1)
        self.assertIn("error", json.loads(duplicate.stderr))


if __name__ == "__main__":
    unittest.main()

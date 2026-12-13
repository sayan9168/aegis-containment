"""SQLite-backed primitives. The database and its parent must be trusted."""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


class IntegrityError(RuntimeError):
    """Stored checkpoint or audit history failed verification."""


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _name(value: str, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError(f"{field} must be a non-empty string of at most 256 characters")
    return value


def _number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value) and value >= 0
    except OverflowError:
        return False


def _validate_limits(limits: object) -> dict:
    if not isinstance(limits, dict) or not limits or len(limits) > 64:
        raise ValueError("limits must be a non-empty object with at most 64 metrics")
    for metric, thresholds in limits.items():
        _name(metric, "metric")
        if not isinstance(thresholds, dict) or set(thresholds) != {"warning", "critical"}:
            raise ValueError("each metric needs warning and critical thresholds")
        warning, critical = thresholds["warning"], thresholds["critical"]
        if not _number(warning) or not _number(critical) or warning >= critical:
            raise ValueError("thresholds must be finite, non-negative, and warning < critical")
    return limits


class AegisStore:
    """One database connection per instance; do not share instances across threads.

    SQLite serializes writers across independent processes. Audit records and the
    operations they describe commit together. Actors are caller-supplied labels,
    not authenticated identities.
    """

    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(str(path), timeout=30, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("PRAGMA busy_timeout=30000")
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS checkpoints (
                    id TEXT PRIMARY KEY, agent TEXT NOT NULL, created_ns INTEGER NOT NULL,
                    label TEXT, payload BLOB NOT NULL, sha256 TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS checkpoint_agent ON checkpoints(agent, created_ns, id);
                CREATE TABLE IF NOT EXISTS signals (
                    id TEXT PRIMARY KEY, agent TEXT NOT NULL, created_ns INTEGER NOT NULL,
                    reason TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('pending','acknowledged')),
                    acknowledged_ns INTEGER, acknowledged_by TEXT
                );
                CREATE INDEX IF NOT EXISTS signal_agent ON signals(agent, status, created_ns);
                CREATE TABLE IF NOT EXISTS policies (
                    agent TEXT PRIMARY KEY, limits_json TEXT NOT NULL, revision INTEGER NOT NULL,
                    level INTEGER NOT NULL CHECK(level IN (0, 1, 2))
                );
                CREATE TABLE IF NOT EXISTS audit (
                    seq INTEGER PRIMARY KEY, timestamp_ns INTEGER NOT NULL, actor TEXT NOT NULL,
                    event TEXT NOT NULL, details TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL
                );
            """)
        except BaseException:
            self.db.close()
            raise

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> AegisStore:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def _audit(self, actor: str, event: str, details: dict) -> None:
        actor = _name(actor, "actor")
        previous = self.db.execute("SELECT seq, hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        seq = previous["seq"] + 1 if previous else 1
        prev_hash = previous["hash"] if previous else "0" * 64
        timestamp_ns = time.time_ns()
        details_json = _json(details)
        content = _json([seq, timestamp_ns, actor, event, details_json, prev_hash])
        self.db.execute("INSERT INTO audit VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (seq, timestamp_ns, actor, event, details_json, prev_hash, _digest(content.encode())))

    def create_checkpoint(self, agent: str, payload: bytes, actor: str, label: str | None = None) -> dict:
        agent, actor = _name(agent, "agent"), _name(actor, "actor")
        if not isinstance(payload, bytes):
            raise TypeError("payload must be bytes")
        if label is not None:
            _name(label, "label")
        checkpoint = {"id": str(uuid.uuid4()), "agent": agent, "created_ns": time.time_ns(),
                      "label": label, "sha256": _digest(payload), "size": len(payload)}
        with self._transaction():
            self.db.execute("INSERT INTO checkpoints VALUES (?, ?, ?, ?, ?, ?)",
                            (checkpoint["id"], agent, checkpoint["created_ns"], label, payload, checkpoint["sha256"]))
            self._audit(actor, "checkpoint.created", checkpoint)
        return checkpoint

    def list_checkpoints(self, agent: str) -> list[dict]:
        _name(agent, "agent")
        rows = self.db.execute("SELECT id, agent, created_ns, label, sha256, length(payload) AS size "
                               "FROM checkpoints WHERE agent=? ORDER BY rowid", (agent,))
        return [dict(row) for row in rows]

    def restore_checkpoint(self, agent: str, checkpoint_id: str, actor: str) -> bytes:
        """Verify and return bytes; caller is responsible for atomic application."""
        _name(agent, "agent"); _name(checkpoint_id, "checkpoint_id"); _name(actor, "actor")
        with self._transaction():
            row = self.db.execute("SELECT payload, sha256 FROM checkpoints WHERE id=? AND agent=?",
                                  (checkpoint_id, agent)).fetchone()
            if row is None:
                raise KeyError("checkpoint not found for agent")
            payload = bytes(row["payload"])
            if not hmac.compare_digest(_digest(payload), row["sha256"]):
                raise IntegrityError("checkpoint checksum mismatch")
            self._audit(actor, "checkpoint.read_for_restore", {"agent": agent, "id": checkpoint_id, "sha256": row["sha256"]})
        return payload

    def request_soft_kill(self, agent: str, actor: str, reason: str) -> dict:
        _name(agent, "agent"); _name(actor, "actor"); _name(reason, "reason")
        signal = {"id": str(uuid.uuid4()), "agent": agent, "created_ns": time.time_ns(),
                  "reason": reason, "status": "pending"}
        with self._transaction():
            self.db.execute("INSERT INTO signals (id, agent, created_ns, reason, status) VALUES (?, ?, ?, ?, ?)",
                            tuple(signal[k] for k in ("id", "agent", "created_ns", "reason", "status")))
            self._audit(actor, "soft_kill.requested", signal)
        return signal

    def pending_signals(self, agent: str) -> list[dict]:
        _name(agent, "agent")
        return [dict(row) for row in self.db.execute(
            "SELECT * FROM signals WHERE agent=? AND status='pending' ORDER BY rowid", (agent,))]

    def acknowledge_signal(self, agent: str, signal_id: str, actor: str) -> None:
        _name(agent, "agent"); _name(signal_id, "signal_id"); _name(actor, "actor")
        with self._transaction():
            result = self.db.execute("UPDATE signals SET status='acknowledged', acknowledged_ns=?, acknowledged_by=? "
                                     "WHERE id=? AND agent=? AND status='pending'", (time.time_ns(), actor, signal_id, agent))
            if result.rowcount != 1:
                raise KeyError("pending signal not found for agent")
            self._audit(actor, "soft_kill.acknowledged", {"agent": agent, "id": signal_id})

    def configure_policy(self, agent: str, actor: str, limits: dict) -> dict:
        """Persist metric thresholds. Reconfiguration never clears an escalation."""
        _name(agent, "agent"); _name(actor, "actor")
        limits_json = _json(_validate_limits(limits))
        with self._transaction():
            row = self.db.execute("SELECT revision, level FROM policies WHERE agent=?", (agent,)).fetchone()
            revision, level = (row["revision"] + 1, row["level"]) if row else (1, 0)
            self.db.execute("INSERT INTO policies VALUES (?, ?, ?, ?) ON CONFLICT(agent) DO UPDATE SET "
                            "limits_json=excluded.limits_json, revision=excluded.revision",
                            (agent, limits_json, revision, level))
            result = {"agent": agent, "revision": revision, "level": self._level_name(level), "limits": json.loads(limits_json)}
            self._audit(actor, "policy.configured", result)
        return result

    @staticmethod
    def _level_name(level: int) -> str:
        return ("normal", "throttle", "soft_kill")[level]

    def policy_status(self, agent: str) -> dict:
        _name(agent, "agent")
        row = self.db.execute("SELECT * FROM policies WHERE agent=?", (agent,)).fetchone()
        if row is None:
            raise KeyError("policy not configured for agent")
        return {"agent": agent, "revision": row["revision"], "level": self._level_name(row["level"]),
                "limits": json.loads(row["limits_json"])}

    def evaluate_policy(self, agent: str, actor: str, sample: dict) -> dict:
        """Evaluate a supplied sample, persist sticky escalation and queue cooperative kill.

        Missing or invalid required values are critical. This does not collect
        metrics, enforce throttling, or ensure a caller supplies fresh samples.
        """
        _name(agent, "agent"); _name(actor, "actor")
        if not isinstance(sample, dict):
            raise ValueError("sample must be an object")
        with self._transaction():
            row = self.db.execute("SELECT * FROM policies WHERE agent=?", (agent,)).fetchone()
            if row is None:
                raise KeyError("policy not configured for agent")
            limits = _validate_limits(json.loads(row["limits_json"]))
            measured, reasons, observed_level = {}, [], 0
            for metric, thresholds in sorted(limits.items()):
                value = sample.get(metric)
                if not _number(value):
                    measured[metric] = None
                    reasons.append({"metric": metric, "reason": "missing_or_invalid"})
                    observed_level = 2
                else:
                    measured[metric] = value
                    if value >= thresholds["critical"]:
                        reasons.append({"metric": metric, "reason": "critical"})
                        observed_level = 2
                    elif value >= thresholds["warning"]:
                        reasons.append({"metric": metric, "reason": "warning"})
                        observed_level = max(observed_level, 1)
            level = max(row["level"], observed_level)
            self.db.execute("UPDATE policies SET level=? WHERE agent=?", (level, agent))
            signal_id = None
            if level == 2 and row["level"] < 2:
                signal_id = str(uuid.uuid4())
                signal = {"id": signal_id, "agent": agent, "created_ns": time.time_ns(),
                          "reason": "policy critical or metric unavailable", "status": "pending"}
                self.db.execute("INSERT INTO signals (id, agent, created_ns, reason, status) VALUES (?, ?, ?, ?, ?)",
                                tuple(signal[k] for k in ("id", "agent", "created_ns", "reason", "status")))
                self._audit(actor, "soft_kill.requested", signal)
            result = {"agent": agent, "revision": row["revision"], "observed_level": self._level_name(observed_level),
                      "level": self._level_name(level), "sample": measured, "reasons": reasons, "signal_id": signal_id}
            self._audit(actor, "policy.evaluated", result)
        return result

    def reset_policy(self, agent: str, actor: str, reason: str) -> dict:
        """Explicitly clear the sticky level; does not cancel pending signals."""
        _name(agent, "agent"); _name(actor, "actor"); _name(reason, "reason")
        with self._transaction():
            row = self.db.execute("SELECT level, revision FROM policies WHERE agent=?", (agent,)).fetchone()
            if row is None:
                raise KeyError("policy not configured for agent")
            self.db.execute("UPDATE policies SET level=0 WHERE agent=?", (agent,))
            result = {"agent": agent, "revision": row["revision"], "previous_level": self._level_name(row["level"]),
                      "level": "normal", "reason": reason}
            self._audit(actor, "policy.reset", result)
        return result

    def backup(self, destination: str | Path) -> dict:
        """Write a consistent SQLite backup to a new file in a trusted directory.

        No audit event is emitted. Never share this instance across threads.
        """
        path = os.fspath(destination)
        if not path:
            raise ValueError("backup destination must not be empty")
        # Exclusive creation prevents accidental overwrite, including symlinks.
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            os.close(fd)
            target = sqlite3.connect(path, isolation_level=None)
            try:
                self.db.backup(target)
                check = target.execute("PRAGMA integrity_check").fetchall()
                if len(check) != 1 or check[0][0] != "ok":
                    raise IntegrityError("backup SQLite integrity check failed")
                head = target.execute("SELECT seq, hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
                result = {"path": path, "audit_count": head[0] if head else 0,
                          "audit_head": head[1] if head else "0" * 64}
            finally:
                target.close()
            with open(path, "rb") as backup_file:
                os.fsync(backup_file.fileno())
            # Persist the directory entry on POSIX systems when supported.
            if os.name == "posix":
                dir_fd = os.open(os.path.dirname(os.path.abspath(path)), os.O_RDONLY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            return result
        except BaseException:
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
            raise

    def verify_audit(self, anchor_count: int | None = None, anchor_head: str | None = None) -> dict:
        """Verify the chain and optionally compare a trusted externally stored prefix."""
        if (anchor_count is None) != (anchor_head is None):
            raise ValueError("anchor_count and anchor_head must be supplied together")
        if anchor_count is not None:
            if isinstance(anchor_count, bool) or not isinstance(anchor_count, int) or anchor_count < 0:
                raise ValueError("anchor_count must be a non-negative integer")
            if not isinstance(anchor_head, str) or len(anchor_head) != 64 or any(c not in "0123456789abcdef" for c in anchor_head):
                raise ValueError("anchor_head must be a lowercase SHA-256 hex string")
        previous, count = "0" * 64, 0
        matched_anchor = anchor_count == 0 and anchor_head == previous
        for row in self.db.execute("SELECT * FROM audit ORDER BY seq"):
            count += 1
            content = _json([row["seq"], row["timestamp_ns"], row["actor"], row["event"], row["details"], row["prev_hash"]])
            if row["seq"] != count or row["prev_hash"] != previous or not hmac.compare_digest(row["hash"], _digest(content.encode())):
                raise IntegrityError(f"audit chain invalid at sequence {row['seq']}")
            previous = row["hash"]
            if count == anchor_count:
                matched_anchor = hmac.compare_digest(previous, anchor_head)
        if anchor_count is not None and not matched_anchor:
            raise IntegrityError("audit chain does not match the trusted anchor")
        return {"count": count, "head": previous}

    def audit_events(self, after: int = 0) -> list[dict]:
        if not isinstance(after, int) or after < 0:
            raise ValueError("after must be a non-negative integer")
        return [dict(row) | {"details": json.loads(row["details"])} for row in
                self.db.execute("SELECT * FROM audit WHERE seq > ? ORDER BY seq", (after,))]

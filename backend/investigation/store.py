"""Analyst decisions, kept in SQLite as a tamper-evident, append-only log.

Each row is signed with HMAC over its contents and the previous row's signature,
so editing or removing an earlier row breaks every check after it. The key lives
outside the database (AUDIT_KEY, or data/audit.key).
"""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone


class Store:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.key = self._load_key(path.parent / "audit.key")
        self.lock = threading.Lock()
        self._run("CREATE TABLE IF NOT EXISTS decisions (id INTEGER PRIMARY KEY, user TEXT, case_id TEXT, "
                  "action TEXT, note TEXT, at TEXT, mac TEXT)")

    @staticmethod
    def _load_key(file):
        if os.environ.get("AUDIT_KEY"):
            return os.environ["AUDIT_KEY"].encode()
        if not file.exists():
            file.write_text(secrets.token_hex(32))
        return file.read_text().strip().encode()

    def _run(self, sql, args=()):
        with closing(sqlite3.connect(self.path)) as con, con:
            return con.execute(sql, args).fetchall()

    def _sign(self, previous, row):
        return hmac.new(self.key, json.dumps([previous, *row]).encode(), hashlib.sha256).hexdigest()

    def decide(self, user, case_id, action, note):
        with self.lock:
            last = self._run("SELECT id, mac FROM decisions ORDER BY id DESC LIMIT 1")
            number, previous = (last[0][0] + 1, last[0][1]) if last else (1, "")
            row = (number, user, case_id, action, note, datetime.now(timezone.utc).isoformat(timespec="seconds"))
            self._run("INSERT INTO decisions VALUES (?,?,?,?,?,?,?)", (*row, self._sign(previous, row)))

    def reset(self, user):
        """Start over without deleting anything: later reads ignore what came before."""
        self.decide(user, "*", "reset", "")

    def _since_reset(self, user):
        rows = self._run("SELECT case_id, action, note, at FROM decisions WHERE user = ? ORDER BY id", (user,))
        start = max((i + 1 for i, r in enumerate(rows) if r[1] == "reset"), default=0)
        return rows[start:]

    def latest(self, user):
        """case_id -> this user's most recent action."""
        return {r[0]: r[1] for r in self._since_reset(user)}

    def history(self, user, case_id=None, limit=50):
        rows = [r for r in reversed(self._since_reset(user)) if case_id in (None, r[0])]
        return [{"case_id": c, "action": a, "note": n, "at": t} for c, a, n, t in rows[:limit]]

    def verify(self):
        previous, count = "", 0
        for *row, mac in self._run("SELECT id, user, case_id, action, note, at, mac FROM decisions ORDER BY id"):
            if row[0] != count + 1 or not hmac.compare_digest(self._sign(previous, row), mac):
                return {"intact": False, "entries": count, "broken_at": count + 1}
            previous, count = mac, count + 1
        return {"intact": True, "entries": count, "broken_at": None}

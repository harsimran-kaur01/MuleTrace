"""Accounts and server-side sessions. Standard library only.

Passwords are stored as salted scrypt hashes. The browser holds a random token
in an HttpOnly cookie; the database holds only its SHA-256, so a stolen database
file cannot be replayed as a login.
"""
import hashlib
import hmac
import secrets
import sqlite3
import time
from collections import defaultdict, deque
from contextlib import closing

SESSION_SECONDS = 8 * 3600
MAX_SESSIONS = 2000
LOCK_AFTER, LOCK_SECONDS = 5, 15 * 60


def _hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Accounts:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._run("CREATE TABLE IF NOT EXISTS users (name TEXT PRIMARY KEY, salt BLOB, hash BLOB, role TEXT)")
        self._run("CREATE TABLE IF NOT EXISTS sessions (digest TEXT PRIMARY KEY, name TEXT, role TEXT, "
                  "csrf TEXT, expires REAL)")
        self.failures = defaultdict(deque)
        self.dummy = (b"0" * 16, _hash("no-such-user", b"0" * 16))

    def _run(self, sql, args=()):
        with closing(sqlite3.connect(self.path)) as con, con:
            return con.execute(sql, args).fetchall()

    def create(self, name, password, role="analyst"):
        """False if the name is taken."""
        salt = secrets.token_bytes(16)
        try:
            self._run("INSERT INTO users VALUES (?,?,?,?)", (name, salt, _hash(password, salt), role))
        except sqlite3.IntegrityError:
            return False
        return True

    def set_admin(self, password):
        self._run("DELETE FROM users WHERE name = 'admin'")
        self.create("admin", password, "admin")

    def locked(self, key):
        times = self.failures[key]
        while times and time.monotonic() - times[0] > LOCK_SECONDS:
            times.popleft()
        return len(times) >= LOCK_AFTER

    def check(self, name, password, key):
        """Return the user's role, or None. Unknown names take as long as wrong passwords."""
        row = self._run("SELECT salt, hash, role FROM users WHERE name = ?", (name,))
        salt, expected = (row[0][0], row[0][1]) if row else self.dummy
        if hmac.compare_digest(_hash(password, salt), expected) and row:
            self.failures.pop(key, None)
            return row[0][2]
        if len(self.failures) > 5000:
            self.failures.clear()
        self.failures[key].append(time.monotonic())
        return None

    def start(self, name, role):
        token, csrf, now = secrets.token_urlsafe(32), secrets.token_urlsafe(24), time.time()
        self._run("DELETE FROM sessions WHERE expires < ?", (now,))
        self._run("DELETE FROM sessions WHERE digest IN (SELECT digest FROM sessions ORDER BY expires DESC "
                  "LIMIT -1 OFFSET ?)", (MAX_SESSIONS - 1,))
        self._run("INSERT INTO sessions VALUES (?,?,?,?,?)", (_digest(token), name, role, csrf, now + SESSION_SECONDS))
        return token, csrf

    def session(self, token):
        if not token:
            return None
        row = self._run("SELECT name, role, csrf FROM sessions WHERE digest = ? AND expires > ?",
                        (_digest(token), time.time()))
        return dict(zip(("name", "role", "csrf"), row[0])) if row else None

    def end(self, token):
        if token:
            self._run("DELETE FROM sessions WHERE digest = ?", (_digest(token),))

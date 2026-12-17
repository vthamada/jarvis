"""Operational journal for single-use synthetic browser mandates, not dialogue memory."""
from __future__ import annotations

import hashlib
import json
import re
from contextlib import contextmanager

from .store import JobStoreError, SqliteJobStore

JOB = re.compile(r"browser-[0-9a-f]{32}")
IMAGE = re.compile(r"sha256:[0-9a-f]{64}")
ORDERS = ("P-101", "P-202", "P-303")
FINAL = {"completed", "partial", "cancelled", "expired", "uncertain", "failed", "blocked"}


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":"))


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


class BrowserMissions(SqliteJobStore):
    """Trusted host only. Registration is not a grant to run any other tool.

    DurableCoreJobStore is reserved for assist-only turns. Reuse its storage
    discipline but keep the explicit dispatch checkpoint out of that queue.
    """

    def __init__(self, path, *, clock=None):
        super().__init__(path, clock=clock)
        with self._connection(write=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS browser_missions_v1(
                id TEXT PRIMARY KEY, mandate TEXT NOT NULL, fingerprint TEXT NOT NULL,
                created REAL NOT NULL, deadline REAL NOT NULL, state TEXT NOT NULL,
                updated REAL NOT NULL, observation TEXT, result TEXT, reason TEXT,
                cancelled INTEGER NOT NULL DEFAULT 0, dispatches INTEGER NOT NULL DEFAULT 0
            )""")

    @staticmethod
    def _read(db, job):
        row = db.execute("SELECT * FROM browser_missions_v1 WHERE id=?", (job,)).fetchone()
        if not row:
            raise JobStoreError("unknown_mission")
        data = dict(row)
        for key in ("mandate", "observation", "result"):
            if data[key] is not None:
                data[key] = json.loads(data[key])
        mandate = data["mandate"]
        if (digest(mandate) != data["fingerprint"] or mandate["binding"]["mission_id"] != job
                or data["deadline"] != data["created"] + mandate["ttl"]):
            raise JobStoreError("mission_binding_mismatch")
        return data

    def register_browser(self, binding, image_id, *, ttl):
        job = binding["mission_id"]
        if (not JOB.fullmatch(job) or binding["order_id"] not in ORDERS
                or not IMAGE.fullmatch(image_id) or type(ttl) is not int or not 15 <= ttl <= 900):
            raise JobStoreError("invalid_browser_mandate")
        mandate = {"binding": binding, "image_id": image_id, "ttl": ttl,
                   "catalog": "orders-v1", "permission": "read-and-review-once-v1"}
        with self._connection(write=True) as db:
            now = self._now()
            db.execute("""INSERT OR IGNORE INTO browser_missions_v1
                (id,mandate,fingerprint,created,deadline,state,updated)
                VALUES(?,?,?,?,?,'queued',?)""",
                       (job, encode(mandate), digest(mandate), now, now + ttl, now))
            row = self._read(db, job)
            if row["mandate"] != mandate:
                raise JobStoreError("registration_conflict")
            return row

    def inspect(self, job):
        with self._connection() as db:
            return self._read(db, job)

    def recent_ids(self):
        """Limited host view, including terminal rows, never a claim."""
        with self._connection() as db:
            return [row[0] for row in db.execute(
                "SELECT id FROM browser_missions_v1 ORDER BY updated DESC, id LIMIT 20"
            )]

    def pending(self, maximum):
        if type(maximum) is not int or not 1 <= maximum <= 8:
            raise JobStoreError("invalid_batch_limit")
        with self._connection() as db:
            return [r[0] for r in db.execute("""SELECT id FROM browser_missions_v1
                WHERE state IN ('queued','observed') ORDER BY created,id LIMIT ?""", (maximum,))]

    def cancel_browser(self, job):
        with self._connection(write=True) as db:
            row = self._read(db, job)
            if row["state"] not in FINAL:
                db.execute("""UPDATE browser_missions_v1 SET cancelled=1,
                    state=CASE WHEN state='started' THEN state ELSE 'cancelled' END,
                    updated=? WHERE id=?""", (self._now(), job))
            return self._read(db, job)

    def stopped(self, job):
        row = self.inspect(job)
        return (row["state"] != "started" or bool(row["cancelled"])
                or not row["updated"] <= self._now() < row["deadline"])

    def claim_browser(self, job):
        with self._connection(write=True) as db:
            row = self._read(db, job)
            now = self._now()
            if row["state"] not in ("queued", "started"):
                return None
            if now < row["updated"] or now >= row["deadline"]:
                state = "expired" if row["state"] == "queued" else "uncertain"
                db.execute("UPDATE browser_missions_v1 SET state=?,updated=? WHERE id=?",
                           (state, now, job))
                return None
            if row["state"] == "started":
                return None
            if db.execute("""SELECT 1 FROM browser_missions_v1
                    WHERE state IN ('started','uncertain') LIMIT 1""").fetchone():
                raise JobStoreError("browser_seat_busy")
            db.execute("""UPDATE browser_missions_v1 SET state='started',
                dispatches=1,updated=? WHERE id=?""", (now, job))
            return self._read(db, job)

    def record(self, job, *, observation=None, failure=None):
        with self._connection(write=True) as db:
            row = self._read(db, job)
            if row["state"] != "started":
                raise JobStoreError("browser_not_running")
            now = self._now()
            if failure == "cleanup_unconfirmed":
                state = "uncertain"
            elif row["cancelled"] or failure == "cancelled":
                state = "cancelled"
            elif not row["updated"] <= now < row["deadline"] or failure == "timeout":
                state = "expired"
            elif failure or observation is None:
                state = "failed"
            else:
                state = "observed"
            db.execute("""UPDATE browser_missions_v1 SET state=?,updated=?,reason=?,
                          observation=? WHERE id=?""",
                       (state, now, failure,
                        encode(observation) if state == "observed" else None, job))

    @contextmanager
    def review_window(self, job):
        # Serialize cancellation against the short local review commit only.
        # A crash after the Core receipt is safe: identical review is idempotent.
        with self._connection(write=True) as db:
            row = self._read(db, job)
            now = self._now()
            if row["state"] != "observed":
                yield None
                return
            if not row["updated"] <= now < row["deadline"]:
                db.execute("UPDATE browser_missions_v1 SET state='expired',updated=? WHERE id=?",
                           (now, job))
                yield None
                return
            result = {}
            yield row, result
            state = {"verified": "completed", "missing": "partial", "refused": "blocked"}[
                result["status"]]
            done = self._now()
            if not now <= done < row["deadline"]:
                state = "expired"
            db.execute("UPDATE browser_missions_v1 SET state=?,updated=?,result=? WHERE id=?",
                       (state, done, encode(result), job))

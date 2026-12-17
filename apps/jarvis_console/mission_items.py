"""Opt-in synthetic reads only. Never a source of Core memory or model permissions.

The host supplies the private ledger, scoped reader and a fresh allowlist at
each invocation. A reserved row is evidence of admission, not of a read.
"""

import re
import sqlite3
import stat
from collections.abc import Callable
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from threading import Event

_ID = re.compile(r"[a-zA-Z0-9_.:-]{1,128}")
_LIMIT = 3
_APP_ID = 0x4A495431  # JIT1


class RateLimited(Exception):
    """A definite throttle response; retry_at is an absolute host time."""

    def __init__(self, retry_at: int):
        super().__init__("rate_limited")
        self.retry_at = retry_at


def _validate_path(path):
    if not isinstance(path, Path) or not path.is_absolute() or ".." in path.parts:
        raise ValueError("mission_path")
    sidecars = (Path(str(path) + s) for s in ("-wal", "-shm", "-journal"))
    for target in (*path.parents, path, *sidecars):
        try:
            info = target.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("mission_redirect")
        if target.parent == path.parent and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            raise ValueError("mission_file")


def _bind(db, scope, digest):
    db.execute("PRAGMA trusted_schema=OFF")
    with db:
        db.execute("BEGIN IMMEDIATE")
        marker = db.execute("PRAGMA application_id").fetchone()[0]
        if not marker and not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            db.execute(f"PRAGMA application_id={_APP_ID}")
            db.execute("CREATE TABLE mission(scope TEXT PRIMARY KEY, digest TEXT NOT NULL)")
            db.execute("""CREATE TABLE attempt(
                scope TEXT, item TEXT, number INTEGER, started INTEGER, outcome TEXT,
                value INTEGER, retry_at INTEGER, PRIMARY KEY(scope,item,number))""")
        elif marker != _APP_ID:
            raise ValueError("mission_store")
        db.execute("INSERT OR IGNORE INTO mission VALUES (?,?)", (scope, digest))
        if db.execute("SELECT digest FROM mission WHERE scope=?", (scope,)).fetchone()[0] != digest:
            raise ValueError("mission_snapshot_changed")


def _claim(db, scope, item, now, cancelled):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if cancelled.is_set():
            return None
        previous = db.execute(
            "SELECT number, outcome, retry_at FROM attempt WHERE scope=? AND item=? "
            "ORDER BY number DESC LIMIT 1", (scope, item),
        ).fetchone()
        if previous and (previous[1] != "limited" or previous[2] > now or previous[0] >= _LIMIT):
            return None
        number = previous[0] + 1 if previous else 1
        db.execute("INSERT INTO attempt VALUES (?,?,?,?,'reserved',NULL,NULL)",
                   (scope, item, number, now))
        return number


def _query(read, item, number, now):
    try:
        value = read(item)
    except RateLimited as limited:
        due = limited.retry_at
        if type(due) is int and now < due < 2**63:
            return ("limited" if number < _LIMIT else "failed"), None, due
        return "failed", None, None
    except Exception:
        # The synthetic connector has no reliable receipt for this attempt.
        return "uncertain", None, None
    if value is None:
        return "missing", None, None
    if type(value) is not int or not -(2**63) <= value < 2**63:
        return "failed", None, None
    return "known", value, None

def _report(db, scope, items, allowed):
    results, receipts = {}, []
    attempts = dict.fromkeys(items, 0)
    waiting = []
    review = False
    with db:
        db.execute("BEGIN")
        for item in items:
            if item not in allowed:
                results[item] = {"quality": "denied", "value": None}
                continue
            history = db.execute(
                "SELECT number, started, outcome, value, retry_at FROM attempt "
                "WHERE scope=? AND item=? ORDER BY number", (scope, item),
            ).fetchall()
            for number, started, outcome, _, due in history:
                receipts.append(dict(scope=scope, item=item, number=number, started=started,
                                     outcome=outcome, retry_at=due))
            if history:
                attempts[item], _, outcome, value, due = history[-1]
                if outcome == "limited":
                    waiting.append(due)
                elif outcome in {"known", "missing", "failed"}:
                    results[item] = {"quality": outcome, "value": value}
                else:
                    review = True
    status = "complete"
    if review:
        status = "review"
    elif waiting:
        status = "waiting"
    elif len(results) != len(items) or any(r["quality"] != "known" for r in results.values()):
        status = "partial"
    return dict(status=status, results=results, attempts=attempts, receipts=receipts,
                retry_at=min(waiting, default=None))


def run_items(path: Path, *, project: str, task: str, snapshot: str, items: tuple[str, ...],
              read: Callable[[str], int | None], now: int, allowed: frozenset[str],
              after_commit: Callable[[str], None] | None = None,
              cancelled: Event | None = None) -> dict:
    """Query authorized synthetic items once per explicit invocation, at most three attempts.

    Each listed item is required. Preserve useful results across gaps, but
    suppress both value and history of any item no longer authorized. Stop
    issuing reads on cancellation; never discard a result already in flight.
    """
    if (type(items) is not tuple or not 1 <= len(items) <= 10000
            or type(allowed) is not frozenset or not callable(read)
            or (after_commit is not None and not callable(after_commit))
            or (cancelled is not None and not isinstance(cancelled, Event))
            or type(now) is not int or not 0 <= now < 2**63
            or any(type(x) is not str or not _ID.fullmatch(x)
                   for x in (project, task, snapshot, *items, *allowed))
            or len(set(items)) != len(items)):
        raise ValueError("mission_contract")
    _validate_path(path)
    stop = Event() if cancelled is None else cancelled
    scope = sha256("\0".join((project, task, snapshot)).encode()).hexdigest()
    digest = sha256("\0".join(items).encode()).hexdigest()
    with closing(sqlite3.connect(path)) as db:
        _bind(db, scope, digest)
        for item in items:
            if stop.is_set():
                break
            if item not in allowed:
                continue
            number = _claim(db, scope, item, now, stop)
            if number is None:
                continue
            if stop.is_set():
                # Keep the durable reservation for review even in this narrow window.
                break
            outcome, value, due = _query(read, item, number, now)
            with db:
                changed = db.execute(
                    "UPDATE attempt SET outcome=?, value=?, retry_at=? "
                    "WHERE scope=? AND item=? AND number=? AND outcome='reserved'",
                    (outcome, value, due, scope, item, number),
                )
                if changed.rowcount != 1:
                    raise RuntimeError("mission_reservation_changed")
            if after_commit is not None:
                after_commit(item)
        report = _report(db, scope, items, allowed)
        if stop.is_set():
            report["status"] = "cancelled"
        return report

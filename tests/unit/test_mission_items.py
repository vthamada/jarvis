"""Mission item pilot: durable synthetic reads; no model, credentials or external effects."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier, Event
from unittest.mock import Mock

import pytest

from apps.jarvis_console.mission_items import RateLimited, run_items


@pytest.fixture
def batch(tmp_path):
    def run(read, **updates):
        params = dict(project="alpha", task="t1", snapshot="v1", items=("a", "b"),
                      allowed=frozenset({"a", "b"}), now=10)
        return run_items(tmp_path / "pilot.db", read=read, **(params | updates))
    return run


def test_crash_after_commit_reopens_without_repeating_and_preserves_zero(batch):
    read = Mock(side_effect=[0, 42])

    def stop(item):
        assert item == "a"
        raise SystemExit

    with pytest.raises(SystemExit):
        batch(read, after_commit=stop)
    report = batch(read)
    assert report["status"] == "complete"
    assert report["results"]["a"] == {"quality": "known", "value": 0}
    assert report["attempts"] == {"a": 1, "b": 1}
    assert batch(read) == report
    assert [c.args for c in read.call_args_list] == [("a",), ("b",)]
    assert all("value" not in row for row in report["receipts"])


def test_no_authority_from_ledger_before_or_after_reads(batch):
    read = Mock(side_effect=[21, 37])
    first = batch(read, allowed=frozenset({"a"}))
    assert first["status"] == "partial"
    assert first["results"]["b"] == {"quality": "denied", "value": None}
    read.assert_called_once_with("a")
    assert batch(read)["status"] == "complete"
    hidden = batch(read, allowed=frozenset({"b"}))
    assert hidden["results"]["a"] == {"quality": "denied", "value": None}
    assert hidden["attempts"] == {"a": 0, "b": 1}
    assert [r["item"] for r in hidden["receipts"]] == ["b"]
    assert read.call_count == 2


def test_scope_and_snapshot_binding(batch):
    assert batch(lambda _: 4)["results"]["a"]["value"] == 4
    assert batch(lambda _: 81, project="beta")["results"]["a"]["value"] == 81
    assert batch(lambda _: 11, snapshot="v2")["results"]["a"]["value"] == 11
    with pytest.raises(ValueError, match="snapshot_changed"):
        batch(pytest.fail, items=("b",))
    assert batch(pytest.fail)["results"]["a"]["value"] == 4


def test_rate_limit_interruption_only_delays_the_throttled_item(batch):
    read = Mock(side_effect=[RateLimited(13), 4, 5])
    report = batch(read)
    assert report["status"] == "waiting" and report["retry_at"] == 13
    assert report["results"] == {"b": {"quality": "known", "value": 4}}
    assert batch(read, now=12) == report
    final = batch(read, now=13)
    assert final["status"] == "complete" and final["attempts"] == {"a": 2, "b": 1}
    assert [c.args for c in read.call_args_list] == [("a",), ("b",), ("a",)]


def test_retry_bound_survives_restart_and_keeps_missing_distinct(batch):
    read = Mock(side_effect=[RateLimited(11), None, RateLimited(12), RateLimited(13)])
    for now in (10, 11):
        assert batch(read, now=now)["status"] == "waiting"
    final = batch(read, now=12)
    assert final["status"] == "partial"
    assert final["results"] == {"a": {"quality": "failed", "value": None},
                                "b": {"quality": "missing", "value": None}}
    assert final == batch(read, now=13)
    assert read.call_count == 4


@pytest.mark.parametrize("error", [SystemExit, TimeoutError])
def test_uncertain_attempt_has_no_automatic_replay(batch, error):
    read = Mock(side_effect=[error, 3])
    if error is SystemExit:
        with pytest.raises(SystemExit):
            batch(read)
    else:
        assert batch(read)["status"] == "review"
    report = batch(read, now=100)
    assert report["status"] == "review" and report["attempts"] == {"a": 1, "b": 1}
    assert list(report["results"]) == ["b"]
    assert read.call_count == 2


def test_two_specialists_can_read_independent_tasks_simultaneously(batch):
    both = Barrier(2, timeout=5)

    def specialist(label, value):
        def read(_):
            both.wait()
            return value
        return batch(read, task=label, items=("a",))

    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = [pool.submit(specialist, "east", 13), pool.submit(specialist, "west", 21)]
        assert [t.result()["results"]["a"]["value"] for t in tasks] == [13, 21]
    for task, value in (("east", 13), ("west", 21)):
        report = batch(pytest.fail, task=task, items=("a",))
        assert report["attempts"] == {"a": 1}
        assert report["results"]["a"]["value"] == value


def test_stop_before_read_and_during_call_keeps_confirmed_data(batch):
    stop = Event()
    stop.set()
    skipped = batch(pytest.fail, cancelled=stop)
    assert skipped["status"] == "cancelled" and skipped["receipts"] == []
    stop.clear()

    def cancel_after_read(item):
        assert item == "a"
        stop.set()
        return 8

    saved = batch(cancel_after_read, cancelled=stop)
    assert saved["status"] == "cancelled"
    assert saved["attempts"] == {"a": 1, "b": 0}
    assert saved["results"]["a"]["value"] == 8
    assert batch(pytest.fail, cancelled=stop) == saved
    next_read = Mock(return_value=13)
    assert batch(next_read)["status"] == "complete"
    next_read.assert_called_once_with("b")


def test_concurrent_reader_observes_pending_without_calling_again(batch):
    entered, finish = Event(), Event()

    def held(_):
        entered.set()
        if not finish.wait(5):
            raise TimeoutError
        return 5

    with ThreadPoolExecutor(max_workers=1) as pool:
        one = pool.submit(batch, held, items=("a",))
        try:
            assert entered.wait(5)
            assert batch(pytest.fail, items=("a",))["status"] == "review"
        finally:
            finish.set()
        assert one.result()["status"] == "complete"


@pytest.mark.parametrize("invalid", [{"project": "../bad"}, {"task": ""}, {"now": True},
                                     {"items": ("a", "a")}, {"allowed": {"a"}}])
def test_invalid_contract_cannot_reach_reader(batch, invalid):
    with pytest.raises(ValueError, match="mission_contract"):
        batch(pytest.fail, **invalid)


def test_foreign_ledger_is_not_adopted(tmp_path, batch):
    with closing(sqlite3.connect(tmp_path / "pilot.db")) as db:
        db.execute("CREATE TABLE unrelated(k INT)")
    with pytest.raises(ValueError, match="mission_store"):
        batch(pytest.fail)

"""No source or model calls unless the host approved this exact synthetic pilot."""

from hashlib import sha256
from threading import Event

import pytest

from apps.jarvis_console.mission_brief import Metric, mission_reports
from apps.jarvis_console.mission_items import RateLimited


def trial(root, read, **changes):
    metric = Metric(("a",), frozenset({"a"}))
    defaults = dict(project="demo", task="test", snapshot="v1", read=read, now=1, approved=True,
                    volume=metric, latency=metric, cancelled=Event())
    return mission_reports(root / "mission.db", **(defaults | changes))


def test_approval_and_both_contracts_before_dispatch(tmp_path):
    reads = []
    for grant in (False, None, 1):
        with pytest.raises(PermissionError), trial(tmp_path, reads.append, approved=grant):
            pytest.fail("no projection")
    invalid = Metric(("!",), frozenset())
    with pytest.raises(ValueError), trial(tmp_path, reads.append, latency=invalid):
        pytest.fail("bad selection")
    assert not reads and not list(tmp_path.iterdir())


def test_missing_or_denied_cannot_be_interpreted_as_zero(tmp_path):
    calls = []

    def read(name, item):
        calls.append(name)
        return 0 if name == "volume" else None

    with trial(tmp_path, read, latency=Metric(("a",), frozenset())) as (brief, reports):
        assert brief["status"] == "partial" and reports == {}
        assert brief["batches"]["volume"]["results"]["a"]["value"] == 0
        assert brief["batches"]["latency"]["results"]["a"]["quality"] == "denied"
        assert calls == ["volume"]
    with trial(tmp_path, read) as (brief, reports):
        assert brief["status"] == "partial" and not reports
        assert brief["batches"]["latency"]["results"]["a"]["quality"] == "missing"
        assert calls == ["volume", "latency"]


def test_throttle_reuses_other_lane_and_revocation_hides_confirmed_value(tmp_path):
    def read(name, item):
        if name == "volume":
            raise RateLimited(5)
        return 86

    with trial(tmp_path, read) as (brief, reports):
        assert not reports and brief["status"] == "waiting" and brief["attempts"] == 2
    with trial(tmp_path, lambda *_: 4, now=5) as (brief, reports):
        assert brief["attempts"] == 3 and brief["status"] == "complete"
        assert "86 ms" in brief["reports"]["latency"]
        assert all(sha256(path.read_bytes()).hexdigest() == brief["digests"][name]
                   for name, path in reports.items())
    assert all(not path.exists() for path in reports.values())
    with trial(tmp_path, read, latency=Metric(("a",), frozenset()), now=6) as (brief, reports):
        assert not reports and not brief["digests"] and brief["status"] == "partial"
        assert brief["batches"]["latency"]["results"]["a"]["value"] is None
        assert not brief["batches"]["latency"]["receipts"]

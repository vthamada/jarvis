"""Full local Core, only the Docker boundary is substituted."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from apps.jarvis_console import browser_mission as app
from tools.browser_broker import BrowserError

IMAGE = "sha256:" + "b" * 64


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "host_ready", lambda: True)
    folder = tmp_path / "lab"
    team, route = app._open(folder, IMAGE, True)
    calls = []

    def browse(request, *, image_id, timeout_seconds, cancelled):
        assert image_id == IMAGE and not cancelled() and 0 < timeout_seconds <= 85
        calls.append(request)
        if request["order_id"] == "P-303":
            return dict(request, quote=None, status="missing")
        return dict(request, quote="P-101 | Separado | 17 unidades", status="found")

    monkeypatch.setattr(app, "run_browser", browse)

    def queue(order="P-101", job=None):
        job = job or "browser-" + uuid4().hex
        team.submit(job, order, **route, authorized=True, delegate=True)
        return job

    return team, route, queue, calls, lambda: app._open(folder, IMAGE, False)[0]


def test_no_capacity_preserves_mandate_then_rechecks(setup, monkeypatch):
    team, _, queue, calls, reopen = setup
    job = queue()
    with monkeypatch.context() as patch:
        patch.setattr(app, "host_ready", lambda: False)
        refused, = team.work(maximum=2)
        assert refused["status"] == "queued" and refused["deferred"] == "host_headroom"
        assert refused["dispatches"] == 0 and not calls
    assert reopen().run(job)["status"] == "completed"
    assert len(calls) == 1


def test_wait_for_memory_without_double_dispatch(setup, monkeypatch):
    team, _, queue, calls, _ = setup
    job = queue()
    ready = iter([False, True])
    monkeypatch.setattr(app, "host_ready", lambda: next(ready))
    monkeypatch.setattr(app.time, "sleep", lambda _: None)
    result, = team.work(wait=10)
    assert result["mission_id"] == job and result["dispatches"] == len(calls) == 1


def test_bounded_worker_persistent_outcomes_and_replay(setup):
    team, route, queue, calls, reopen = setup
    found, missing = queue(), queue("P-303")
    first, = reopen().work(maximum=1)
    assert first["mission_id"] == found and first["review"]["reviewer_id"] == route["reviewer_id"]
    assert first["status"] == "completed" and first["artifact"] == "P-101 | Separado | 17 unidades"
    assert team.status(missing)["status"] == "queued"
    assert team.run(found) == first == reopen().status(found)
    last, = team.work()
    assert last["status"] == "partial" and last["gap"] and last["artifact"] is None
    assert not list(team.work()) and len(calls) == 2


def test_no_authority_no_run(setup):
    team, route, queue, calls, _ = setup
    for flags in ({"authorized": True}, {"delegate": True}, {"authorized": 1, "delegate": True}):
        with pytest.raises(ValueError):
            team.submit("browser-" + uuid4().hex, "P-101", **route, **flags)
    with pytest.raises(ValueError):
        queue("https://example.org")
    assert not list(team.work()) and not calls


def test_cancel_pending_and_running(setup, monkeypatch):
    team, _, queue, calls, reopen = setup
    first = queue()
    team.queue.cancel_browser(first)
    assert reopen().run(first)["status"] == "cancelled" and not calls
    second = queue()

    def cancel(*args, **kw):
        team.queue.cancel_browser(second)
        assert kw["cancelled"]()
        raise BrowserError("cancelled")

    monkeypatch.setattr(app, "run_browser", cancel)
    assert team.run(second)["status"] == "cancelled"
    assert reopen().run(second)["dispatches"] == 1


def test_recover_after_browser_and_after_canonical_commit(setup, monkeypatch):
    team, _, queue, calls, reopen = setup
    job = queue()
    team._dispatch(team.queue.claim_browser(job))
    assert reopen().status(job)["status"] == "observed"
    real = app.review_order

    def crash(*args, **kwargs):
        real(*args, **kwargs)
        raise RuntimeError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(app, "review_order", crash)
        with pytest.raises(RuntimeError):
            reopen().run(job)
    assert reopen().run(job)["status"] == "completed" and len(calls) == 1


def test_never_replay_unknown_or_cancelled_claim(setup):
    team, _, queue, calls, reopen = setup
    running, other = queue(), queue()
    team.queue.claim_browser(running)
    assert reopen().run(running)["status"] == "started"
    with pytest.raises(app.JobStoreError, match="browser_seat_busy"):
        reopen().run(other)
    team.queue._clock = lambda: datetime.now(UTC) + timedelta(minutes=6)
    assert team.run(running)["status"] == "uncertain"
    assert team.run(other)["status"] == "expired" and not calls

"""Synthetic handoff tests: no credentials, desktop, proxy or live provider."""

import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace

import pytest
from operational_service.adapters.browser.fixture_reader import FixtureHttpReader
from operational_service.adapters.browser.supervised_fixture import (
    SupervisedFixture,
    _GuardedReader,
)
from test_browser_fixture_reader import fixture_server, response, setup_reader


def test_start_paused_human_handoff_fresh_single_get_and_scope():
    with fixture_server(response(b"synthetic secret")) as (url, requests):
        reader, request = setup_reader(url)
        host = SupervisedFixture(reader.scope)
        initial = host.view()
        assert asdict(initial) == {"mode": "paused", "revision": 0}
        assert host.observe(initial, request).status == "refused"
        armed = host.hand_back(initial, consent=True)
        assert host.observe(armed, replace(request, session_ref="s:other")).error_code == (
            "scope_mismatch"
        )
        assert host.observe(armed, request).status == "refused"
        pending = host.hand_back(host.view(), consent=True)
        human = host.take_over()
        assert human.mode == "human"
        foreign = SupervisedFixture(reader.scope).view()
        for stale in (initial, armed, pending, replace(human), foreign):
            with pytest.raises(ValueError, match="fixture_handoff_refused"):
                host.hand_back(stale, consent=True)
            assert host.observe(stale, request).status == "refused"
        assert host.observe(human, request).status == "refused"
        for consent in (False, 1, "yes"):
            with pytest.raises(ValueError, match="fixture_handoff_refused"):
                host.hand_back(human, consent=consent)
        assert requests == []
        fresh = host.hand_back(human, consent=True)
        assert host.observe(pending, request).status == "refused"
        assert not requests
        result = host.observe(fresh, request)
        assert result.status == "observed" and result.text == "synthetic secret"
        assert result.authority == "none" and result.untrusted_data
        assert host.view().mode == "paused"
        assert host.observe(fresh, request).status == "refused"
        assert len(requests) == 1
        summary = repr((asdict(host.view()), result.telemetry()))
        assert "secret" not in summary and url not in summary and "session:test" not in summary


def test_racing_duplicate_consumers_get_only_one_read():
    with fixture_server(response()) as (url, requests):
        reader, request = setup_reader(url)
        host = SupervisedFixture(reader.scope)
        armed = host.hand_back(host.view(), consent=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            statuses = list(pool.map(lambda _: host.observe(armed, request).status, range(8)))
        assert statuses.count("observed") == len(requests) == 1
        assert statuses.count("refused") == 7


@pytest.mark.parametrize("takeover", [True, False])
@pytest.mark.parametrize("late", [True, False])
def test_stop_fences_dispatch_and_discards_late_results(monkeypatch, takeover, late):
    entered, release = threading.Event(), threading.Event()
    original_send = _GuardedReader._send
    original_observe = FixtureHttpReader.observe

    def wait_for_human():
        entered.set()
        assert release.wait(5)

    def before_send(self, *args):
        wait_for_human()
        return original_send(self, *args)

    def after_observe(self, *args, **kwargs):
        result = original_observe(self, *args, **kwargs)
        assert result.text == "synthetic secret"
        wait_for_human()
        return result

    if late:
        monkeypatch.setattr(FixtureHttpReader, "observe", after_observe)
    else:
        monkeypatch.setattr(_GuardedReader, "_send", before_send)
    with fixture_server(response(b"synthetic secret")) as (url, requests):
        reader, request = setup_reader(url)
        host = SupervisedFixture(reader.scope)
        armed = host.hand_back(host.view(), consent=True)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(host.observe, armed, request)
            try:
                assert entered.wait(5)
                assert host.view().mode == "reading"
                stopped = host.take_over() if takeover else host.pause()
                assert stopped.mode == ("human" if takeover else "paused")
                with pytest.raises(ValueError, match="fixture_handoff_refused"):
                    host.hand_back(stopped, consent=True)
            finally:
                release.set()
            result = future.result(timeout=5)
        assert host.view() is stopped
        assert result.status == "cancelled" and result.text is None
        assert result.source_url is result.content_sha256 is None and result.byte_count == 0
        assert host.observe(armed, request).status == "refused"
        assert sum(bool(message) for message in requests) == int(late)
        host.hand_back(stopped, consent=True)
        assert host.observe(armed, request).status == "refused"
        assert host.pause().mode == "paused"

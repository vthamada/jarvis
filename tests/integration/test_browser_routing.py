"""A preview is neither a grant nor evidence. Test against the real local Core."""
import json
import sqlite3
from uuid import uuid4

import pytest

from apps.jarvis_api.browser_delegation import bind_agents, propose_reviewer
from apps.jarvis_console import browser_mission as app

IMAGE = "sha256:" + "b" * 64


@pytest.fixture
def team(tmp_path):
    host, route = app._open(tmp_path / "lab", IMAGE, True)
    mission = dict(mission_id="browser-" + uuid4().hex, order_id="P-101")
    preview = dict(group_id=route["group_id"], reader_id=route["reader_id"], **mission,
                   capabilities=host._capabilities.copy())
    return host, route, preview


def test_cli_preview_only_then_exact_bound_review(tmp_path, capsys, monkeypatch):
    folder = tmp_path / "lab"

    def cli(*args, code=0):
        argv = ["--workspace", str(folder), "--image-id", IMAGE, *args]
        assert app.main(argv) == code
        return json.loads(capsys.readouterr().out)

    init = cli("init")
    job = init["next_id"]
    team, route = app._open(folder, IMAGE, False)
    events = team.profiles._coordinator.events()
    decision = cli("suggest", "P-101", "--id", job)
    assert decision == team.suggest(job, "P-101", **route)
    assert decision["reason"] == "orders_specialist" and decision["calls"] == 0
    assert decision["reviewer_id"] != init["reviewer_id"]
    approval = ["--proposal", decision["fingerprint"], "--authorize-read", "--authorize-review"]
    cli("submit", "P-202", "--id", job, *approval, code=2)
    cli("submit", "P-101", "--id", "browser-" + uuid4().hex, *approval, code=2)
    assert team.profiles._coordinator.events() == events
    assert not team.queue.pending(1)
    with sqlite3.connect(folder / "memory.db") as db:
        assert db.execute("SELECT count(*) FROM collaboration_grants").fetchone() == (0,)
    assert cli("submit", "P-101", "--id", job, *approval)["status"] == "queued"
    calls = []

    def browser(request, **kwargs):
        calls.append(request)
        return dict(request, status="found", quote="P-101 | Separado | 17 unidades")

    monkeypatch.setattr(app, "host_ready", lambda: True)
    monkeypatch.setattr(app, "run_browser", browser)
    result = cli("run", job)
    assert result["review"]["reviewer_id"] == decision["reviewer_id"]
    assert result["receipt"] and result == cli("run", job)
    assert len(calls) == 1
    team.profiles.set_agent_status(agent_id=decision["reviewer_id"], status="paused")
    cli("status", job, code=2)


def test_ties_and_ineligible_candidates_never_select_implicitly(team):
    host, route, query = team
    profiles = host.profiles
    query["capabilities"][route["reviewer_id"]] = "orders-v1"
    assert propose_reviewer(profiles, **query)["reason"] == "ambiguous_reviewers"
    outsider = profiles.create_agent(name="Other", role="Other", model_ref="default")
    for key in (outsider["agent_id"], route["reader_id"]):
        with pytest.raises(ValueError):
            propose_reviewer(profiles, **dict(query, capabilities={key: "orders-v1"}))
    for key in query["capabilities"]:
        profiles.set_agent_status(agent_id=key, status="paused")
    assert propose_reviewer(profiles, **query)["reason"] == "no_active_reviewer"


def test_profile_drift_before_and_after_submit_cannot_redirect(team, monkeypatch):
    host, route, query = team
    job, order = query["mission_id"], query["order_id"]
    first = host.suggest(job, order, **route)
    target = first["reviewer_id"]
    for state in ("paused", "active"):
        host.profiles.set_agent_status(agent_id=target, status=state)
        current = host.suggest(job, order, **route)
        assert first["fingerprint"] != current["fingerprint"]
        assert current["reviewer_id"] == (route["reviewer_id"] if state == "paused" else target)
        with pytest.raises(ValueError):
            host.submit(job, order, **route, authorized=True, delegate=True,
                        proposal=first["fingerprint"])
    assert not host.queue.pending(1)
    host.submit(job, order, **route, authorized=True, delegate=True,
                proposal=current["fingerprint"])
    host.profiles.set_agent_status(agent_id=target, status="paused")
    monkeypatch.setattr(app, "host_ready", lambda: True)
    monkeypatch.setattr(app, "run_browser", lambda *a, **k: pytest.fail("no fallback"))
    assert host.run(job)["reason"] == "scope_refused"


def test_anonymous_structured_selection_cannot_bypass_consent_or_denial(team):
    host, route, query = team
    seen = []

    def choose(body):
        seen.append(body)
        return dict(action="select", slot=next(row["slot"] for row in body["candidates"]
                                               if row["capability"] == "catalog-v1"))

    choice = propose_reviewer(host.profiles, **query, choose=choose, budget=1)
    assert choice["calls"] == len(seen) == 1
    assert choice["reviewer_id"] == route["reviewer_id"]
    assert seen == [dict(task="review-orders-v1", candidates=[
        dict(slot=0, capability="catalog-v1"), dict(slot=1, capability="orders-v1"),
    ])]
    request = dict(**route, mission_id=query["mission_id"], order_id=query["order_id"],
                   proposal=choice, approved_fingerprint=choice["fingerprint"])
    with pytest.raises(ValueError):
        bind_agents(host.profiles, **request)
    for tamper in (dict(reason="other"), dict(reviewer_revision=3)):
        with pytest.raises(ValueError):
            bind_agents(host.profiles, **dict(request, proposal=choice | tamper), consent=True)
    host.profiles._coordinator.set_delegation_grant(
        from_agent_id=route["reader_id"], to_agent_id=route["reviewer_id"], allowed=False,
    )
    with pytest.raises(ValueError):
        bind_agents(host.profiles, **request, consent=True)


@pytest.mark.parametrize("reply", [
    None, {"action": "select", "slot": -1}, {"action": "select", "slot": True},
    {"action": "select", "slot": 2}, {"action": "select", "slot": 0, "consent": True},
    {"action": "abstain", "slot": None}, TimeoutError("private"),
])
def test_budget_and_refusal_no_retry_or_fallback(team, reply):
    host, _, query = team
    calls = []

    def choose(body):
        calls.append(body)
        if isinstance(reply, Exception):
            raise reply
        return reply

    for budget in (0, 1):
        decision = propose_reviewer(host.profiles, **query, budget=budget, choose=choose)
        assert decision["calls"] == len(calls) == budget
        assert decision["status"] == "abstained" and decision["fingerprint"] is None
        assert "private" not in json.dumps(decision)

"""Real Core, policy, file reads and two reopened stores; only inference is simulated."""

from dataclasses import replace
from threading import Event

import pytest
from operational_service.adapters.local_report_reader import LocalReportReader
from orchestrator_service.model_dialogue import with_adaptive_turn
from test_model_dialogue_core import contract
from test_natural_dialogue_tools_core import MixedPeer, profile, result_status

from apps.jarvis_console.voice_pilot import _isolated_core
from shared.contracts import PermissionDecision

DOC = "documentation"
OBS = "observability"
BOTH = (DOC, OBS)


def _turn(tmp_path, *, required=(), change=None, query="Em que datas isso ocorreu?"):
    runtime = tmp_path / "runtime"
    core = _isolated_core(runtime)
    request = contract("adaptive", query)
    peer = MixedPeer(after=change)
    config = profile(tmp_path, peer, cancellation=Event())
    core.model_dialogue = with_adaptive_turn(config, request, required_reports=required)
    raw = config.report_tools.reader.read
    reads = []

    def read(key, **kwargs):
        reads.append(key)
        return raw(key, **kwargs)

    config.report_tools.reader.read = read
    return core, request, peer, reads


def _reopen(tmp_path, response):
    reopened = _isolated_core(tmp_path / "runtime")
    turns = reopened.memory_service.repository.fetch_recent_turns(response.session_id, 3)
    assert len(turns) == 1 and turns[0].response_text == response.response_text
    events = reopened.observability_service.repository.list_events(
        request_id=response.request_id, limit=150,
    )
    results = [e.payload for e in events if e.event_name == "response_synthesized"]
    assert results == [result_status(response)]
    accepted = {e.payload["fingerprint"] for e in events
                if e.event_name == "model_tool_loop_tool_authorized"}
    observed = {e.payload["fingerprint"] for e in events
                if e.event_name == "model_tool_loop_tool_observed"}
    assert observed <= accepted
    assert response.operation_dispatch is None and response.operation_result is None
    return results[0], len(observed)


def _reply(value, text):
    value.clear()
    value.update(kind="reply", reply=text, recall={
        "status": "not_found", "value": None, "quote": None, "source_id": None,
    })


def test_draft_without_routing_or_external_action(tmp_path, monkeypatch):
    def propose(payload, value):
        assert payload["continuation"]["allowed_response_kinds"] == ["tool_call", "reply"]
        _reply(value, "Rascunho para a equipe.")

    core, req, peer, reads = _turn(
        tmp_path, change=propose, query="Redija o aviso e publique somente com minha confirmação.",
    )

    def forbidden(*args, **kwargs):
        pytest.fail("unexpected legacy routing, deliberation, retrieval or dispatch")

    monkeypatch.setattr(core.executive_engine, "direct", forbidden)
    monkeypatch.setattr(core.planning_engine, "build_task_plan", forbidden)
    result = core.handle_input(req)
    meta, count = _reopen(tmp_path, result)
    assert meta["model_dialogue_status"] == "completed"
    assert "Rascunho para a equipe." in result.response_text
    assert not reads and count == 0 and len(peer.payloads) == 1


@pytest.mark.parametrize("query", [
    "Dê os números.", "E o panorama?", "Monte uma cronologia com os dois documentos.",
])
def test_open_requests_and_two_verified_sources(tmp_path, query):
    core, req, peer, reads = _turn(tmp_path, query=query)
    result = core.handle_input(req)
    meta, count = _reopen(tmp_path, result)
    assert meta["model_tool_loop_status"] == "completed"
    assert reads == list(BOTH) and len(peer.payloads) == 3 and count == 2
    assert result.response_text.count("Observed quote:") == 2
    assert sum(e.event_name == "model_tool_loop_governance_checked" for e in result.events) == 2


@pytest.mark.parametrize("mode", ["absent", "unselected", "omit", "uncited", "policy"])
def test_partial_excerpts_without_false_completion(tmp_path, mode, monkeypatch):
    def change(payload, proposal):
        if len(payload["observations"]) == 1:
            if mode == "unselected":
                proposal["arguments"]["resource_id"] = "outside"
            if mode == "omit":
                _reply(proposal, "False claim")
        if mode == "uncited" and proposal["kind"] == "final":
            proposal["citations"].pop()
            proposal["analysis"] = "False claim"

    core, req, _, reads = _turn(tmp_path, required=BOTH, change=change)
    if mode == "absent":
        (tmp_path / "observability.txt").unlink()
    if mode == "policy":
        original = core.governance_service.assess_model_tool_call

        def assess(*args, **kwargs):
            check = original(*args, **kwargs)
            if kwargs["call"].resource_id != OBS:
                return check
            return replace(check, governance_decision=replace(
                check.governance_decision, decision=PermissionDecision.BLOCK,
            ))

        monkeypatch.setattr(core.governance_service, "assess_model_tool_call", assess)
    result = core.handle_input(req)
    meta, count = _reopen(tmp_path, result)
    assert meta["model_tool_loop_status"] == "partial"
    assert count == (2 if mode == "uncited" else 1)
    assert reads == (list(BOTH) if mode in {"absent", "uncited"} else [DOC])
    assert "Partial" in result.response_text and "13 reviewed items" in result.response_text
    assert "False claim" not in result.response_text and "outside" not in result.response_text


@pytest.mark.parametrize("mode", ["cancel", "mutate", "repeat", "effect", "budget"])
def test_fail_closed_after_first_read(tmp_path, mode):
    def change(payload, proposal):
        if len(payload["observations"]) == 1:
            if mode == "cancel":
                core.model_dialogue.cancellation.set()
            elif mode == "mutate":
                core.model_dialogue = replace(core.model_dialogue, adaptive_turn=None)
            elif mode == "repeat":
                proposal["arguments"]["resource_id"] = DOC
            elif mode == "budget":
                object.__setattr__(core.model_dialogue.report_tools, "max_tool_calls", 3)
            else:
                proposal["tool"] = "publish"

    core, req, peer, reads = _turn(tmp_path, required=BOTH, change=change)
    result = core.handle_input(req)
    meta, count = _reopen(tmp_path, result)
    assert count == 1 and reads == [DOC] and len(peer.payloads) == 2
    assert meta["model_tool_loop_status"] == ("cancelled" if mode == "cancel" else "refused")
    assert "Observed quote:" not in result.response_text


@pytest.mark.parametrize("field", ["session_id", "request_id", "content", "canonical_user_ref"])
def test_binding_cannot_follow_another_request(tmp_path, field):
    core, req, peer, reads = _turn(tmp_path, required=BOTH)
    with pytest.raises(ValueError, match="adaptive_turn_scope_mismatch"):
        core.handle_input(replace(req, **{field: "other"}))
    assert not peer.payloads and not reads


def test_missing_evidence_does_not_turn_into_dialogue(tmp_path):
    def skip(payload, value):
        _reply(value, "False claim")

    core, req, peer, reads = _turn(tmp_path, required=(DOC,), change=skip)
    result = core.handle_input(req)
    meta, count = _reopen(tmp_path, result)
    assert meta["model_tool_loop_status"] == "refused" and count == 0
    assert not reads and len(peer.payloads) == 1
    assert "False claim" not in result.response_text


def test_repeated_request_after_restart_cannot_dispatch_again(tmp_path):
    core, req, peer, reads = _turn(tmp_path, required=BOTH)
    result = core.handle_input(req)
    assert _reopen(tmp_path, result)[1] == 2
    reopened = _isolated_core(tmp_path / "runtime")
    reopened.model_dialogue = core.model_dialogue
    with pytest.raises(ValueError, match="already been processed"):
        reopened.handle_input(req)
    assert reads == list(BOTH) and len(peer.payloads) == 3


def test_timeout_without_observation_does_not_complete(tmp_path):
    now = [0.0]

    def timeout(payload, proposal):
        now[0] = 121.0

    def clock():
        return now[0]

    core, req, peer, reads = _turn(tmp_path, change=timeout)
    config = core.model_dialogue
    core.model_dialogue = replace(
        config, clock=clock, report_tools=replace(config.report_tools, clock=clock),
    )
    meta, count = _reopen(tmp_path, core.handle_input(req))
    assert meta["model_tool_loop_status"] == "timed_out"
    assert count == 0 and not reads and len(peer.payloads) == 1


@pytest.mark.parametrize("state", ["paused", "blocked", "requires_operator_decision"])
def test_paused_objective_is_not_lost_in_admission(tmp_path, state):
    core, req, peer, reads = _turn(tmp_path)
    paused = replace(req, objective_status=state)
    core.model_dialogue = with_adaptive_turn(core.model_dialogue, paused)
    with pytest.raises(ValueError, match="adaptive_turn_scope_mismatch"):
        core.handle_input(paused)
    assert not reads and not peer.payloads


@pytest.mark.parametrize("case", ["denied_first", "missing_first", "empty_citations",
                                  "budget_reached"])
def test_preserve_admissible_progress_in_either_order(tmp_path, case):
    def change(payload, proposal):
        if case.endswith("_first"):
            if len(peer.payloads) == 1:
                proposal["arguments"]["resource_id"] = OBS if case == "missing_first" else "other"
            elif not payload["observations"]:
                proposal["arguments"]["resource_id"] = DOC
                proposal["call_id"] = "after-gap"
            else:
                _reply(proposal, "False claim")
        if case == "empty_citations" and proposal["kind"] == "final":
            proposal["citations"] = []
            proposal["analysis"] = "False claim"

    required = (DOC, "other") if case == "denied_first" else BOTH
    core, req, peer, reads = _turn(tmp_path, required=required, change=change)
    if case == "missing_first":
        (tmp_path / "observability.txt").unlink()
    if case == "budget_reached":
        config = core.model_dialogue
        core.model_dialogue = replace(config, report_tools=replace(
            config.report_tools, max_tool_calls=1,
        ))
    result = core.handle_input(req)
    meta, count = _reopen(tmp_path, result)
    assert meta["model_tool_loop_status"] == "partial"
    assert "13 reviewed items" in result.response_text and "False claim" not in result.response_text
    assert count == (2 if case == "empty_citations" else 1)
    assert reads == {"missing_first": [OBS, DOC], "empty_citations": [DOC, OBS]}.get(case, [DOC])
    assert len(peer.payloads) <= 3


@pytest.mark.parametrize("order", [("b", "a", "c"), ("a", "b", "c")])
def test_three_obligations_resume_after_gap_without_reusing_ids(tmp_path, order):
    def choose(payload, proposal):
        index = len(peer.payloads) - 1
        if index >= len(order):
            pytest.fail("unexpected attempt")
        progress = payload["continuation"]
        call_id = progress["suggested_call_id"] if index else "read-report-2"
        if index:
            assert "read-report-2" in progress["used_call_ids"]
            assert call_id not in progress["used_call_ids"]
        proposal.update(call_id=call_id, arguments={"resource_id": order[index]})

    core, req, peer, _ = _turn(tmp_path, required=("a", "b", "c"), change=choose)
    paths = {key: tmp_path / f"{key}.txt" for key in order}
    for key in ("a", "c"):
        paths[key].write_text("Verified item " + key, encoding="utf8")
    cfg = core.model_dialogue
    tools = replace(cfg.report_tools, reader=LocalReportReader(paths), max_tool_calls=3)
    core.model_dialogue = replace(cfg, report_tools=tools)
    result = core.handle_input(req)
    meta, count = _reopen(tmp_path, result)
    assert meta["model_tool_loop_status"] == "partial" and count == 2
    assert len(peer.payloads) == 3
    assert "Verified item a" in result.response_text and "Verified item c" in result.response_text

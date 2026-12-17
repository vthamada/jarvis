"""Inexact synthesis is rejected; only host evidence can survive, never as completed."""

import json
from dataclasses import replace

import pytest
from test_adaptive_harness import BOTH, OBS, _reopen, _turn

from apps.jarvis_console.voice_pilot import _isolated_core

BAD_ANALYSIS = "Unsupported conclusion by the model."
BAD_QUOTE = "999 invented items"


def _inexact(proposal, index=0):
    proposal["analysis"] = BAD_ANALYSIS
    proposal["citations"][index]["quote"] = BAD_QUOTE


@pytest.mark.parametrize("index", [0, 1])
def test_required_reads_survive_inexact_synthesis_only_as_host_excerpts(tmp_path, index):
    def change(_payload, proposal):
        if proposal["kind"] == "final":
            _inexact(proposal, index)

    core, req, peer, reads = _turn(tmp_path, required=BOTH, change=change)
    response = core.handle_input(req)
    meta, count = _reopen(tmp_path, response)
    assert meta["model_tool_loop_status"] == "partial"
    assert meta["model_tool_loop_error_code"] == "report_gap"
    assert meta["model_tool_loop_recall_characters"] == 0
    assert count == meta["model_tool_loop_observation_count"] == 2
    text = response.response_text
    analyses = [json.loads(line.removeprefix("Analysis: ")) for line in text.splitlines()
                if line.startswith("Analysis: ")]
    assert analyses == ["Partial: lacuna na verificação das fontes. Apenas trechos confirmados."]
    assert text.count("Observed quote:") == 2
    for row in peer.payloads[-1]["observations"]:
        assert row["text"] in text

    reopened = _isolated_core(tmp_path / "runtime")
    events = reopened.observability_service.repository.list_events(
        request_id=req.request_id, limit=150,
    )
    terminal = [e.payload for e in events if e.event_name == "model_tool_loop_finished"]
    assert len(terminal) == 1 and terminal[0]["status"] == "partial"
    assert terminal[0]["synthesis_error_code"] == "citation_not_exact"
    persisted = text + json.dumps([e.payload for e in events], default=str)
    assert BAD_ANALYSIS not in persisted and BAD_QUOTE not in persisted
    reopened.model_dialogue = core.model_dialogue
    with pytest.raises(ValueError, match="already been processed"):
        reopened.handle_input(req)
    assert reads == list(BOTH) and len(peer.payloads) == 3


@pytest.mark.parametrize("case,code", [
    ("no_obligations", "citation_not_exact"),
    ("unknown_id", "citation_not_observed"),
    ("malformed", "invalid_citation"),
    ("duplicate", "duplicate_citation"),
    ("invalid_recall", "invalid_recall_message"),
])
def test_bad_quote_cannot_hide_another_validation_failure(tmp_path, case, code):
    def change(_payload, proposal):
        if proposal["kind"] != "final":
            return
        _inexact(proposal)
        citations = proposal["citations"]
        if case == "unknown_id":
            citations[1]["call_id"] = "foreign-call"
        elif case == "malformed":
            citations[1]["extra"] = "unexpected"
        elif case == "duplicate":
            citations[1] = citations[0].copy()
        elif case == "invalid_recall":
            proposal["recall"]["value"] = "unsupported"

    required = () if case == "no_obligations" else BOTH
    core, req, peer, reads = _turn(tmp_path, required=required, change=change)
    response = core.handle_input(req)
    meta, count = _reopen(tmp_path, response)
    assert count == 2 and reads == list(BOTH) and len(peer.payloads) == 3
    assert meta["model_tool_loop_status"] == "refused"
    assert meta["model_tool_loop_error_code"] == code
    assert "Observed quote:" not in response.response_text
    assert BAD_ANALYSIS not in response.response_text and BAD_QUOTE not in response.response_text


@pytest.mark.parametrize("case,status", [
    ("deadline", "timed_out"), ("cancel", "cancelled"), ("binding", "refused"),
])
def test_guards_still_win_after_two_reads(tmp_path, case, status):
    now = [0.0]

    def clock():
        return now[0]

    def change(_payload, proposal):
        if proposal["kind"] != "final":
            return
        _inexact(proposal)
        if case == "deadline":
            now[0] = 121.0
        elif case == "cancel":
            core.model_dialogue.cancellation.set()
        else:
            core.model_dialogue = replace(core.model_dialogue, adaptive_turn=None)

    core, req, peer, reads = _turn(tmp_path, required=BOTH, change=change)
    config = core.model_dialogue
    core.model_dialogue = replace(
        config, clock=clock, report_tools=replace(config.report_tools, clock=clock),
    )
    response = core.handle_input(req)
    meta, count = _reopen(tmp_path, response)
    assert count == 2 and reads == list(BOTH) and len(peer.payloads) == 3
    assert meta["model_tool_loop_status"] == status
    assert "Observed quote:" not in response.response_text
    assert "Analysis: " not in response.response_text


def test_sensitive_observation_cannot_be_recovered_as_a_gap(tmp_path):
    core, req, peer, reads = _turn(tmp_path, required=BOTH)
    reader = core.model_dialogue.report_tools.reader
    original = reader.read

    def read(key, **options):
        text = original(key, **options)
        return "synthetic@example.invalid" if key == OBS else text

    reader.read = read
    response = core.handle_input(req)
    meta, count = _reopen(tmp_path, response)
    assert reads == list(BOTH) and count == 1 and len(peer.payloads) == 2
    assert meta["model_tool_loop_status"] == "failed"
    assert meta["model_tool_loop_error_code"] == "tool_execution_failed"
    assert "Observed quote:" not in response.response_text
    assert "synthetic@example.invalid" not in response.response_text + json.dumps(peer.payloads)

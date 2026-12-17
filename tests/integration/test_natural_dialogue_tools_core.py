"""Mixed natural turns reuse strict dialogue/report loops and one canonical Core."""

import json
from dataclasses import replace
from threading import Event

import pytest
from operational_service.adapters.local_report_reader import LocalReportReader
from orchestrator_service.model_dialogue import ModelDialogueConfig
from orchestrator_service.model_tool_loop import ModelToolLoopConfig, scoped_model_tool_loop
from test_model_dialogue_core import contract

from apps.jarvis_console.voice_pilot import _isolated_core
from shared.model_inference import InferenceResult

QUERY = "Compare documentation and observability pilot reports."
GREETING = "Olá, JARVIS!"


class MixedPeer:
    """Derive each response solely from that request, never from constructor facts."""

    def __init__(self, after=None, bad=None):
        self.payloads, self.after, self.bad = [], after, bad

    def infer(self, request, *, cancellation=None):
        payload = json.loads(request.messages[0].content)
        self.payloads.append(payload)
        recall = {"status": "not_found", "value": None, "source_id": None, "quote": None}
        records = payload["conversation_recall"]["records"]
        previous = [row for row in records if row["speaker"] == "user"]
        if previous:
            source = previous[0]
            recall = {"status": "found", "value": source["content"],
                      "source_id": source["source_id"], "quote": source["content"]}
        if payload.get("tools") == []:
            proposal = {"kind": "reply", "reply": "Olá. Como posso ajudar?", "recall": recall}
        else:
            observations = payload["observations"]
            unread = payload["continuation"]["unread_resource_ids"]
            if unread:
                proposal = {"kind": "tool_call", "call_id": f"read-{len(observations) + 1}",
                            "tool": "read_local_report", "arguments": {"resource_id": unread[0]}}
                if self.bad == "unselected":
                    proposal["arguments"]["resource_id"] = "not-selected"
            else:
                proposal = {"kind": "final",
                            "analysis": " ".join(row["text"] for row in observations),
                            "citations": [{"call_id": row["call_id"], "quote": row["text"]}
                                          for row in observations], "recall": recall}
                if self.bad == "citations":
                    proposal["citations"] = []
                elif self.bad == "assistant":
                    source = next(row for row in records if row["speaker"] == "assistant")
                    proposal["recall"] = {"status": "found", "value": source["content"][:10],
                                          "source_id": source["source_id"],
                                          "quote": source["content"][:10]}
        if self.after:
            self.after(payload, proposal)
        return InferenceResult(request.request_id, request.model, "fixture", "completed",
                               text=json.dumps(proposal), evidence_mode="fixture")


def profile(tmp_path, peer, *, history=True, cancellation=None):
    paths = {name: tmp_path / (name + ".txt") for name in ("documentation", "observability")}
    paths["documentation"].write_text("Documentation has 13 reviewed items.", encoding="utf-8")
    paths["observability"].write_text("Observability p95 is 170ms.", encoding="utf-8")
    tools = ModelToolLoopConfig(
        port=peer, model="synthetic-natural", reader=LocalReportReader(paths), max_tool_calls=2,
        include_canonical_history=history, grounded_recall=True, cancellation=cancellation,
    )
    return ModelDialogueConfig(port=peer, model="synthetic-natural", report_tools=tools,
                               include_canonical_history=history, cancellation=cancellation)


def result_status(response):
    return next(event.payload for event in response.events
                if event.event_name == "response_synthesized")


def test_one_core_greeting_then_tools_user_recall_and_no_history_control(tmp_path):
    peer = MixedPeer()
    core = _isolated_core(tmp_path / "runtime")
    core.model_dialogue = profile(tmp_path, peer)
    reads = []
    reader = core.model_dialogue.report_tools.reader
    original = reader.read
    def record_read(resource, **options):
        reads.append(resource)
        return original(resource, **options)
    reader.read = record_read
    first = core.handle_input(contract("greeting", GREETING))
    assert result_status(first)["model_dialogue_status"] == "completed"
    assert len(peer.payloads) == 1 and reads == []

    second = core.handle_input(contract("report", QUERY))
    status = result_status(second)
    assert status["model_tool_loop_status"] == "completed", status
    assert status["model_tool_loop_observation_count"] == 2
    assert reads == ["documentation", "observability"] and len(peer.payloads) == 4
    expected = 'Analysis: "Documentation has 13 reviewed items. Observability p95 is 170ms."'
    assert expected in second.response_text
    assert "Conversation recall:" in second.response_text
    assert "Ol\\\\u00e1, JARVIS" in second.response_text
    for payload in peer.payloads[1:]:
        assert any(row["speaker"] == "user" and row["content"] == GREETING
                   for row in payload["conversation_recall"]["records"])
    names = [event.event_name for event in second.events]
    assert names.index("governance_checked") < names.index("model_tool_loop_model_requested")
    assert (names.index("model_tool_loop_governance_checked")
            < names.index("model_tool_loop_tool_observed"))
    assert second.operation_dispatch is second.operation_result is None
    assert core.model_tool_loop is None

    config = core.model_dialogue
    core.model_dialogue = replace(
        config, include_canonical_history=False,
        report_tools=replace(config.report_tools, include_canonical_history=False),
    )
    third = core.handle_input(contract("control", QUERY))
    assert result_status(third)["model_tool_loop_status"] == "completed"
    for payload in peer.payloads[4:]:
        assert payload.get("history", []) == []
        assert payload["conversation_recall"]["records"] == []
        assert GREETING not in json.dumps(payload, ensure_ascii=False)
    rows = core.memory_service.repository.fetch_recent_turns(first.session_id, 6)
    assert len(rows) == 3 and rows[-1].response_text == third.response_text
    assert core.model_tool_loop is None


@pytest.mark.parametrize("field,value", [("model", "other"), ("expected_provider_id", "other"),
                                      ("expected_evidence_mode", "live"), ("timeout_seconds", 31),
                                      ("include_canonical_history", False),
                                      ("grounded_recall", False),
                                      ("cancellation", Event()), ("clock", lambda: 1.0)])
def test_nested_binding_mismatch_is_invalid(tmp_path, field, value):
    config = profile(tmp_path, MixedPeer())
    with pytest.raises(ValueError, match="invalid_dialogue_configuration"):
        replace(config, report_tools=replace(config.report_tools, **{field: value}))


def test_nested_port_identity_not_just_equality_is_required(tmp_path):
    config = profile(tmp_path, MixedPeer())
    with pytest.raises(ValueError, match="invalid_dialogue_configuration"):
        replace(config, report_tools=replace(config.report_tools, port=MixedPeer()))


@pytest.mark.parametrize("bad", ["citations", "assistant", "unselected"])
def test_tool_failure_never_becomes_dialogue_fallback(tmp_path, bad):
    peer = MixedPeer(bad=bad)
    core = _isolated_core(tmp_path / "runtime")
    core.model_dialogue = profile(tmp_path, peer)
    core.handle_input(contract("seed", GREETING))
    response = core.handle_input(contract("invalid-report", QUERY))
    status = result_status(response)
    assert status["model_tool_loop_status"] != "completed"
    assert "Dialogue reply:" not in response.response_text
    assert "Analysis:" not in response.response_text
    assert len(peer.payloads) == (2 if bad == "unselected" else 4)


def test_parent_replacement_refuses_before_read_and_without_retry(tmp_path):
    core = _isolated_core(tmp_path / "runtime")
    peer = MixedPeer(after=lambda *_: setattr(core, "model_dialogue", None))
    config = profile(tmp_path, peer)
    core.model_dialogue = config
    reads = []
    config.report_tools.reader.read = lambda *_args, **_kwargs: reads.append(True)
    response = core.handle_input(contract("mutated", QUERY))
    assert result_status(response)["model_tool_loop_status"] != "completed"
    assert reads == [] and len(peer.payloads) == 1
    assert "Analysis:" not in response.response_text


def test_parent_guard_is_live_until_synthesis_publication(tmp_path):
    peer = MixedPeer()
    core = _isolated_core(tmp_path / "runtime")
    core.model_dialogue = profile(tmp_path, peer)
    compose = core.synthesis_engine.compose_result
    def swap_before_publish(value):
        if value.model_tool_loop_outcome is not None:
            core.model_dialogue = None
        return compose(value)
    core.synthesis_engine.compose_result = swap_before_publish
    response = core.handle_input(contract("late-mutation", QUERY))
    assert result_status(response)["model_tool_loop_status"] != "completed"
    assert "Analysis:" not in response.response_text
    assert len(peer.payloads) == 3 and core.model_tool_loop is None


def test_global_tool_conflict_cannot_enable_either_loop(tmp_path):
    peer = MixedPeer()
    core = _isolated_core(tmp_path / "runtime")
    config = profile(tmp_path, peer)
    core.model_dialogue, core.model_tool_loop = config, config.report_tools
    response = core.handle_input(contract("conflict", QUERY))
    assert peer.payloads == [] and "Analysis:" not in response.response_text
    assert result_status(response)["model_tool_loop_status"] != "completed"


def test_cancelled_report_turn_does_not_start_model_or_read(tmp_path):
    cancel = Event()
    cancel.set()
    peer = MixedPeer()
    core = _isolated_core(tmp_path / "runtime")
    core.model_dialogue = profile(tmp_path, peer, cancellation=cancel)
    response = core.handle_input(contract("cancelled", QUERY))
    assert peer.payloads == [] and "Analysis:" not in response.response_text
    assert result_status(response)["model_tool_loop_status"] != "completed"


def test_foreign_scoped_tool_binding_cannot_fall_back_to_dialogue_tools(tmp_path):
    peer = MixedPeer()
    core = _isolated_core(tmp_path / "runtime")
    config = profile(tmp_path, peer)
    core.model_dialogue = config
    value = contract("foreign-scope", QUERY)
    with scoped_model_tool_loop(object(), value, config.report_tools, agent_context=None):
        response = core.handle_input(value)
    assert peer.payloads == [] and "Analysis:" not in response.response_text
    assert result_status(response)["model_tool_loop_status"] != "completed"
    assert core.model_tool_loop is None

"""Regression: a report with no recall must not evict the previous USER greeting."""

import json
from dataclasses import replace

import pytest
from orchestrator_service.model_tool_loop import scoped_model_tool_loop
from test_model_dialogue_core import contract
from test_natural_dialogue_tools_core import GREETING, QUERY, MixedPeer, profile, result_status

from apps.jarvis_console.voice_pilot import _isolated_core

MARKER = "[Prior assistant output omitted from this USER-recall context; not evidence.]"


class NoReportRecallPeer(MixedPeer):
    def infer(self, request, *, cancellation=None):
        result = super().infer(request, cancellation=cancellation)
        proposal = json.loads(result.text)
        if proposal["kind"] == "final":
            proposal["recall"] = {"status": "not_found", "value": None,
                                  "source_id": None, "quote": None}
        elif proposal["kind"] == "reply" and proposal["recall"]["status"] == "found":
            proposal["reply"] = "Your first phrase was: " + proposal["recall"]["value"]
        return replace(result, text=json.dumps(proposal))


def test_native_prefix_budget_cannot_evict_first_phrase_after_report_without_recall(tmp_path):
    peer = NoReportRecallPeer()
    core = _isolated_core(tmp_path / "runtime")
    core.model_dialogue = profile(tmp_path, peer)
    first = core.handle_input(contract("greeting", GREETING))
    report = core.handle_input(contract("reports", QUERY))
    memory = core.handle_input(contract("memory", "What was the first exact phrase I said?"))
    assert result_status(first)["model_dialogue_status"] == "completed"
    assert result_status(report)["model_tool_loop_status"] == "completed"
    assert result_status(memory)["model_dialogue_status"] == "completed"
    assert "Your first phrase was" in memory.response_text and "Ol\\u00e1" in memory.response_text
    selected = peer.payloads[-1]["history"]
    assert [item["query"] for item in selected] == [GREETING, QUERY]
    assert all(item["response"] == MARKER for item in selected)
    assert len(peer.payloads) == 5
    for payload in peer.payloads[1:]:
        assert all(row["content"] == MARKER for row in payload["conversation_recall"]["records"]
                   if row["speaker"] == "assistant")
    events = [event for event in memory.events
              if event.event_name == "model_dialogue_history_selected"]
    assert events[0].payload["history_projection"] == "user_recall_only"
    report_event = next(event for event in report.events
                        if event.event_name == "model_tool_loop_history_selected")
    assert report_event.payload["history_projection"] == "user_recall_only"
    rows = core.memory_service.repository.fetch_recent_turns(first.session_id, 6)
    assert len(rows) == 3 and rows[0].response_text == first.response_text
    assert "Continuidade ativa:" in rows[0].response_text  # Canonical store is not rewritten.


@pytest.mark.parametrize("options", [
    {}, {"host_guard": lambda: True, "agent_context": object()},
    {"host_guard": lambda: True, "history": (object(),)},
    {"host_guard": lambda: True, "history": []},
    {"host_guard": lambda: True, "user_recall_only": 1},
])
def test_user_only_scoped_history_requires_parent_guard_and_no_agent_or_supplied_history(
    tmp_path, options,
):
    config = profile(tmp_path, MixedPeer())
    settings = {"agent_context": None, "user_recall_only": True} | options
    with pytest.raises(ValueError, match="invalid_tool_loop_configuration"):
        with scoped_model_tool_loop(object(), object(), config.report_tools, **settings):
            pytest.fail("invalid scope was admitted")

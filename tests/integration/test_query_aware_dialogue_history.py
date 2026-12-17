"""Distant USER recall reuses one Core/store, not a model-side memory."""

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from memory_service.repository import StoredTurn
from test_model_dialogue_core import contract
from test_natural_dialogue_tools_core import MixedPeer, profile, result_status

from apps.jarvis_console.voice_pilot import _isolated_core

FACT = "O codinome do projeto Aurora é Safira."
QUERY = "Qual é o codinome do projeto Aurora?"


def seed(repository, *, subject="known", session="session-dialogue"):
    now = datetime.now(timezone.utc)
    rows = []
    for index in range(12):
        row = StoredTurn(session, None, subject,
                         FACT if index == 0 else f"Registro lateral número {index}.",
                         "general_assistance", "Resposta anterior omitida.",
                         (now - timedelta(minutes=20 - index)).isoformat())
        repository.record_turn(row)
        rows.append(row)
    return rows


def enable(config):
    return replace(config, include_lexical_history=True,
                   report_tools=replace(config.report_tools, include_lexical_history=True))


@pytest.mark.parametrize("report_turn", [False, True])
def test_distant_fact_reaches_dialogue_and_tool_continuation_without_extra_model_call(
    tmp_path, report_turn,
):
    peer = MixedPeer()
    core = _isolated_core(tmp_path / "runtime")
    request = contract("distant-recall", QUERY)
    original = seed(core.memory_service.repository, subject=request.user_id,
                    session=str(request.session_id))
    core.model_dialogue = enable(profile(tmp_path, peer))
    if report_turn:
        request = replace(
            request, content="Compare documentation and observability pilot reports for Aurora.",
        )
    response = core.handle_input(request)
    field = "model_tool_loop_status" if report_turn else "model_dialogue_status"
    assert result_status(response)[field] == "completed", (response.intent, result_status(response))
    assert len(peer.payloads) == (3 if report_turn else 1)
    for payload in peer.payloads:
        selected = [row["content"] for row in payload["conversation_recall"]["records"]
                    if row["speaker"] == "user"]
        assert FACT in selected
        assert len(payload["history"]) <= 3
        assert sum(len(row["query"]) + len(row["response"])
                   for row in payload["history"]) <= 4000
    assert "Safira" in response.response_text
    assert (core.memory_service.repository.fetch_recent_turns(str(request.session_id), 100)[:12]
            == original)
    if report_turn:
        followup = core.handle_input(contract("remember-after-tools", QUERY))
        assert result_status(followup)["model_dialogue_status"] == "completed"
        assert "Safira" in followup.response_text and len(peer.payloads) == 4
        assert FACT in [r["content"] for r in peer.payloads[-1]["conversation_recall"]["records"]
                        if r["speaker"] == "user"]


@pytest.mark.parametrize("bad", ["unselected", "citations", "assistant"])
def test_retrieved_user_words_never_authorize_tools_or_assistant_attribution(tmp_path, bad):
    peer = MixedPeer(bad=bad)
    core = _isolated_core(tmp_path / "runtime")
    request = contract("unsafe-proposal",
                       "Compare documentation and observability pilot reports for Aurora.")
    seed(core.memory_service.repository, subject=request.user_id, session=str(request.session_id))
    core.model_dialogue = enable(profile(tmp_path, peer))
    response = core.handle_input(request)
    assert result_status(response)["model_tool_loop_status"] != "completed"
    assert "Analysis:" not in response.response_text
    assert len(peer.payloads) == (1 if bad == "unselected" else 3)


def test_lexical_history_metadata_contains_only_counts_and_strategy(tmp_path):
    peer = MixedPeer()
    core = _isolated_core(tmp_path / "runtime")
    request = contract("metadata", QUERY)
    seed(core.memory_service.repository, subject=request.user_id, session=str(request.session_id))
    core.model_dialogue = enable(profile(tmp_path, peer))
    response = core.handle_input(request)
    event = next(e for e in response.events if e.event_name == "model_dialogue_history_selected")
    assert event.payload["history_strategy"] == "bounded_lexical_user_v1"
    assert event.payload["inspected_count"] == 12 and event.payload["selected_count"] <= 3
    assert FACT not in json.dumps(event.payload, ensure_ascii=False)
    assert QUERY not in json.dumps(event.payload, ensure_ascii=False)


@pytest.mark.parametrize("during_fetch", ["cancel", "binding", "over_budget"])
def test_bad_wide_fetch_never_reaches_model(tmp_path, during_fetch):
    from threading import Event
    cancelled = Event()
    peer = MixedPeer()
    core = _isolated_core(tmp_path / "runtime")
    request = contract("changed-fetch", QUERY)
    rows = seed(core.memory_service.repository, subject=request.user_id,
                session=str(request.session_id))
    config = enable(profile(tmp_path, peer, cancellation=cancelled))
    core.model_dialogue = config
    repository = core.memory_service.repository
    original = repository.fetch_recent_turns
    def change(session, limit):
        if limit == 100:
            if during_fetch == "cancel":
                cancelled.set()
            elif during_fetch == "binding":
                core.model_dialogue = None
            else:
                return [rows[0]] * 101
        return original(session, limit)
    repository.fetch_recent_turns = change
    response = core.handle_input(request)
    assert peer.payloads == []
    assert result_status(response)["model_dialogue_status"] != "completed"


def test_recent_default_and_no_history_control_cannot_read_distant_fact(tmp_path):
    peer = MixedPeer()
    core = _isolated_core(tmp_path / "runtime")
    request = contract("recent-control", QUERY)
    seed(core.memory_service.repository, subject=request.user_id, session=str(request.session_id))
    core.model_dialogue = profile(tmp_path, peer)
    response = core.handle_input(request)
    assert result_status(response)["model_dialogue_status"] == "completed"
    assert FACT not in json.dumps(peer.payloads, ensure_ascii=False)

    core.model_dialogue = profile(tmp_path, peer, history=False)
    repository = core.memory_service.repository
    original_fetch, limits = repository.fetch_recent_turns, []
    def record_fetch(session, limit):
        limits.append(limit)
        return original_fetch(session, limit)
    repository.fetch_recent_turns = record_fetch
    response = core.handle_input(contract("empty-control", QUERY))
    assert result_status(response)["model_dialogue_status"] == "completed"
    assert peer.payloads[-1]["conversation_recall"]["records"] == []
    assert peer.payloads[-1].get("history", []) == []
    assert 100 not in limits  # Native Core recovery still performs its own bounded reads.

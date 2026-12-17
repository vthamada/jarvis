"""Real Web host, Core, reports and durable history; scripted inference only."""

import json
import sqlite3
from contextlib import closing

import pytest
from test_durable_conversation_service import identity
from test_local_dialogue_tools_web import GREETING, NativeMixedPeer, configured
from test_local_voice_http import fixture_profile
from test_local_web_http import pair, request
from test_local_web_http import running as running

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import DIALOGUE_TOOLS_SCHEMA, LocalWebRejected
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration
from apps.jarvis_api.voice_service import LocalVoiceService

V2 = "jarvis-local-dialogue-tools-v2"
SOURCES = ("documentation", "observability")
QUESTION = "Como evoluíram os indicadores nessas duas fichas?"


def open_host(root, *, enabled=True, peer=None):
    workspace = ConversationWorkspace(root / "workspace", authorized=True)
    unused, profile, peer, _ = configured(root / "profile", peer=peer, maximum=8)
    unused.close()
    service = AnalysisService(workspace.runtime_dir, conversation_profile=profile,
                              conversation_workspace=workspace, adaptive_dialogue=enabled)
    return service, peer


def ask(service, owner, *, query=QUESTION, required=()):
    ticket = service.issue_dialogue_ticket(owner, consent=True, required_reports=required)
    assert ticket["schema_version"] == V2
    key = ticket["ticket"]
    running = service.submit_dialogue(owner, key, query, consent=True)
    assert running["schema_version"] == V2
    service._worker.join(15)
    envelope = service.get_result(owner, key)
    assert envelope["status"] == "completed" and envelope["schema_version"] == V2, envelope
    assert envelope["result"]["intent"] == "general_assistance"
    return key, envelope["result"]


def test_partial_is_durable_never_spoken_and_never_replayed(tmp_path):
    service, peer = open_host(tmp_path)
    owner, spoken = identity("a"), []
    voice = LocalVoiceService(service, fixture_profile(asr=False), evidence_mode="fixture",
                              synthesizer=lambda text, _cancel: spoken.append(text))
    try:
        (tmp_path / "profile" / "observability.txt").unlink()
        key, result = ask(service, owner)
        assert result["dialogue_tools_status"] == "partial"
        assert result["dialogue_tools_error_code"] == "report_gap"
        assert result["dialogue_tools_reply_kind"] == "report_analysis"
        assert result["dialogue_tools_observation_count"] == 1
        assert result["dialogue_tools_recall_characters"] == 0
        assert "13 reviewed items" in result["response_text"]
        assert "Conversation recall:" not in result["response_text"]
        assert result["authority"] == "none"
        with pytest.raises(LocalWebRejected, match="voice_ticket_refused"):
            voice.start_speech(owner, key, consent=True)
        assert not spoken
        assert service.get_result(owner, key)["result"] == result
        assert len(peer.payloads) == 2
        selected = service.conversation_list(owner)["selected_conversation_id"]
    finally:
        voice.close()
        service.close()
    service, peer = open_host(tmp_path, enabled=False)
    try:
        owner = identity("b")
        turns = service.conversation_turns(owner, selected)["turns"]
        assert turns == [{"request_ref": key, "schema_version": V2, "result": result}]
        with pytest.raises(LocalWebRejected, match="analysis_ticket_refused"):
            service.get_result(owner, key)
        assert not peer.payloads
        assert service.issue_dialogue_ticket(owner, consent=True)["schema_version"] == (
            DIALOGUE_TOOLS_SCHEMA
        )
    finally:
        service.close()


def test_reply_then_required_reports_then_memory_and_recovery(tmp_path):
    def respond(payload, proposal):
        if payload["query"] != QUESTION:
            previous = payload["conversation_recall"]["records"]
            recall = dict(status="not_found", value=None, quote=None, source_id=None)
            if previous:
                origin = next(row for row in previous if row["content"] == GREETING)
                recall = dict(status="found", value=GREETING, quote=GREETING,
                              source_id=origin["source_id"])
            proposal.clear()
            proposal.update(kind="reply", reply="Oi!", recall=recall)

    service, peer = open_host(tmp_path, peer=NativeMixedPeer(after=respond))
    owner = identity("a")
    try:
        _, greeting = ask(service, owner, query=GREETING)
        assert greeting["dialogue_tools_reply_kind"] == "dialogue"
        assert dialogue_tools_narration(greeting, adaptive=True) == "Olá. Como posso ajudar?"
        assert len(peer.payloads) == 1
        _, result = ask(service, owner, required=SOURCES)
        assert result["dialogue_tools_status"] == "completed"
        assert result["dialogue_tools_observation_count"] == 2
        assert "13 reviewed items" in dialogue_tools_narration(result, adaptive=True)
        assert dialogue_tools_narration(result) is None  # never trusted as v1
        selected = service.conversation_list(owner)["selected_conversation_id"]
        assert len(peer.payloads) == 4
    finally:
        service.close()
    service, peer = open_host(tmp_path, peer=NativeMixedPeer(after=respond))
    try:
        owner = identity("b")
        archived = service.conversation_turns(owner, selected)["turns"]
        assert [turn["schema_version"] for turn in archived] == [V2, V2]
        assert [turn["result"] for turn in archived] == [greeting, result]
        assert not peer.payloads
        _, reply = ask(service, owner, query="Como comecei?")
        assert GREETING in dialogue_tools_narration(reply, adaptive=True)
        assert len(peer.payloads) == 1
    finally:
        service.close()


def test_explicit_obligation_binds_ticket_not_access(tmp_path):
    def omit(payload, proposal):
        if payload["observations"]:
            first = payload["observations"][0]
            proposal.clear()
            proposal.update(kind="final", analysis="Todas verificadas.",
                            citations=[dict(call_id=first["call_id"], quote=first["text"])],
                            recall=dict(status="not_found", value=None, quote=None, source_id=None))

    service, peer = open_host(tmp_path, peer=NativeMixedPeer(after=omit))
    owner = identity("a")
    try:
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=False)
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=True, required_reports=["bad"])
        issued = service.issue_dialogue_ticket(owner, consent=True,
                                               required_reports=("documentation", "denied"))
        key = issued["ticket"]
        with pytest.raises(LocalWebRejected):
            service.submit_dialogue(owner, key, QUESTION)
        assert not peer.payloads
        service.submit_dialogue(owner, key, QUESTION, consent=True)
        service._worker.join(15)
        result = service.get_result(owner, key)["result"]
        assert result["dialogue_tools_status"] == "partial"
        assert "Todas verificadas" not in result["response_text"]
        assert "denied" not in result["response_text"]
        # Once the only visible obligation is met, an optional report cannot
        # replace the denied one. Stop without spending another inference.
        assert len(peer.payloads) == 1
        progress = peer.payloads[0]["continuation"]
        assert progress["required_unread_resource_ids"] == ["documentation"]
        assert progress["allowed_response_kinds"] == ["tool_call"]
        assert all("denied" not in row["available_resource_ids"] for row in peer.payloads)
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=True)
        assert service._core.model_dialogue is service._core.model_tool_loop is None
    finally:
        service.close()


@pytest.mark.parametrize("name", [
    "adaptive_turn_admitted", "model_tool_loop_governance_checked",
    "model_tool_loop_tool_authorized", "model_tool_loop_tool_observed",
])
def test_missing_history_evidence_fails_closed(tmp_path, name):
    service, peer = open_host(tmp_path)
    owner = identity("a")
    try:
        ticket, _ = ask(service, owner, required=SOURCES)
        selected = service.conversation_list(owner)["selected_conversation_id"]
        with closing(sqlite3.connect(service.runtime_dir / "events.db")) as db, db:
            db.execute("DELETE FROM internal_events WHERE request_id=? AND event_name=?",
                       (ticket, name))
        with pytest.raises(LocalWebRejected, match="conversation_history_unavailable"):
            service.conversation_turns(owner, selected)
        assert len(peer.payloads) == 3
    finally:
        service.close()


def test_http_cannot_inject_obligations_and_transports_partial(tmp_path, running):
    unused, profile, peer, _ = configured(tmp_path / "source")
    unused.close()
    (tmp_path / "source" / "observability.txt").unlink()
    service = AnalysisService(tmp_path / "http", conversation_profile=profile,
                              adaptive_dialogue=True)
    running["server"].analysis_service = service
    try:
        pair(running)
        code, _, _ = request(running, "POST", "/api/dialogue-tickets",
                             {"consent": True, "required_reports": ["documentation"]})
        assert code == 400 and not peer.payloads
        code, _, raw = request(running, "POST", "/api/dialogue-tickets", {"consent": True})
        assert code == 201 and json.loads(raw)["schema_version"] == V2
        key = json.loads(raw)["ticket"]
        payload = {"ticket": key, "query": QUESTION, "consent": True}
        assert request(running, "POST", "/api/dialogue", payload | {"adaptive": True})[0] == 400
        code, _, raw = request(running, "POST", "/api/dialogue", payload)
        assert code == 202 and json.loads(raw)["schema_version"] == V2
        service._worker.join(15)
        code, _, raw = request(running, "GET", "/api/results/" + key)
        value = json.loads(raw)
        assert code == 200 and value["schema_version"] == V2 and value["status"] == "completed"
        assert value["result"]["dialogue_tools_status"] == "partial"
        assert len(peer.payloads) == 2
    finally:
        service.close()

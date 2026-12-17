"""Paired HTTP -> real Core/SQLite -> canonical dialogue; synthetic port only."""

import json
import time
from dataclasses import replace

import pytest
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_model_dialogue_core import DialoguePeer

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.native_conversation_profile import MODEL, PROVIDER, NativeConversationProfile
from apps.jarvis_console.voice_pilot import _isolated_core

SCHEMA = "jarvis-local-dialogue-v1"
QUERY = "Olá JARVIS, como está nossa conversa hoje?"


class NativeDialoguePeer(DialoguePeer):
    provider_id, evidence_mode = PROVIDER, "injected_transport"

    def infer(self, value, *, cancellation=None):
        return replace(
            super().infer(value, cancellation=cancellation),
            provider_id=PROVIDER,
            evidence_mode=self.evidence_mode,
        )


class SocialRecallPeer(NativeDialoguePeer):
    """Derive recall from admitted USER records, never a constructor-side answer."""

    def __init__(self):
        def recall_user(_request, payload, proposal):
            users = [row for row in payload["conversation_recall"]["records"]
                     if row["speaker"] == "user"]
            if users:
                row = users[0]
                proposal["reply"] = "Sua primeira frase foi: " + row["content"]
                proposal["recall"] = {"status": "found", "value": row["content"],
                                      "source_id": row["source_id"], "quote": row["content"]}
        super().__init__(after_infer=recall_user)


def configured(tmp_path, *, history=True, maximum=4, peer=None):
    peer, factories = peer or NativeDialoguePeer(), []

    def factory():
        factories.append(True)
        return peer

    profile = NativeConversationProfile(
        authorized=True,
        model=MODEL,
        executable=tmp_path / "unopened-codex.exe",
        profile_dir=tmp_path / "unopened-account",
        runtime_parent=tmp_path / "native-runtimes",
        model_catalog=tmp_path / "unopened-catalog.json",
        account_binding_sha256="a" * 64,
        reports={},
        interaction_scope="dialogue",
        timeout_seconds=15,
        max_application_turns=maximum,
        include_canonical_history=history,
        acknowledge_upstream_egress=True,
        acknowledge_native_internal_requests=True,
        port_factory=factory,
    )
    return (
        AnalysisService(tmp_path / "runtime", conversation_profile=profile),
        profile,
        peer,
        factories,
    )


def turn(ctx, query):
    code, _, raw = request(ctx, "POST", "/api/dialogue-tickets", {"consent": True})
    assert code == 201, raw
    issued = json.loads(raw)
    assert issued["schema_version"] == SCHEMA
    ticket = issued["ticket"]
    code, _, raw = request(
        ctx,
        "POST",
        "/api/dialogue",
        {
            "ticket": ticket,
            "query": query,
            "consent": True,
        },
    )
    assert code == 202, raw
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        code, _, raw = request(ctx, "GET", "/api/results/" + ticket)
        assert code == 200
        result = json.loads(raw)
        assert result["schema_version"] == SCHEMA
        if result["status"] != "running":
            assert result["status"] == "completed", result
            return ticket, result["result"]
        time.sleep(0.01)
    pytest.fail("synthetic dialogue did not finish within its bounded wait")


def test_paired_web_dialogue_has_memory_without_reports_and_stops_at_its_budget(running, tmp_path):
    service, profile, peer, factories = configured(tmp_path, maximum=2)
    running["server"].analysis_service = service
    _, identity = pair(running)
    try:
        _, first = turn(running, QUERY + " My marker is willow-643.")
        ticket, second = turn(running, "Which marker did I share with you earlier?")
        for result in (first, second):
            assert result["dialogue_status"] == "completed"
            assert result["dialogue_evidence_mode"] == "injected_transport"
            assert result["intent"] == "general_assistance"
            assert result["governance_decision"] == "allow"
            assert result["dialogue_reply_characters"] > 0
        assert "Your stated marker is willow-643" in second["response_text"]
        assert len(peer.calls) == profile.application_turns_reserved == 2
        assert factories == [True] and service._core.model_dialogue is None
        assert service._core.model_tool_loop is None
        assert all(json.loads(call.messages[0].content)["tools"] == [] for call in peer.calls)
        assert not (tmp_path / "unopened-account").exists()
        assert json.loads(request(running, "GET", "/api/results/" + ticket)[2])["result"] == second
        assert len(peer.calls) == 2
        assert request(running, "POST", "/api/dialogue-tickets", {"consent": True})[0] == 409
        restarted = _isolated_core(service.runtime_dir)
        rows = restarted.memory_service.repository.fetch_recent_turns(identity["session_ref"], 6)
        assert len(rows) == 2 and rows[-1].response_text == second["response_text"]
        assert not any(
            e.event_name == "operation_dispatched"
            for e in restarted.observability_service.repository.list_events(limit=500)
        )
    finally:
        service.close()


@pytest.mark.parametrize("consent", [False, None, 1, "true"])
def test_dialogue_requires_exact_per_question_consent(running, tmp_path, consent):
    service, profile, peer, factories = configured(tmp_path)
    running["server"].analysis_service = service
    pair(running)
    try:
        assert request(running, "POST", "/api/dialogue-tickets", {"consent": consent})[0] == 400
        assert profile.application_turns_reserved == 0 and peer.calls == factories == []
    finally:
        service.close()


def test_dialogue_profile_cannot_use_report_ticket_route(running, tmp_path):
    service, profile, peer, factories = configured(tmp_path)
    running["server"].analysis_service = service
    pair(running)
    try:
        assert request(running, "POST", "/api/conversation-tickets", {"consent": True})[0] == 409
        assert profile.application_turns_reserved == 0 and peer.calls == factories == []
    finally:
        service.close()


@pytest.mark.parametrize("history", [False, True])
def test_web_social_turn_and_second_recall_use_only_admitted_history(running, tmp_path, history):
    from apps.jarvis_api.dialogue_projection import canonical_dialogue_sections

    service, profile, peer, _ = configured(tmp_path, history=history, peer=SocialRecallPeer())
    running["server"].analysis_service = service
    pair(running)
    try:
        _, first = turn(running, "Olá, JARVIS!")
        _, second = turn(running, "Qual foi a frase exata que eu disse antes nesta conversa?")
        assert first["dialogue_status"] == second["dialogue_status"] == "completed"
        reply, recall = canonical_dialogue_sections(second["response_text"])
        assert ("Olá, JARVIS!" in reply) is history
        assert recall.startswith("Você declarou anteriormente: ") is history
        assert profile.application_turns_reserved == len(peer.calls) == 2
        rows = json.loads(peer.calls[-1].messages[0].content)["conversation_recall"]["records"]
        assert any(row["speaker"] == "user" and row["content"] == "Olá, JARVIS!"
                   for row in rows) is history
    finally:
        service.close()


def test_dialogue_history_off_control_cannot_recall_previous_marker(running, tmp_path):
    service, profile, peer, _ = configured(tmp_path, history=False)
    running["server"].analysis_service = service
    pair(running)
    try:
        turn(running, QUERY + " My marker is willow-643.")
        _, second = turn(running, "Which marker did I share with you earlier?")
        assert second["dialogue_status"] == "completed"
        assert "willow-643" not in second["response_text"]
        payload = json.loads(peer.calls[-1].messages[0].content)
        assert "history" not in payload and payload["conversation_recall"]["records"] == []
        assert profile.application_turns_reserved == 2
    finally:
        service.close()


@pytest.mark.parametrize(
    "body",
    [
        {"consent": True, "model": "arbitrary"},
        {},
        {"consent": True, "reports": {}},
    ],
)
def test_dialogue_rejects_extra_or_missing_ticket_fields_without_inference(running, tmp_path, body):
    service, profile, peer, factories = configured(tmp_path)
    running["server"].analysis_service = service
    pair(running)
    try:
        assert request(running, "POST", "/api/dialogue-tickets", body)[0] == 400
        assert profile.application_turns_reserved == 0 and peer.calls == factories == []
    finally:
        service.close()


def test_wrong_submission_mode_or_missing_second_consent_does_not_consume_ticket(running, tmp_path):
    service, profile, peer, factories = configured(tmp_path)
    running["server"].analysis_service = service
    pair(running)
    try:
        issued = json.loads(request(running, "POST", "/api/dialogue-tickets", {"consent": True})[2])
        body = {"ticket": issued["ticket"], "query": QUERY, "consent": False}
        assert request(running, "POST", "/api/dialogue", body)[0] == 400
        body["consent"] = True
        assert request(running, "POST", "/api/conversation", body)[0] == 409
        assert profile.application_turns_reserved == 0 and peer.calls == factories == []
    finally:
        service.close()


def test_malformed_model_reply_stops_profile_without_retry(running, tmp_path):
    service, profile, peer, _ = configured(tmp_path, peer=NativeDialoguePeer(proposal="not-json"))
    running["server"].analysis_service = service
    pair(running)
    try:
        _, result = turn(running, QUERY)
        assert result["dialogue_status"] == "not_completed"
        assert result["dialogue_evidence_mode"] is None
        assert result["dialogue_reply_characters"] == 0
        assert len(peer.calls) == profile.application_turns_reserved == 1
        assert request(running, "POST", "/api/dialogue-tickets", {"consent": True})[0] == 409
    finally:
        service.close()

"""Personal Web v2 with real Core/SQLite and an injected local-model port only."""

import json
from dataclasses import replace

import pytest
from inference_service.chat_completions_provider import ChatCompletionsInferenceProvider
from test_conversation_history_restart_http import get
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_natural_dialogue_tools_core import MixedPeer

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration
from apps.jarvis_api.local_conversation_profile import LocalConversationProfile

MODEL = "qwen3:4b-instruct"
V2 = "jarvis-local-dialogue-tools-v2"
ISSUE = "/api/dialogue-tickets"
SUBMIT = "/api/dialogue"
GREETING = "Olá! Minha cor preferida é cobalto."
QUESTION = "Como estão os indicadores nas duas fichas?"
FOLLOW = "Qual é a minha cor preferida?"
REPORTS = {"documentation": "13 itens revisados.", "observability": "p95 de 170 ms."}


def _respond(payload, proposal):
    if payload["query"] == QUESTION:
        return  # MixedPeer reads and quotes the actual synthetic reports.
    records = payload["conversation_recall"]["records"]
    origin = next((row for row in records if row["speaker"] == "user"
                   and row["content"] == GREETING), None)
    recall = dict(status="not_found", value=None, source_id=None, quote=None)
    reply = "Olá!" if payload["query"] == GREETING else "Não sei."
    if origin:
        reply = origin["content"]
        recall = dict(status="found", value=reply, source_id=origin["source_id"], quote=reply)
    proposal.clear()
    proposal.update(kind="reply", reply=reply, recall=recall)


class LocalPeer(MixedPeer):
    provider_id = ChatCompletionsInferenceProvider.provider_id
    evidence_mode = "injected_transport"

    def infer(self, value, *, cancellation=None):
        assert value.model == MODEL and 0 < value.timeout_seconds <= 85
        result = super().infer(value, cancellation=cancellation)
        return replace(result, provider_id=self.provider_id, evidence_mode=self.evidence_mode)


@pytest.fixture
def personal(tmp_path, running):
    reports = {key: tmp_path / (key + ".txt") for key in REPORTS}
    for key, path in reports.items():
        path.write_text(REPORTS[key], encoding="utf-8")
    peer = LocalPeer(after=_respond)
    profile = LocalConversationProfile(
        authorized=True, reports=reports, timeout_seconds=85, max_application_turns=6,
        include_canonical_history=True, acknowledge_upstream_egress=True, port_factory=lambda: peer,
    )
    workspace = ConversationWorkspace(tmp_path / "workspace", authorized=True)
    service = AnalysisService(workspace.runtime_dir, conversation_workspace=workspace,
                              conversation_profile=profile, adaptive_dialogue=True)
    running["server"].analysis_service = service
    try:
        pair(running)
        yield running, profile, peer
    finally:
        service.close()


def _issue(ctx, options):
    selected = get(ctx, "/api/conversations")["selected_conversation_id"]
    return request(ctx, "POST", ISSUE, options,
                   headers={"X-Jarvis-Conversation": selected or "none"})


def _turn(ctx, query, *, all_reports=False, evidence="injected_transport"):
    options = {"consent": True}
    if all_reports:
        options["coverage"] = "all_authorized"
    code, _, raw = _issue(ctx, options)
    assert code == 201 and json.loads(raw)["schema_version"] == V2
    ticket = json.loads(raw)["ticket"]
    body = {"ticket": ticket, "query": query, **options}
    assert request(ctx, "POST", SUBMIT, body)[0] == 202
    ctx["server"].analysis_service._worker.join(15)
    envelope = get(ctx, "/api/results/" + ticket)
    assert envelope["schema_version"] == V2 and envelope["status"] == "completed"
    result = envelope["result"]
    assert result["dialogue_tools_status"] == "completed"
    assert result["dialogue_tools_evidence_mode"] == evidence
    assert result["authority"] == "none"
    return result


def test_local_chat_requires_consent_at_issue_and_submit_no_client_model(personal):
    ctx, profile, peer = personal
    assert profile.interaction_scope == "dialogue_tools"
    code, _, html = request(ctx, "GET", "/")
    assert code == 200 and b'data-local-dialogue="true"' in html
    assert request(ctx, "GET", "/api/agents")[0] == 409
    assert _issue(ctx, {"consent": True, "model": MODEL})[0] == 400
    for consent in (False, 1, "true"):
        assert _issue(ctx, {"consent": consent})[0] == 400
    code, _, raw = _issue(ctx, {"consent": True})
    assert code == 201
    body = {"ticket": json.loads(raw)["ticket"], "query": GREETING}
    assert request(ctx, "POST", SUBMIT, body)[0] == 400
    assert request(ctx, "POST", SUBMIT, body | {"consent": False})[0] == 400
    assert profile.application_turns_reserved == 0 and not peer.payloads


def test_local_reply_reports_followup_isolated_control_and_budget(personal):
    check_personal_flow(*personal, evidence="injected_transport")


def check_personal_flow(ctx, profile, peer, *, evidence):
    greeting = _turn(ctx, GREETING, evidence=evidence)
    assert dialogue_tools_narration(greeting, adaptive=True) == "Olá!"
    assert greeting["dialogue_tools_observation_count"] == 0
    assert profile.application_turns_reserved == len(peer.payloads) == 1
    selected = get(ctx, "/api/conversations")["selected_conversation_id"]

    report = _turn(ctx, QUESTION, all_reports=True, evidence=evidence)
    assert report["dialogue_tools_observation_count"] == 2
    assert profile.application_turns_reserved == len(peer.payloads) == 4
    first = peer.payloads[1]["continuation"]
    assert set(first["required_unread_resource_ids"]) == set(REPORTS)
    assert first["allowed_response_kinds"] == ["tool_call"]
    for source, quote in REPORTS.items():
        assert f'Selected report: "{source}"\nObserved quote: "{quote}"' in report["response_text"]

    follow = _turn(ctx, FOLLOW, evidence=evidence)
    assert dialogue_tools_narration(follow, adaptive=True) == GREETING
    assert follow["dialogue_tools_observation_count"] == 0
    archived = get(ctx, f"/api/conversations/{selected}/turns")["turns"]
    assert [row["result"] for row in archived] == [greeting, report, follow]
    assert profile.application_turns_reserved == len(peer.payloads) == 5

    assert request(ctx, "POST", "/api/conversations", {})[0] == 201
    control = _turn(ctx, FOLLOW, evidence=evidence)
    assert dialogue_tools_narration(control, adaptive=True) == "Não sei."
    assert not peer.payloads[-1]["conversation_recall"]["records"]
    assert "cobalto" not in control["response_text"]
    assert _issue(ctx, {"consent": True})[0] == 409
    assert profile.application_turns_reserved == len(peer.payloads) == 6


def test_reopen_local_after_restart_no_replay_no_report_required_for_history(tmp_path):
    from test_conversation_history_restart_http import select, start, stop

    paths = {key: tmp_path / (key + ".txt") for key in REPORTS}
    for key, path in paths.items():
        path.write_text(REPORTS[key], encoding="utf8")
    def open_personal():
        peer = LocalPeer(after=_respond)
        profile = LocalConversationProfile(
            authorized=True, reports=paths, timeout_seconds=85, max_application_turns=6,
            include_canonical_history=True, acknowledge_upstream_egress=True,
            port_factory=lambda: peer,
        )
        return start(tmp_path / "reopen", profile, adaptive=True), peer

    first, _ = open_personal()
    try:
        pair(first)
        hello = _turn(first, GREETING)
        report = _turn(first, QUESTION, all_reports=True)
        key = get(first, "/api/conversations")["selected_conversation_id"]
        status, _, body = _issue(first, {"consent": True})
        assert status == 201
        ticket = json.loads(body)["ticket"]
    finally:
        stop(first)
        first["workspace"].close()
    for path in paths.values():
        path.write_text("Changed after shutdown.", encoding="utf8")

    second, peer = open_personal()
    try:
        pair(second)
        select(second, key)
        archive = get(second, f"/api/conversations/{key}/turns")["turns"]
        assert [row["result"] for row in archive] == [hello, report]
        assert request(second, "POST", SUBMIT, {
            "ticket": ticket, "query": FOLLOW, "consent": True,
        })[0] in (400, 403, 404, 409)
        assert not peer.payloads
        reply = _turn(second, FOLLOW)
        assert dialogue_tools_narration(reply, adaptive=True) == GREETING
        assert len(peer.payloads) == 1
        assert reply["dialogue_tools_observation_count"] == 0
    finally:
        stop(second)
        second["workspace"].close()

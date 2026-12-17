"""Only the host can resolve a Web coverage selector into admitted reports."""
import json

from test_adaptive_web import QUESTION, SOURCES, V2, open_host
from test_durable_conversation_service import identity
from test_local_dialogue_tools_web import NativeMixedPeer, configured
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_web_agent_conversations import create

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.conversation_workspace import ConversationWorkspace

ALL = {"consent": True, "coverage": "all_authorized"}
ISSUE = "/api/dialogue-tickets"
SUBMIT = "/api/dialogue"


def test_web_requires_whole_host_catalog_even_if_model_stops_early(tmp_path, running):
    def stop_early(payload, proposal):
        if payload["observations"]:
            first = payload["observations"][0]
            proposal.clear()
            proposal.update(kind="final", analysis="Tudo verificado.",
                            citations=[dict(call_id=first["call_id"], quote=first["text"])],
                            recall=dict(status="not_found", value=None, quote=None, source_id=None))

    service, peer = open_host(tmp_path, peer=NativeMixedPeer(after=stop_early))
    running["server"].analysis_service = service
    try:
        assert b'data-adaptive-dialogue="true"' in request(running, "GET", "/")[2]
        pair(running)
        headers = {"X-Jarvis-Conversation": "none"}
        code, _, raw = request(running, "POST", ISSUE, ALL, headers=headers)
        assert code == 201 and json.loads(raw)["schema_version"] == V2
        key = json.loads(raw)["ticket"]
        assert service._tickets[key].required_reports == SOURCES
        assert not peer.payloads and b"documentation" not in raw
        query = {"ticket": key, "query": QUESTION, "consent": True}
        assert request(running, "POST", SUBMIT, query)[0] == 403
        assert request(running, "POST", SUBMIT, query | ALL | {"consent": False})[0] == 400
        assert not peer.payloads
        assert request(running, "POST", SUBMIT, query | ALL)[0] == 202
        service._worker.join(15)
        code, _, raw = request(running, "GET", "/api/results/" + key)
        assert code == 200
        result = json.loads(raw)["result"]
        assert result["dialogue_tools_status"] == "partial"
        assert result["dialogue_tools_observation_count"] == 1
        assert "13 reviewed items" in result["response_text"]
        assert "Tudo verificado" not in result["response_text"]
        assert len(peer.payloads) == 2
        assert all(set(row["available_resource_ids"]) == set(SOURCES) for row in peer.payloads)
    finally:
        service.close()


def test_open_ticket_cannot_be_upgraded_or_given_free_form_sources(tmp_path, running):
    unused, profile, peer, _ = configured(tmp_path / "source")
    unused.close()
    service = AnalysisService(tmp_path / "http", conversation_profile=profile,
                              adaptive_dialogue=True)
    running["server"].analysis_service = service
    try:
        pair(running)
        for value in (None, True, "../file", "documentation", list(SOURCES), {"all": True}):
            assert request(running, "POST", ISSUE, ALL | {"coverage": value})[0] == 400
        assert request(running, "POST", ISSUE, ALL | {"required_reports": []})[0] == 400
        assert request(running, "POST", ISSUE, ALL | {"consent": False})[0] == 400
        assert request(running, "POST", "/api/conversation-tickets", ALL)[0] == 400
        code, _, raw = request(running, "POST", ISSUE, {"consent": True})
        assert code == 201
        key = json.loads(raw)["ticket"]
        assert service._tickets[key].required_reports == ()
        query = {"ticket": key, "query": QUESTION}
        assert request(running, "POST", SUBMIT, query | ALL)[0] == 403
        assert request(running, "POST", SUBMIT, query | ALL | {"coverage": []})[0] == 400
        assert not peer.payloads and profile.application_turns_reserved == 0
    finally:
        service.close()


def test_disabled_v1_does_not_offer_or_accept_coverage(tmp_path, running):
    service, peer = open_host(tmp_path, enabled=False)
    running["server"].analysis_service = service
    try:
        assert b'data-adaptive-dialogue="false"' in request(running, "GET", "/")[2]
        pair(running)
        headers = {"X-Jarvis-Conversation": "none"}
        assert request(running, "POST", ISSUE, ALL, headers=headers)[0] == 400
        assert not peer.payloads and not service._tickets
        code, _, raw = request(running, "POST", ISSUE, {"consent": True}, headers=headers)
        assert code == 201
        assert json.loads(raw)["schema_version"] == "jarvis-local-dialogue-tools-v1"
    finally:
        service.close()


def test_changed_catalog_is_refused_before_inference(tmp_path, running):
    unused, profile, peer, _ = configured(tmp_path / "source")
    unused.close()
    service = AnalysisService(tmp_path / "http", conversation_profile=profile,
                              adaptive_dialogue=True)
    running["server"].analysis_service = service
    try:
        pair(running)
        code, _, raw = request(running, "POST", ISSUE, ALL)
        assert code == 201
        key = json.loads(raw)["ticket"]
        assert service._tickets[key].required_reports == SOURCES
        profile._reports = profile._reports[:1]
        query = {"ticket": key, "query": QUESTION}
        assert request(running, "POST", SUBMIT, query | ALL)[0] == 409
        assert not peer.payloads and profile.application_turns_reserved == 0
    finally:
        service.close()


def test_agent_conversation_rejects_personal_coverage_no_fallback(tmp_path, running):
    unused, profile, peer, _ = configured(tmp_path / "source")
    unused.close()
    workspace = ConversationWorkspace(tmp_path / "workspace", authorized=True)
    service = AnalysisService(workspace.runtime_dir, conversation_workspace=workspace,
                              conversation_profile=profile, adaptive_dialogue=True,
                              enable_agent_profiles=True)
    running["server"].analysis_service = service
    try:
        owner = identity("a")
        agent = create(service, owner, "Revisor", "Revise os relatórios.")
        chat = service.agent_conversation_create(owner, agent["agent_id"])["conversation_id"]
        pair(running)
        headers = {"X-Jarvis-Conversation": chat}
        assert request(running, "POST", ISSUE, ALL, headers=headers)[0] == 409
        assert not peer.payloads and not service._tickets
        code, _, raw = request(running, "POST", ISSUE, {"consent": True}, headers=headers)
        assert code == 201
        assert json.loads(raw)["schema_version"] == "jarvis-local-dialogue-tools-v1"
    finally:
        service.close()

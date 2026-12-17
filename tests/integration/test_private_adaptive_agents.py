"""Private agent tickets must never borrow the personal or a sibling catalogue."""
import json

import pytest
from test_agent_provider_routes import LocalPeer, create
from test_durable_conversation_service import ask, identity
from test_local_dialogue_tools_web import GREETING, QUERY, configured
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_studio_destinations import MODEL, StudioPeer, local

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration

ISSUE, SEND = "/api/dialogue-tickets", "/api/dialogue"
ALL = {"consent": True, "coverage": "all_authorized"}
V2 = "jarvis-local-dialogue-tools-v2"


def host(root, **changes):
    unused, profile, native, _ = configured(root / "primary")
    unused.close()
    workspace = ConversationWorkspace(root / "private", authorized=True)
    local_peer, studio_peer = LocalPeer(), StudioPeer()
    kwargs = dict(
        conversation_workspace=workspace, conversation_profile=profile, enable_agent_profiles=True,
        local_agent_profile=local(root, None, local_peer),
        studio_agent_profile=local(root, MODEL, studio_peer), adaptive_dialogue=True,
        adaptive_agents=True,
    )
    return AnalysisService(workspace.runtime_dir, **(kwargs | changes)), {
        "default": native, "ollama-qwen": local_peer, "lmstudio": studio_peer,
    }


@pytest.mark.parametrize("required", [False, True])
@pytest.mark.parametrize(("ref", "expected"), [
    ("lmstudio", "Studio: 27 entries."),
    ("ollama-qwen", "Ollama: 15 entries."),
    ("default", "13 reviewed items"),
])
def test_ask_agent_over_http(tmp_path, running, ref, expected, required):
    service, peers = host(tmp_path)
    owner = identity("a")
    running["server"].analysis_service = service
    try:
        agent_id = create(service, owner, ref)
        active = service.agent_context(owner)["conversation_id"]
        pair(running)
        choice = ALL if required else {"consent": True}
        headers = {"X-Jarvis-Conversation": active}
        code, _, raw = request(running, "POST", ISSUE, choice, headers=headers)
        assert code == 201 and json.loads(raw)["schema_version"] == V2
        ticket = json.loads(raw)["ticket"]
        query = {"ticket": ticket, "query": "O que consta na documentação? Cite a fonte."}
        other = {"consent": True} if required else ALL
        assert request(running, "POST", SEND, query | other)[0] == 403
        assert not any(p.payloads for p in peers.values())
        assert request(running, "POST", SEND, query | choice)[0] == 202
        service._worker.join(15)
        assert not service._worker.is_alive()
        path = "/api/results/" + ticket
        code, _, raw = request(running, "GET", path)
        assert code == 200
        outcome = json.loads(raw)
        assert outcome["status"] == "completed", outcome
        result = outcome["result"]
        assert result["dialogue_tools_status"] == "completed"
        assert expected in dialogue_tools_narration(result, adaptive=True)
        quotes = [json.loads(line.removeprefix("Observed quote: "))
                  for line in result["response_text"].splitlines()
                  if line.startswith("Observed quote: ")]
        assert any(expected in text for text in quotes)
        assert json.loads(request(running, "GET", path)[2]) == outcome
        assert request(running, "POST", SEND, query | choice)[0] == 403
        assert all(not peer.payloads for key, peer in peers.items() if key != ref)
        sources = {"documentation", "observability"} if ref == "default" else {"documentation"}
        payloads = peers[ref].payloads
        assert len(payloads) == len(sources) + 1
        assert quotes == [r["text"] for r in payloads[-1]["observations"]]
        for p in payloads:
            assert p["agent_context"]["agent_id"] == agent_id
            assert p["agent_context"]["role"] == "Help briefly."
            assert set(p["available_resource_ids"]) == sources
    finally:
        service.close()


def test_greeting_and_cross_catalogue_obligation(tmp_path):
    def direct_reply(payload, proposal):
        assert not payload["observations"]
        proposal.clear()
        proposal.update(kind="reply", reply="Oi!",
                        recall=dict(status="not_found", value=None, quote=None, source_id=None))

    service, peers = host(tmp_path)
    owner = identity("b")
    try:
        create(service, owner, "lmstudio")
        # The default synthetic peer always reads if tools are on offer.
        # Exercise the other legal choice without changing the catalogue.
        peers["lmstudio"].after = direct_reply
        _, greeting = ask(service, owner, GREETING)
        peers["lmstudio"].after = None
        assert greeting["dialogue_tools_reply_kind"] == "dialogue"
        assert peers["lmstudio"].payloads[0]["available_resource_ids"] == ["documentation"]
        assert greeting["dialogue_tools_observation_count"] == 0
        assert len(peers["lmstudio"].payloads) == 1
        # A trusted host may name an obligation. This does not grant access
        # to the identically named resource in the personal account.
        ticket = service.issue_dialogue_ticket(
            owner, consent=True, required_reports=("documentation", "observability"),
        )["ticket"]
        service.submit_dialogue(owner, ticket, QUERY, consent=True)
        service._worker.join(15)
        value = service.get_result(owner, ticket)["result"]
        assert value["dialogue_tools_status"] == "partial"
        assert value["dialogue_tools_error_code"] == "report_gap"
        assert value["dialogue_tools_observation_count"] == 1
        assert "170ms" not in value["response_text"]
        assert not peers["default"].payloads
        for payload in peers["lmstudio"].payloads:
            assert payload["available_resource_ids"] == ["documentation"]
        # A stopped destination cannot fall back to its neighbour.
        with pytest.raises(LocalWebRejected):
            service.issue_dialogue_ticket(owner, consent=True)
        create(service, owner, "ollama-qwen")
        peers["ollama-qwen"].after = direct_reply
        ask(service, owner, GREETING)
        assert len(peers["ollama-qwen"].payloads) == 1
        assert not peers["ollama-qwen"].payloads[0]["conversation_recall"]["records"]
        assert not peers["default"].payloads
    finally:
        service.close()

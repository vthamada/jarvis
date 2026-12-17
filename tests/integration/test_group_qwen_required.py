"""The group contract can replace proposals, never authorization or evidence."""

import pytest
from test_adaptive_group_dialogue import QUOTES, _observe_reads
from test_durable_conversation_service import identity
from test_group_chat_review_once import finished
from test_group_required_sources import SOURCES, _assert_bound_receipt, _quotes, _required
from test_web_group_chat_flow import replies
from test_web_local_conversation import LocalPeer

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.local_conversation_profile import LocalConversationProfile


@pytest.mark.parametrize("case", ["required", "free", "bad_quote"])
def test_qwen_group_read_budget_and_provenance(tmp_path, monkeypatch, case):
    reads = _observe_reads(monkeypatch)
    paths = {}
    for name, text in zip(SOURCES, QUOTES, strict=True):
        paths[name] = tmp_path / (name + ".txt")
        paths[name].write_text(text, encoding="utf8")

    def corrupt(_, value):
        if case == "bad_quote" and value["kind"] == "final":
            value["citations"][0]["quote"] = "not in either source"

    peer = LocalPeer(after=corrupt)
    profile = LocalConversationProfile(
        authorized=True, reports=paths, timeout_seconds=30, max_application_turns=3,
        include_canonical_history=True, acknowledge_upstream_egress=True, port_factory=lambda: peer,
    )
    workspace = ConversationWorkspace(tmp_path / "workspace", authorized=True)
    service = AnalysisService(
        workspace.runtime_dir, conversation_workspace=workspace, conversation_profile=profile,
        local_agent_profile=profile, enable_agent_profiles=True, adaptive_dialogue=True,
        adaptive_agents=True, adaptive_groups=True,
    )
    try:
        owner = identity("e")
        for name in ("Lia", "Raul"):
            rows = service.agent_create(owner, name=name, role="Review carefully.",
                                        model_ref="ollama-qwen")
        author, other = rows["agents"]
        group = service.agent_group_create(
            owner, title="Team", agent_ids=[author["agent_id"], other["agent_id"]],
        )["groups"][0]
        body = _required(group, author)
        if case == "free":
            del body["coverage"]
        receipt = finished(service, owner, body)
        if case != "free":
            _assert_bound_receipt(service, owner, body, receipt)
        assert reads == SOURCES
        guidance = peer.payloads[0]["agent_context"]["expecting"]
        if case == "free":
            assert "source_id original" in guidance and "not_found" in guidance
        else:
            assert not guidance
        expected_turns = 3 if case == "free" else 1
        assert len(peer.payloads) == profile.application_turns_reserved == expected_turns
        assert peer.payloads[-1]["continuation"]["allowed_response_kinds"] == ["final"]
        assert [item["text"] for item in peer.payloads[-1]["observations"]] == QUOTES
        reply, = replies(service.group_chat(owner, group["group_id"]))
        result = reply["projection"]["result"]
        expected_status = "partial" if case == "bad_quote" else "completed"
        assert result["dialogue_tools_status"] == expected_status
        assert _quotes(result) == QUOTES
        assert "not in either source" not in result["response_text"]
    finally:
        service.close()

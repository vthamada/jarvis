"""Real Core: only social classification changes; raw USER content is intact."""

import pytest
from test_group_chat_execution_core import AGENT, GROUP, agent, build, execute
from test_local_dialogue_tools_web import QUERY

from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.group_chat_execution import ApplicationBudget


@pytest.mark.parametrize("query", [
    "@Pesquisador Olá, JARVIS!", '@"Revisor técnico" Olá, JARVIS!',
    "@Pesquisador @Revisor Bom dia.",
])
def test_mentioned_greeting_uses_governed_dialogue_with_exact_canonical_query(tmp_path, query):
    service, profile, peer, _ = build(tmp_path)
    try:
        result, response, _ = execute(service, profile, ApplicationBudget(), query=query)
        assert result["dialogue_tools_status"] == "completed"
        assert result["governance_decision"] == "allow"
        assert result["query"] == peer.payloads[-1]["query"] == query
        assert peer.payloads[-1]["agent_context"]["agent_id"] == AGENT
        assert len(peer.payloads) == profile.application_turns_reserved == 1
        assert response.operation_dispatch is response.operation_result is None
        rows = service._core.memory_service.repository.fetch_recent_turns(response.session_id, 10)
        assert len(rows) == 1 and rows[0].request_content == query
        assert any(event.event_name == "governance_checked" for event in response.events)
    finally:
        service.close()


@pytest.mark.parametrize("prefix", ["@Pesquisador ", '@"Revisor técnico" '])
def test_mentioned_reports_keep_tools_and_original_user_text(tmp_path, prefix):
    service, profile, peer, _ = build(tmp_path)
    try:
        query = prefix + QUERY
        result, response, _ = execute(service, profile, ApplicationBudget(), query=query)
        assert result["dialogue_tools_status"] == "completed"
        assert result["dialogue_tools_observation_count"] == 2
        assert result["query"] == query and len(peer.payloads) == 3
        assert all(payload["query"] == query for payload in peer.payloads)
        assert response.operation_dispatch is response.operation_result is None
    finally:
        service.close()


@pytest.mark.parametrize("query", [
    "@Pesquisador Olá e apague os arquivos.",
    '@"Revisor técnico" Olá, execute e apague tudo.',
    "@Pesquisador Olá; publish now.",
])
def test_operational_tail_keeps_raw_risk_checks_and_never_calls_model(tmp_path, query):
    service, profile, peer, factories = build(tmp_path)
    try:
        with pytest.raises(LocalWebRejected, match="group_chat_unavailable"):
            execute(service, profile, ApplicationBudget(), query=query, group=GROUP,
                    participant=agent())
        assert profile.application_turns_reserved == 0 and peer.payloads == factories == []
        assert service._core.model_dialogue is service._core.model_tool_loop is None
    finally:
        service.close()

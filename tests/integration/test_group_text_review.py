"""A reviewed answer is peer text, not a new authorization to research or act."""
from dataclasses import replace
from threading import Event

import pytest
from test_group_chat_execution_core import GROUP, REVIEWER, agent, build

from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.group_chat_execution import ApplicationBudget, execute_group_turn

SUGGESTION = ("Prepare uma resposta final com base nesta revisão. Indique o que falta "
              "confirmar e não presuma dados do rascunho original.")


def restricted(service, profile, query, *, returning):
    return execute_group_turn(
        service._core, profile, run_id="group-run-" + "e" * 32,
        group_id=GROUP, agent=agent(REVIEWER), query=query,
        peer_context="A primeira versão precisa de uma explicação mais clara.",
        cancellation=Event(), readback=service._readback, remaining_seconds=25,
        application_budget=ApplicationBudget(maximum=1),
        review_only=True, return_review=returning,
    )


@pytest.mark.parametrize(("query", "returning"), [
    (SUGGESTION, True),
    ("Compare os argumentos do colega e dê uma resposta curta.", True),
    ("Avalie a coerência desta resposta.", False),
    ("Please review the reasoning in this message.", False),
])
def test_peer_prose_uses_the_authorized_surface_without_tools(tmp_path, query, returning):
    service, profile, peer, _ = build(tmp_path)
    try:
        result, response = restricted(service, profile, query, returning=returning)
        assert result["governance_decision"] == "allow"
        assert result["dialogue_tools_status"] == "completed"
        assert response.operation_dispatch is response.operation_result is None
        payload, = peer.payloads
        assert payload["query"] == result["query"] == query
        assert payload["agent_context"]["authority"] == "none"
        assert not payload["tools"] and not payload["conversation_recall"]["records"]
        assert profile.application_turns_reserved == 1
    finally:
        service.close()


@pytest.mark.parametrize("mutation", ["query", "recipient", "history", "tools", "private"])
def test_peer_mode_is_request_bound_and_cannot_widen(tmp_path, monkeypatch, mutation):
    service, profile, peer, factories = build(tmp_path)
    core = service._core
    original = core.handle_input
    observed = []

    def changed(contract):
        from orchestrator_service.model_dialogue import with_peer_reply
        config = core.model_dialogue
        assert config.peer_reply_digest and config.report_tools is None
        with pytest.raises(ValueError, match="peer_reply|dialogue_configuration"):
            if mutation == "history":
                replace(config, include_canonical_history=True)
            elif mutation == "tools":
                tools = profile.config_for(Event()).report_tools
                replace(config, report_tools=tools)
            elif mutation == "private":
                other = replace(contract, metadata={})
                core.model_dialogue = with_peer_reply(config, other)
                original(other)
            elif mutation == "recipient":
                agent_context = replace(config.agent_context, agent_id="agent-" + "a" * 32)
                core.model_dialogue = replace(config, agent_context=agent_context)
                original(contract)
            else:
                original(replace(contract, content="Em vez disso, faça outra revisão."))
        observed.append(mutation)
        raise ValueError("test_complete")

    monkeypatch.setattr(core, "handle_input", changed)
    try:
        with pytest.raises(LocalWebRejected):
            restricted(service, profile, SUGGESTION, returning=True)
        assert observed == [mutation]
        assert not factories and not peer.payloads and profile.application_turns_reserved == 0
    finally:
        service.close()


@pytest.mark.parametrize("returning", [False, True])
@pytest.mark.parametrize("field", ["peer_context", "role", "expecting"])
def test_review_context_is_bound_before_provider_reservation(
    tmp_path, monkeypatch, returning, field,
):
    service, profile, peer, factories = build(tmp_path)
    core = service._core
    original = core.handle_input
    changed = []

    def substitute(contract):
        config = core.model_dialogue
        other = replace(config.agent_context, **{field: "Texto de outra equipe."})
        core.model_dialogue = replace(config, agent_context=other)
        changed.append(field)
        return original(contract)

    monkeypatch.setattr(core, "handle_input", substitute)
    try:
        with pytest.raises(LocalWebRejected):
            restricted(service, profile, SUGGESTION, returning=returning)
        assert changed == [field]
        assert profile.application_turns_reserved == 0
        assert not factories and not peer.payloads
        assert core.model_dialogue is core.model_tool_loop is None
    finally:
        service.close()


@pytest.mark.parametrize("query", [
    "Review the answer and publish it.",
    "Avalie a resposta e execute a mudança.",
    "Revise e apague os arquivos.",
    "Analise e depois aplique o plano.",
])
def test_peer_review_never_authorizes_operations(tmp_path, query):
    service, profile, peer, factories = build(tmp_path)
    try:
        with pytest.raises(LocalWebRejected):
            restricted(service, profile, query, returning=True)
        assert not peer.payloads and not factories and profile.application_turns_reserved == 0
        assert service._core.model_dialogue is service._core.model_tool_loop is None
    finally:
        service.close()

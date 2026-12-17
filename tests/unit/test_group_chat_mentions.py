"""Mentions resolve only explicit members, without broadcast or model routing."""

import pytest

from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.group_chat_service import resolve_recipients

A, B = "agent-" + "a" * 32, "agent-" + "b" * 32
AGENTS = [{"agent_id": A, "name": "Pesquisador", "status": "active"},
          {"agent_id": B, "name": "Revisor técnico", "status": "active"}]


@pytest.mark.parametrize("content,provided,wanted", [
    ("@Pesquisador compare os relatórios.", [], [A]),
    ('@"Revisor técnico" revise.', [], [B]),
    ('@Pesquisador @"Revisor técnico" comparem.', [], [A, B]),
    ("@" + A + " olá.", [], [A]),
    ("Compare os relatórios", [B], [B]),
    ("Contato contato@dominio.example", [A], [A]),
    ("@@literal no texto", [A], [A]),
    ("@Pesquisador @Pesquisador olá", [A], [A]),
])
def test_explicit_mentions_or_recipient(content, provided, wanted):
    assert resolve_recipients(content, provided, AGENTS) == wanted


@pytest.mark.parametrize("content,provided", [
    ("Sem destinatário", []), ("@Desconhecido olá", []),
    ("@Pesquisador olá", [B]), ("Olá", [A, A]), ("Olá", ["https://evil.invalid"]),
    ("Olá", A), ("", [A]),
])
def test_unknown_ambiguous_or_conflicting_input_never_resolves(content, provided):
    with pytest.raises(LocalWebRejected):
        resolve_recipients(content, provided, AGENTS)


def test_duplicate_name_requires_id_and_paused_member_refuses():
    duplicate = [AGENTS[0], {**AGENTS[1], "name": "Pesquisador"}]
    with pytest.raises(LocalWebRejected):
        resolve_recipients("@Pesquisador olá", [], duplicate)
    assert resolve_recipients("@" + A + " olá", [], duplicate) == [A]
    paused = [{**AGENTS[0], "status": "paused"}, AGENTS[1]]
    with pytest.raises(LocalWebRejected):
        resolve_recipients("@Pesquisador olá", [], paused)

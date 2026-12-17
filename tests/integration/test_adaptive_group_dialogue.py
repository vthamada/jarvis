"""Grupo real, Core e SQLite; somente a fronteira de inferência é sintética."""

import json
from contextlib import contextmanager

from operational_service.adapters.local_report_reader import LocalReportReader
from test_durable_conversation_service import identity
from test_group_chat_review_once import finished, request
from test_local_dialogue_tools_web import FOLLOW, NativeMixedPeer, configured
from test_web_group_chat_flow import replies, roster, send

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import ADAPTIVE_DIALOGUE_SCHEMA
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration

OPEN = "O que merece atenção hoje?"
GREETING = "Olá! Meu marcador é safira."
QUOTES = ["Documentation has 13 reviewed items.", "Observability p95 is 170ms."]


def _choose(payload, proposal):
    # Para a pergunta aberta, o peer segue as leituras e citações de MixedPeer
    # apenas se a oferta do Core permitir. Saudação e memória dispensam leituras.
    if payload["query"] not in (GREETING, FOLLOW):
        return
    recall = dict(status="not_found", value=None, source_id=None, quote=None)
    if payload["query"] == FOLLOW:
        for row in payload["conversation_recall"]["records"]:
            if row["speaker"] == "user":
                recall = dict(status="found", value=row["content"], quote=row["content"],
                              source_id=row["source_id"])
                break
    proposal.clear()
    proposal.update(kind="reply", reply="Olá!", recall=recall)


@contextmanager
def _host(root, *, enabled=True, maximum=4):
    unused, profile, peer, _ = configured(
        root / "synthetic", peer=NativeMixedPeer(after=_choose), maximum=maximum, lexical=True,
    )
    unused.close()
    workspace = ConversationWorkspace(root / "workspace", authorized=True)
    # O controle omite a opção para verificar o padrão, sem desativar agentes privados.
    options = {"adaptive_groups": True} if enabled else {}
    service = AnalysisService(
        workspace.runtime_dir, conversation_workspace=workspace, conversation_profile=profile,
        enable_agent_profiles=True, adaptive_dialogue=True, adaptive_agents=True, **options,
    )
    try:
        yield service, profile, peer
    finally:
        service.close()


def _observe_reads(monkeypatch):
    calls = []
    read = LocalReportReader.read

    def record(reader, resource, **kwargs):
        calls.append(resource)
        return read(reader, resource, **kwargs)

    monkeypatch.setattr(LocalReportReader, "read", record)
    return calls


def test_open_request_reads_two_sources_and_reviewer_receives_only_public_answer(
    tmp_path, monkeypatch,
):
    reads = _observe_reads(monkeypatch)
    owner = identity("a")
    with _host(tmp_path) as (service, profile, peer):
        author, reviewer, group = roster(service, owner)
        run, page = send(service, owner, group, OPEN, recipients=[author["agent_id"]])
        assert run["parent_message_id"] is None
        report, = replies(page)
        assert report["speaker_agent_id"] == author["agent_id"]
        assert report["projection"]["schema_version"] == ADAPTIVE_DIALOGUE_SCHEMA
        result = report["projection"]["result"]
        assert result["query"] == OPEN and result["dialogue_tools_status"] == "completed"
        assert result["dialogue_tools_observation_count"] == 2
        quotes = [json.loads(line.removeprefix("Observed quote: "))
                  for line in result["response_text"].splitlines()
                  if line.startswith("Observed quote: ")]
        assert reads == ["documentation", "observability"]
        assert quotes == QUOTES == [item["text"] for item in peer.payloads[-1]["observations"]]
        assert len(peer.payloads) == profile.application_turns_reserved == 3
        for payload in peer.payloads:
            assert payload["agent_context"]["agent_id"] == author["agent_id"]
            assert not payload["agent_context"]["peer_context"]
        public = dialogue_tools_narration(result, adaptive=True)
        assert all(quote in public for quote in QUOTES)

        review = request(group, report, reviewer)
        receipt = finished(service, owner, review)
        assert receipt["status"] == "completed"
        last = peer.payloads[-1]
        assert last["tools"] == [] and last["conversation_recall"]["records"] == []
        assert last["agent_context"]["agent_id"] == reviewer["agent_id"]
        assert json.loads(last["agent_context"]["peer_context"]) == [
            {"speaker_agent_id": author["agent_id"], "content": public},
        ]
        assert service.group_send(owner, **review) == receipt
        assert len(peer.payloads) == profile.application_turns_reserved == 4
        assert reads == ["documentation", "observability"]


def test_greeting_then_user_recall_after_restart_does_not_cross_rooms(tmp_path, monkeypatch):
    reads = _observe_reads(monkeypatch)
    owner = identity("a")
    with _host(tmp_path, maximum=1) as (service, profile, peer):
        author, reviewer, group = roster(service, owner)
        targets = [author["agent_id"]]
        _, page = send(service, owner, group, GREETING, recipients=targets)
        greeting, = replies(page)
        assert greeting["projection"]["schema_version"] == ADAPTIVE_DIALOGUE_SCHEMA
        assert greeting["projection"]["result"]["dialogue_tools_observation_count"] == 0
        assert set(peer.payloads[0]["available_resource_ids"]) == {"documentation", "observability"}
        assert not reads
        assert len(peer.payloads) == profile.application_turns_reserved == 1

    owner = identity("b")
    with _host(tmp_path, maximum=2) as (service, profile, peer):
        assert service.group_chat(owner, group["group_id"]) == page
        assert not peer.payloads and not profile.application_turns_reserved
        _, resumed = send(service, owner, group, FOLLOW, recipients=targets)
        answer = replies(resumed)[-1]["projection"]
        assert answer["schema_version"] == ADAPTIVE_DIALOGUE_SCHEMA
        assert GREETING in dialogue_tools_narration(answer["result"], adaptive=True)
        records = peer.payloads[0]["conversation_recall"]["records"]
        assert any(row["speaker"] == "user" and row["content"] == GREETING for row in records)
        assert not peer.payloads[0]["agent_context"]["peer_context"]

        groups = service.agent_group_create(
            owner, title="Controle", agent_ids=[author["agent_id"], reviewer["agent_id"]],
        )["groups"]
        other, = [row for row in groups if row["group_id"] != group["group_id"]]
        _, control = send(service, owner, other, FOLLOW, recipients=targets)
        assert peer.payloads[-1]["conversation_recall"]["records"] == []
        assert not peer.payloads[-1]["agent_context"]["peer_context"]
        assert "safira" not in json.dumps([peer.payloads[-1], replies(control)])
        assert len(peer.payloads) == profile.application_turns_reserved == 2
        assert not reads


def test_same_open_request_without_group_opt_in_keeps_legacy_dialogue(tmp_path, monkeypatch):
    reads = _observe_reads(monkeypatch)
    owner = identity("a")
    with _host(tmp_path, enabled=False) as (service, profile, peer):
        author, _, group = roster(service, owner)
        _, page = send(service, owner, group, OPEN, recipients=[author["agent_id"]])
        reply, = replies(page)
        assert reply["projection"]["schema_version"] == "jarvis-local-dialogue-v1"
        assert peer.payloads[0]["tools"] == [] and not reads
        assert len(peer.payloads) == profile.application_turns_reserved == 1

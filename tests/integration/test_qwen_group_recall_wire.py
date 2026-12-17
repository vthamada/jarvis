"""Real profile, Core, persisted group and request encoder. No socket or model."""
import json
from contextlib import contextmanager
from copy import deepcopy

import pytest
from inference_service.local_chat_transport import (
    LocalChatHttpTransport,
    LocalChatTransportError,
    _request_bytes,
)
from test_adaptive_group_dialogue import _observe_reads
from test_durable_conversation_service import identity
from test_web_group_chat_flow import replies, send

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration
from apps.jarvis_api.local_conversation_profile import LocalConversationProfile


@contextmanager
def _session(root, report, maximum):
    workspace = ConversationWorkspace(root, authorized=True)
    profile = LocalConversationProfile(
        authorized=True, reports={"documentation": report}, timeout_seconds=15,
        max_application_turns=maximum, include_canonical_history=True,
        acknowledge_upstream_egress=True,
    )
    service = AnalysisService(
        workspace.runtime_dir, conversation_workspace=workspace, conversation_profile=profile,
        local_agent_profile=profile, enable_agent_profiles=True, adaptive_dialogue=True,
        adaptive_agents=True, adaptive_groups=True,
    )
    try:
        yield service, profile
    finally:
        service.close()


def _bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def test_group_qwen_preserves_all_user_proofs_without_double_history(tmp_path, monkeypatch):
    reads = _observe_reads(monkeypatch)
    samples = []
    report = tmp_path / "report.txt"
    report.write_text("Not needed.", encoding="utf8")
    queries = ["Olá, minha cor é âmbar.", "É apenas uma amostra.", "Vamos continuar."]
    follow = "O que eu disse no começo?"

    def peer(self, payload, **kwargs):
        encoded = _request_bytes(payload, 524288)
        wire = json.loads(encoded)
        samples.append((deepcopy(payload), wire))
        records = json.loads(wire["messages"][-1]["content"])["conversation_recall"]["records"]
        recall = dict(status="not_found", value=None, source_id=None, quote=None)
        if len(records) == 6:
            recall = dict(status="found", value="âmbar", source_id=records[0]["source_id"],
                          quote=records[0]["content"])
        answer = dict(kind="reply", reply=recall["quote"] or "Olá.", recall=recall)
        message = dict(role="assistant", content=json.dumps(answer))
        return _bytes(dict(id="chatcmpl-local", object="chat.completion", model=payload["model"],
                           choices=[dict(index=0, finish_reason="stop", message=message)]))

    monkeypatch.setattr(LocalChatHttpTransport, "__call__", peer)
    root = tmp_path / "workspace"
    with _session(root, report, 3) as (service, profile):
        owner = identity("a")
        for name in ("Lia", "Raul"):
            rows = service.agent_create(owner, name=name, role="Review carefully.",
                                        model_ref="ollama-qwen")
        ids = [row["agent_id"] for row in rows["agents"]]
        group = service.agent_group_create(owner, title="Team", agent_ids=ids)["groups"][0]
        for query in queries:
            send(service, owner, group, query, recipients=ids[:1])
        assert profile.application_turns_reserved == 3
    with _session(root, report, 2) as (service, profile):
        owner = identity("b")
        _, page = send(service, owner, group, follow, recipients=ids[:1])
        reply = replies(page)[-1]["projection"]["result"]
        assert queries[0] in dialogue_tools_narration(reply, adaptive=True)
        proof, = [line.removeprefix("Conversation recall: ")
                  for line in reply["response_text"].splitlines()
                  if line.startswith("Conversation recall: ")]
        assert json.loads(proof) == "Você declarou anteriormente: " + json.dumps(queries[0])
        groups = service.agent_group_create(owner, title="Control", agent_ids=ids)["groups"]
        other, = [row for row in groups if row["group_id"] != group["group_id"]]
        _, control = send(service, owner, other, follow, recipients=ids[:1])
        assert "âmbar" not in json.dumps([samples[-1], replies(control)], ensure_ascii=False)
        assert profile.application_turns_reserved == 2
    assert not reads and len(samples) == 5
    assert samples[0][0] == samples[0][1] and samples[-1][0] == samples[-1][1]
    host, wire = samples[3]
    full = json.loads(host["messages"][-1]["content"])
    compact = json.loads(wire["messages"][-1]["content"])
    assert len(full["history"]) == 3 and "history" not in compact
    before = full["conversation_recall"]["records"]
    after = compact["conversation_recall"]["records"]
    assert [row["content"] for row in before[::2]] == queries
    assert after[::2] == before[::2]
    assert after[1::2] == [
        dict(speaker="assistant", content=row["content"]) for row in before[1::2]
    ]
    assert wire["response_format"] == host["response_format"]
    assert compact["continuation"] == full["continuation"]
    assert compact["continuation"]["allowed_response_kinds"] == ["tool_call", "reply"]
    print("group recall user+system content bytes:", len(_bytes(host["messages"])),
          "->", len(_bytes(wire["messages"])))
    assert len(_bytes(wire["messages"])) < 0.8 * len(_bytes(host["messages"]))
    # The original byte budget, policy and exact equivalence remain mandatory.
    with pytest.raises(LocalChatTransportError, match="request_limit_exceeded"):
        _request_bytes(host, len(_bytes(host)) - 1)
    changed = deepcopy(host)
    changed["messages"][0]["content"] += " Extra host rule."
    for alternate in (changed, dict(host, model="studio")):
        assert _request_bytes(alternate, 524288) == _bytes(alternate)
    full["history"][1]["response"] += "modified"
    changed = deepcopy(host)
    changed["messages"][-1]["content"] = json.dumps(full)
    with pytest.raises(LocalChatTransportError, match="invalid_request_payload"):
        _request_bytes(changed, 524288)

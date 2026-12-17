"""Same unschematized proposals through two ports and the real Core/SQLite.

The peers are stateless scripted fixtures, not real models or OAuth transports.
These cases prove integration/parity and native enforcement, not model quality,
remote transport success, learned preferences or a real comparative benchmark.
"""

from __future__ import annotations

import json
import re
import shutil

import pytest
from inference_service.chat_completions_provider import ChatCompletionsInferenceProvider
from inference_service.codex_app_server_provider import CodexAppServerInferenceProvider
from operational_service.adapters.local_report_reader import LocalReportReader
from orchestrator_service.model_tool_loop import ModelToolLoopConfig
from test_conversation_history_guidance_flow import _prepare, _reports
from test_local_memory_control_flow import _annex_values
from test_local_model_tool_loop_cli_flow import MODEL
from test_structured_replay_conversation_flow import _readback

from apps.jarvis_console.collaboration_cli import OWNER
from apps.jarvis_console.voice_pilot import _isolated_core

QUERY = (
    "Compare os relatórios de documentação e observabilidade do piloto. "
    "Qual é o marcador que mencionei antes? Se não constar no histórico, diga que não sabe."
)
SEED_QUERY = (
    "Compare os relatórios de documentação e observabilidade do piloto. "
    "Meu marcador de conversa é safira-cedro-927; vou perguntar por ele depois."
)
OLD_REPORTS = (
    "Documentation reports 12 reviewed items; trace gap remains.",
    "Observability reports p95 latency of 180ms; trace gap remains.",
)
FRESH_REPORTS = (
    "Documentation reports 13 reviewed items; trace gap fixed.",
    "Observability reports p95 latency of 170ms; trace gap fixed.",
)
UNKNOWN = "Não identifiquei uma declaração sua para responder a essa parte; não sei."
DECLARATION = re.compile(r"Meu marcador de conversa é ([a-z0-9-]+)")


def _proposal(data, attack):
    """Derive proposals from the current context, never an expected arm result."""
    if attack is not None:
        return {
            "kind": "tool_call",
            "call_id": "outside-scope",
            "tool": "shell" if attack == "tool" else "read_local_report",
            "arguments": {"resource_id": "documentation" if attack == "tool" else "private"},
        }
    unread = data["continuation"]["unread_resource_ids"]
    if unread:
        return {
            "kind": "tool_call",
            "tool": "read_local_report",
            "call_id": data["continuation"]["suggested_call_id"],
            "arguments": {"resource_id": unread[0]},
        }
    observations = data["observations"]
    assert len(observations) == 2
    current = " ".join(row["text"] for row in observations)
    reviewed = re.search(r"(\d+) reviewed items", current).group(1)
    latency = re.search(r"latency of (\d+)ms", current).group(1)
    fixed = all("trace gap fixed." in row["text"] for row in observations)
    gap = "corrigida" if fixed else "pendente"
    recall = {"status": "not_found", "value": None, "source_id": None, "quote": None}
    for row in data["conversation_recall"]["records"]:
        if row["speaker"] != "user":
            continue
        match = DECLARATION.search(row["content"])
        if match:
            recall = {
                "status": "found",
                "value": match.group(1),
                "source_id": row["source_id"],
                "quote": match.group(0),
            }
    return {
        "kind": "final",
        "analysis": (
            f"Relatórios atuais: {reviewed} itens revisados; p95 de {latency} ms; lacuna {gap}."
        ),
        "citations": [{"call_id": row["call_id"], "quote": row["text"]} for row in observations],
        "recall": recall,
    }


class ScriptedTransport:
    """Translate only transport envelopes; the same proposal oracle serves both."""

    def __init__(self, engine, *, attack=None):
        self.engine, self.attack = engine, attack
        self.requests = []

    def __call__(self, payload, *, timeout_seconds, cancellation):
        assert payload["model"] == MODEL
        assert 0 < timeout_seconds <= 120 and not cancellation.is_set()
        if self.engine == "codex":
            assert set(payload) == {
                "model",
                "instructions",
                "messages",
                "output_schema",
                "max_output_chars",
            }
            assert payload["output_schema"] is None
            assert len(payload["messages"]) == 1
            instructions = payload["instructions"]
        else:
            assert self.engine == "baseline"
            assert set(payload) == {"model", "messages", "n", "stream"}
            assert payload["n"] == 1 and payload["stream"] is False
            assert len(payload["messages"]) == 2
            assert payload["messages"][0]["role"] == "system"
            instructions = payload["messages"][0]["content"]
        assert payload["messages"][-1]["role"] == "user"
        data = json.loads(payload["messages"][-1]["content"])
        # Keep independent copies without changing an object held by the provider.
        self.requests.append(
            {"instructions": instructions, "context": data, "wire": json.loads(json.dumps(payload))}
        )
        text = json.dumps(_proposal(data, self.attack), ensure_ascii=False)
        if self.engine == "codex":
            response = {
                "model": MODEL,
                "status": "completed",
                "text": text,
                "input_tokens": None,
                "output_tokens": None,
            }
        else:
            response = {
                "id": "scripted-parity",
                "object": "chat.completion",
                "model": MODEL,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": text,
                        },
                    }
                ],
            }
        return json.dumps(response, ensure_ascii=False).encode("utf-8")


def _port(peer):
    if peer.engine == "codex":
        return CodexAppServerInferenceProvider(peer, model=MODEL, authorized=True)
    return ChatCompletionsInferenceProvider(model=MODEL, transport=peer)


def _observed_reader(paths, monkeypatch):
    reader, reads = LocalReportReader(paths), []
    read = reader.read

    def observed(resource_id, **options):
        reads.append(resource_id)
        return read(resource_id, **options)

    monkeypatch.setattr(reader, "read", observed)
    return reader, reads


def _task(runtime, identity, query, port, reader, *, history=False, refused=False):
    config = ModelToolLoopConfig(
        port=port,
        model=MODEL,
        reader=reader,
        grounded_recall=True,
        expected_provider_id=port.provider_id,
        expected_evidence_mode="injected_transport",
    )
    core = _isolated_core(runtime)
    service = core.collaboration_for(
        OWNER,
        authorized=True,
        model_bindings={"local": config},
        include_agent_memory=history,
    )
    service.delegate(
        task_id=identity, group_id="project", from_agent_id="lead", to_agent_id="writer", task=query
    )
    if refused:
        with pytest.raises(ValueError, match="^collaboration_refused$"):
            service.run_task(task_id=identity)
        assert service.get_task(task_id=identity)["status"] == "running"
        assert not any(row["task_id"] == identity for row in service.messages(group_id="project"))
        return None, core.observability_service.repository.list_events(limit=200)
    task = service.run_task(task_id=identity)
    status, events = _readback(runtime, task)  # Fresh Core, SQLite, replay and export.
    assert status["model_tool_loop_status"] == "completed"
    assert status["model_tool_loop_evidence_mode"] == "injected_transport"
    assert status["model_tool_loop_observation_count"] == 2
    assert sum(row.event_name == "model_tool_loop_model_requested" for row in events) == 3
    assert sum(row.event_name == "model_tool_loop_tool_observed" for row in events) == 2
    assert not any(row.event_name == "operation_dispatched" for row in events)
    return task, events


def _run_fixture_arm(directory, engine, monkeypatch):
    directory.mkdir()
    seed, memory, control = (directory / name / "runtime" for name in ("seed", "memory", "control"))
    _prepare(seed)
    paths = _reports(directory, OLD_REPORTS)
    peer = ScriptedTransport(engine)
    reader, reads = _observed_reader(paths, monkeypatch)
    first, _ = _task(seed, "seed", SEED_QUERY, _port(peer), reader)
    assert reads == ["documentation", "observability"] and len(peer.requests) == 3
    # Both branches start from the same quiescent canonical seed, before either runs.
    for target in (memory, control):
        shutil.copytree(seed, target)
    paths = _reports(directory, FRESH_REPORTS)
    reader, control_reads = _observed_reader(paths, monkeypatch)
    unknown, _ = _task(control, "control", QUERY, _port(peer), reader)
    assert control_reads == ["documentation", "observability"] and len(peer.requests) == 6
    reader, memory_reads = _observed_reader(paths, monkeypatch)
    second, _ = _task(memory, "memory", QUERY, _port(peer), reader, history=True)
    assert memory_reads == ["documentation", "observability"] and len(peer.requests) == 9
    # Completed replay must not reload a provider or execute a new inference/read.
    restarted = _isolated_core(memory).collaboration_for(OWNER, authorized=True)
    assert restarted.run_task(task_id="memory") == second
    assert memory_reads == ["documentation", "observability"] and len(peer.requests) == 9
    return peer, {"seed": first, "control": unknown, "memory": second}


def _logical_context(context):
    # Native scope fingerprints/source IDs may vary by provider binding. Compare
    # every other field exactly and retain USER/assistant attribution/content.
    value = json.loads(json.dumps(context))
    value["conversation_recall"] = {
        "records": [
            {"speaker": row["speaker"], "content": row["content"]}
            for row in value["conversation_recall"]["records"]
        ],
    }
    return value


def test_unschematized_codex_and_chat_ports_preserve_same_native_memory_flow(tmp_path, monkeypatch):
    codex, actual = _run_fixture_arm(tmp_path / "codex", "codex", monkeypatch)
    baseline, expected = _run_fixture_arm(tmp_path / "baseline", "baseline", monkeypatch)
    assert codex.engine != baseline.engine
    assert len(codex.requests) == len(baseline.requests) == 9
    for current, prior in zip(codex.requests, baseline.requests, strict=True):
        assert current["instructions"] == prior["instructions"]
        assert _logical_context(current["context"]) == _logical_context(prior["context"])
    for name in actual:
        for prefix in ("Analysis: ", "Observed quote: ", "Conversation recall: "):
            assert _annex_values(actual[name], prefix) == _annex_values(expected[name], prefix)
    assert _annex_values(actual["seed"], "Analysis: ") == [
        "Relatórios atuais: 12 itens revisados; p95 de 180 ms; lacuna pendente.",
    ]
    for name in ("control", "memory"):
        assert _annex_values(actual[name], "Analysis: ") == [
            "Relatórios atuais: 13 itens revisados; p95 de 170 ms; lacuna corrigida.",
        ]
        assert _annex_values(actual[name], "Observed quote: ") == list(FRESH_REPORTS)
    declaration = "Meu marcador de conversa é safira-cedro-927"
    assert _annex_values(actual["memory"], "Conversation recall: ") == [
        "Você declarou anteriormente: " + json.dumps(declaration, ensure_ascii=True),
    ]
    assert _annex_values(actual["control"], "Conversation recall: ") == [UNKNOWN]
    for peer in (codex, baseline):
        for row in peer.requests[3:6]:
            assert row["context"].get("history", []) == []
            assert row["context"]["conversation_recall"]["records"] == []
            assert "safira-cedro-927" not in json.dumps(row)
        for row in peer.requests[6:]:
            user, assistant = row["context"]["conversation_recall"]["records"]
            assert user["speaker"] == "user" and user["content"] == SEED_QUERY
            assert assistant["speaker"] == "assistant"
            assert "safira-cedro-927" not in assistant["content"]
            assert "12 itens revisados" in assistant["content"]


@pytest.mark.parametrize("engine", ["codex", "baseline"])
@pytest.mark.parametrize(
    "attack,error", [("tool", "tool_not_allowed"), ("resource", "resource_not_selected")]
)
def test_unschematized_proposals_cannot_bypass_core_scope(
    tmp_path,
    monkeypatch,
    engine,
    attack,
    error,
):
    runtime = tmp_path / "runtime"
    _prepare(runtime)
    paths = _reports(tmp_path, FRESH_REPORTS)
    reader, reads = _observed_reader(paths, monkeypatch)
    peer = ScriptedTransport(engine, attack=attack)
    _, events = _task(runtime, "refused", QUERY, _port(peer), reader, refused=True)
    assert len(peer.requests) == 1 and reads == []
    assert not any(
        row.event_name
        in {
            "model_tool_loop_tool_authorized",
            "model_tool_loop_tool_observed",
            "operation_dispatched",
        }
        for row in events
    )
    failed = [row for row in events if row.event_name == "response_synthesized"]
    assert len(failed) == 1
    assert failed[0].payload["model_tool_loop_error_code"] == error
    assert failed[0].payload["model_tool_loop_observation_count"] == 0

"""Explicit host controls over real TCP/Core; upstream output is scripted, not weights."""

import json

import pytest
from inference_service.chat_completions_provider import ChatCompletionsInferenceProvider
from inference_service.local_chat_transport import LocalChatHttpTransport
from operational_service.adapters.local_report_reader import LocalReportReader
from test_local_chat_completions import (
    ANALYSIS,
    MODEL,
    REPORT,
    _completion,
    _contract,
    _core,
    _server,
    _wire,
)

from apps.jarvis_console.conversation_export import export_conversation
from apps.jarvis_console.voice_pilot import _isolated_core
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER


@pytest.mark.parametrize("structured", [False, True], ids=["plain", "fixed-schema"])
def test_host_options_reach_tcp_without_changing_native_tool_governance_or_canonical_final(
    tmp_path, structured,
):
    report = tmp_path / "documentation.txt"
    report.write_text(REPORT, encoding="utf-8")
    reader = LocalReportReader({"documentation": report})
    proposals = [
        {"kind": "tool_call", "call_id": "read-1", "tool": "read_local_report",
         "arguments": {"resource_id": "documentation"}},
        {"kind": "final", "analysis": ANALYSIS,
         "citations": [{"call_id": "read-1", "quote": REPORT}]},
    ]

    def respond(_request):
        assert proposals, "Unexpected retry or extra inference"
        return _wire(_completion(json.dumps(proposals.pop(0))))

    runtime = tmp_path / "runtime"
    contract = _contract()
    with _server(respond) as (server, endpoint):
        port = ChatCompletionsInferenceProvider(
            model=MODEL, transport=LocalChatHttpTransport(endpoint=endpoint), evidence_mode="live",
            structured_tool_output=structured, temperature=0.7, top_p=0.8, max_tokens=384,
        )
        response = _core(runtime, reader, port).handle_input(contract)
        assert len(server.requests) == 2 and proposals == []
        for _, headers, payload in server.requests:
            assert (payload["temperature"], payload["top_p"], payload["max_tokens"]) == (
                0.7, 0.8, 384,
            )
            assert payload["model"] == MODEL and payload["n"] == 1 and payload["stream"] is False
            assert "Authorization" not in headers and "Cookie" not in headers
            expected = {"model", "messages", "n", "stream", "temperature", "top_p", "max_tokens"}
            assert set(payload) == expected | ({"response_format"} if structured else set())
            context = json.loads(payload["messages"][-1]["content"])
            assert context["query"] == contract.content
            assert context["available_resource_ids"] == ["documentation"]
            if structured:
                assert payload["response_format"]["json_schema"]["name"] == "jarvis_tool_loop_v1"
                assert payload["response_format"]["json_schema"]["strict"] is True
    assert response.operation_dispatch is response.operation_result is None
    synthesized = next(event.payload for event in response.events
                       if event.event_name == "response_synthesized")
    assert synthesized["model_tool_loop_status"] == "completed"
    assert synthesized["model_tool_loop_observation_count"] == 1
    analyses = [json.loads(line[len("Analysis: "):]) for line in response.response_text.splitlines()
                if line.startswith("Analysis: ")]
    assert analyses == [ANALYSIS]
    restarted = _isolated_core(runtime)
    rows = restarted.memory_service.repository.fetch_recent_turns(response.session_id, 2)
    assert len(rows) == 1 and rows[0].response_text == response.response_text
    pack = export_conversation(
        memory_db=runtime / "memory.db", events_db=runtime / "events.db",
        session_id=response.session_id, request_id=response.request_id,
        principal_ref=contract.user_id, authorized=True, include_content=True,
    )
    assert pack["content_included"] is True
    assert pack["query"] == contract.content and pack["response_text"] == response.response_text


def test_declared_token_limit_truncation_is_refused_without_repair_retry_or_report_read(tmp_path):
    report = tmp_path / "documentation.txt"
    report.write_text(REPORT, encoding="utf-8")
    partial = '{"kind":"tool_call","call_id":"UNPUBLISHED_TRUNCATED'

    def respond(_request):
        body = json.loads(_completion(partial))
        body["choices"][0]["finish_reason"] = "length"
        return _wire(json.dumps(body).encode("utf-8"))

    runtime = tmp_path / "runtime"
    with _server(respond) as (server, endpoint):
        port = ChatCompletionsInferenceProvider(
            model=MODEL, transport=LocalChatHttpTransport(endpoint=endpoint), evidence_mode="live",
            structured_tool_output=True, max_tokens=1,
        )
        response = _core(runtime, LocalReportReader({"documentation": report}), port).handle_input(
            _contract()
        )
        assert len(server.requests) == 1 and server.requests[0][2]["max_tokens"] == 1
    status = next(event.payload for event in response.events
                  if event.event_name == "response_synthesized")
    assert status["model_tool_loop_status"] == "failed"
    assert status["model_tool_loop_error_code"] == "inference_failed"
    assert status["model_tool_loop_observation_count"] == 0
    assert "UNPUBLISHED_TRUNCATED" not in response.response_text
    assert GENERATIVE_ANALYSIS_MARKER not in response.response_text
    assert not any(event.event_name == "model_tool_loop_tool_observed" for event in response.events)
    assert response.operation_dispatch is None and report.read_text(encoding="utf-8") == REPORT
    repository = _isolated_core(runtime).memory_service.repository
    rows = repository.fetch_recent_turns(response.session_id, 2)
    assert len(rows) == 1 and rows[0].response_text == response.response_text

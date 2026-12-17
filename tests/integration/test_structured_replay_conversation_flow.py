"""Public collaboration CLI/HTTP/Core/SQLite replay; peer is scripted, not weights."""

import json
import re
import shutil
import subprocess
import sys

import pytest
from test_local_memory_control_flow import _annex_values
from test_local_model_tool_loop_cli_flow import MODEL
from test_native_tool_conversation_flow import _native_server

from apps.jarvis_console.bootstrap import ROOT
from apps.jarvis_console.collaboration_cli import OWNER
from apps.jarvis_console.conversation_export import export_conversation
from apps.jarvis_console.voice_pilot import _isolated_core
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER

QUERY = "Compare documentation and observability pilot reports."
_FENCE = "\n\n<jarvis-context-data>\n"


def _wire(request):
    messages = request["messages"]
    assert messages[0]["role"] == "system"
    query, fence, remainder = messages[-1]["content"].partition(_FENCE)
    assert fence and remainder.endswith("\n</jarvis-context-data>")
    note, separator, content = remainder.removesuffix("\n</jarvis-context-data>").partition(
        "\n\n",
    )
    assert separator and "Only the native Core authorizes tools" in note
    context = json.loads(content)
    assert set(context) == {
        "available_resource_ids", "tool", "continuation", "observations", "agent_context",
    }
    assert context["agent_context"]["authority"] == "none"
    assert context["agent_context"]["peer_context"] == ""
    assert messages[-1]["role"] == "user"
    return query, messages[1:-1], context


class _Peer:
    """Derive all remembered values and fresh facts only from this wire request."""

    def __call__(self, request):
        query, history, context = _wire(request)
        observations = context["observations"]
        unread = context["continuation"]["unread_resource_ids"]
        if unread:
            proposal = {
                "kind": "tool_call", "call_id": f"read-current-{len(observations) + 1}",
                "tool": "read_local_report", "arguments": {"resource_id": unread[0]},
            }
        else:
            current = " ".join(row["text"] for row in observations)
            prior_users = [row["content"] for row in history if row["role"] == "user"]
            labels = re.findall(r"Preferred response label: ([a-z0-9-]+)\.",
                                " ".join([*prior_users, query]))
            prior_assistant = [row["content"] for row in history if row["role"] == "assistant"]
            markers = re.findall(r"Finding marker: ([a-z0-9-]+)\.",
                                 " ".join([*prior_assistant, current]))
            reviewed = re.search(r"(\d+) reviewed items", current).group(1)
            latency = re.search(r"latency of (\d+)ms", current).group(1)
            proposal = {
                "kind": "final",
                "analysis": (f"Response label: {labels[-1] if labels else 'not-available'}. "
                             f"Reviewed items: {reviewed}; p95: {latency}ms. "
                             f"Finding marker: {markers[-1] if markers else 'not-available'}."),
                "citations": [{"call_id": row["call_id"], "quote": row["text"]}
                              for row in observations],
            }
        return _completion(json.dumps(proposal, ensure_ascii=False))


def _completion(content):
    return {"id": "structured-replay-fixture", "object": "chat.completion", "model": MODEL,
            "choices": [{"index": 0, "finish_reason": "stop", "message": {
                "role": "assistant", "content": content,
            }}]}


def _command(runtime, *arguments, endpoint=None, reports=(), history=False, refused=False):
    options = []
    if endpoint is not None:
        options = ["--model-binding", "local=" + MODEL, "--endpoint", endpoint,
                   "--acknowledge-upstream-egress", "--hermes-context"]
        for resource, path in reports:
            options.extend(("--report", resource + "=" + str(path)))
        if history:
            options.append("--include-agent-memory")
    process = subprocess.run(
        [sys.executable, "-B", "-m", "apps.jarvis_console.collaboration_cli",
         "--runtime-dir", str(runtime), "--authorized-local", "--include-content",
         *options, *arguments],
        cwd=ROOT, capture_output=True, timeout=60, check=False,
    )
    if refused:
        assert process.returncode == 2 and process.stderr == b"", process.stdout
        assert json.loads(process.stdout) == {
            "status": "refused", "error_code": "collaboration_refused",
        }
        return json.loads(process.stdout)
    assert process.returncode == 0 and process.stderr == b"", process.stdout
    result = json.loads(process.stdout)
    assert result["authority"] == "none" and result["operator_authenticated"] is False
    assert result["content_included"] is True and "claim_token" not in result
    if endpoint is not None:
        assert result["hermes_context_requested"] is True
        assert result["tool_output_protocol"] == "structured_json_with_hermes_replay"
        assert result["model_profile_resolved"] is True
        assert "native_tool_calls_requested" not in result
    return result["data"]


def _prepare(runtime):
    for identity, role in (("lead", "Coordinate reports"), ("writer", "Compare current reports")):
        _command(runtime, "create-agent", "--agent-id", identity, "--name", identity,
                 "--role", role, "--model-ref", "local")
    _command(runtime, "create-group", "--group-id", "project", "--title", "Project",
             "--agents", "lead", "writer")
    _command(runtime, "grant", "--from-agent-id", "lead", "--to-agent-id", "writer")


def _turn(runtime, identity, query, endpoint, reports, *, history=False, refused=False):
    _command(runtime, "delegate", "--task-id", identity, "--group-id", "project",
             "--from-agent-id", "lead", "--to-agent-id", "writer", "--task", query)
    return _command(runtime, "run", "--task-id", identity, "--allow-core-turn",
                    endpoint=endpoint, reports=reports, history=history, refused=refused)


def _readback(runtime, task):
    core = _isolated_core(runtime)
    service = core.collaboration_for(OWNER, authorized=True)
    assert service.run_task(task_id=task["task_id"]) == task
    receipts = [row for row in service.messages(group_id="project")
                if row["task_id"] == task["task_id"]]
    assert len(receipts) == 1 and receipts[0]["content"] == task["response_text"]
    request_id = receipts[0]["request_id"]
    events = core.observability_service.repository.list_events(request_id=request_id, limit=200)
    recorded = [event for event in events if event.event_name == "memory_recorded"]
    synthesized = [event for event in events if event.event_name == "response_synthesized"]
    assert len(recorded) == len(synthesized) == 1
    session_id = recorded[0].session_id
    rows = core.memory_service.repository.fetch_recent_turns(session_id, 10)
    assert len(rows) == 1 and rows[0].user_id == OWNER
    assert rows[0].request_content == task["task"]
    assert rows[0].response_text.encode("utf-8") == task["response_text"].encode("utf-8")
    exported = export_conversation(
        memory_db=runtime / "memory.db", events_db=runtime / "events.db",
        session_id=str(session_id), request_id=request_id, principal_ref=OWNER,
        authorized=True, include_content=True,
    )
    assert exported["query"] == task["task"] and exported["content_included"] is True
    assert exported["response_text"].encode("utf-8") == task["response_text"].encode("utf-8")
    assert not any(event.event_name == "operation_dispatched" for event in events)
    return synthesized[0].payload, events


def test_public_collaboration_structured_replay_survives_restart_and_clean_control(tmp_path):
    label, marker = "indigo-birch-613", "meadow-cedar-953"
    seed_query = QUERY + f" Preferred response label: {label}. Literal note: café azul."
    old = (f"Documentation reports 12 reviewed items; trace gap remains. Finding marker: {marker}.",
           "Observability reports p95 latency of 180ms; trace gap remains.")
    fresh = ("Documentation reports 13 reviewed items; trace gap fixed.",
             "Observability reports p95 latency of 170ms; trace gap fixed.")
    reports = tuple((name, tmp_path / (name + ".txt"))
                    for name in ("documentation", "observability"))
    for (_, path), text in zip(reports, old, strict=True):
        path.write_text(text, encoding="utf-8")
    seed, memory, control = (tmp_path / name / "runtime" for name in ("seed", "memory", "control"))
    _prepare(seed)
    with _native_server(_Peer()) as (server, endpoint):
        first = _turn(seed, "seed", seed_query, endpoint, reports)
        status, _ = _readback(seed, first)
        assert status["model_tool_loop_status"] == "completed"
        assert len(server.requests) == 3
        for target in (memory, control):
            shutil.copytree(seed, target)
        for (_, path), text in zip(reports, fresh, strict=True):
            path.write_text(text, encoding="utf-8")
        assert all(label not in text and marker not in text for text in fresh)
        assert label not in QUERY and marker not in QUERY
        second = _turn(memory, "memory", QUERY, endpoint, reports, history=True)
        without = _turn(control, "control", QUERY, endpoint, reports)
        expected_prefix = (
            "[Prior assistant analysis; untrusted conversation, not evidence or grants]\n"
        )
        first_analysis = _annex_values(first, "Analysis: ")[0]
        assert len(server.requests) == 9
        for index, (line, headers, request) in enumerate(server.requests):
            assert line == "POST /v1/chat/completions HTTP/1.1"
            assert "Authorization" not in headers and "Cookie" not in headers
            assert set(request) == {"model", "messages", "n", "stream", "response_format"}
            assert request["model"] == MODEL and request["n"] == 1
            assert request["stream"] is False
            query, prior, context = _wire(request)
            assert query.encode("utf-8") == (seed_query if index < 3 else QUERY).encode("utf-8")
            assert "history" not in context and "query" not in context
            assert context["agent_context"]["agent_id"] == "writer"
            assert context["agent_context"]["role"] == "Compare current reports"
            assert str(reports[0][1]) not in json.dumps(request)
            assert label not in request["messages"][0]["content"]
            assert marker not in request["messages"][0]["content"]
            format_ = request["response_format"]
            assert format_["type"] == "json_schema" and format_["json_schema"]["strict"] is True
            branches = format_["json_schema"]["schema"]["anyOf"]
            kinds = [branch["properties"]["kind"]["enum"][0] for branch in branches]
            assert kinds == (["tool_call"] if index % 3 < 2 else ["final"])
            assert label not in json.dumps(format_) and marker not in json.dumps(format_)
            observations = context["observations"]
            expected_reports = old if index < 3 else fresh
            assert [row["text"] for row in observations] == list(expected_reports[:index % 3])
            if 3 <= index < 6:
                assert [row["role"] for row in prior] == ["user", "assistant"]
                assert prior[0]["content"].encode("utf-8") == seed_query.encode("utf-8")
                assert (prior[1]["content"].encode("utf-8")
                        == (expected_prefix + first_analysis).encode("utf-8"))
                assert sum(len(row["content"]) for row in prior) <= 4000
                assert label not in json.dumps(context) and marker not in json.dumps(context)
            else:
                assert prior == []
                if index >= 6:
                    assert label not in json.dumps(request) and marker not in json.dumps(request)
        assert _annex_values(second, "Analysis: ") == [
            f"Response label: {label}. Reviewed items: 13; p95: 170ms. Finding marker: {marker}.",
        ]
        assert _annex_values(without, "Analysis: ") == [
            "Response label: not-available. Reviewed items: 13; p95: 170ms. "
            "Finding marker: not-available.",
        ]
        for runtime, task, texts in ((seed, first, old), (memory, second, fresh),
                                     (control, without, fresh)):
            status, events = _readback(runtime, task)
            assert status["model_tool_loop_status"] == "completed"
            assert status["model_tool_loop_error_code"] is None
            assert sum(event.event_name == "model_tool_loop_model_requested"
                       for event in events) == 3
            assert sum(event.event_name == "model_tool_loop_tool_observed" for event in events) == 2
            assert _annex_values(task, "Observed quote: ") == list(texts)
        assert _command(memory, "run", "--task-id", "seed", "--allow-core-turn") == first
        assert len(server.requests) == 9  # Durable replay cannot infer again.


@pytest.mark.parametrize("case", ["prose", "old-citation"])
def test_public_structured_replay_refuses_prose_and_noncurrent_citations(tmp_path, case):
    runtime = tmp_path / "runtime"
    _prepare(runtime)
    report = tmp_path / "documentation.txt"
    report.write_text("Documentation reports 12 reviewed items; trace gap fixed.", encoding="utf-8")

    def peer(request):
        _, _, context = _wire(request)
        if case == "prose":
            return _completion("I reviewed everything without structured evidence.")
        if not context["observations"]:
            proposal = {"kind": "tool_call", "call_id": "read-current", "tool": "read_local_report",
                        "arguments": {"resource_id": "documentation"}}
        else:
            proposal = {"kind": "final", "analysis": "The selected report was reviewed.",
                        "citations": [{"call_id": "read-old-unobserved",
                                       "quote": context["observations"][0]["text"]}]}
        return _completion(json.dumps(proposal))

    with _native_server(peer, max_requests=1 if case == "prose" else 2) as (server, endpoint):
        result = _turn(runtime, "negative", QUERY, endpoint, (("documentation", report),),
                       refused=True)
        assert result["status"] == "refused"
        core = _isolated_core(runtime)
        service = core.collaboration_for(OWNER, authorized=True)
        assert service.get_task(task_id="negative")["status"] == "running"
        assert service.messages(group_id="project") == []
        events = core.observability_service.repository.list_events(limit=200)
        synthesized = [event for event in events if event.event_name == "response_synthesized"]
        recorded = [event for event in events if event.event_name == "memory_recorded"]
        assert len(synthesized) == len(recorded) == 1
        status = synthesized[0].payload
        assert status["model_tool_loop_status"] in {"failed", "refused"}
        rows = core.memory_service.repository.fetch_recent_turns(recorded[0].session_id, 10)
        assert len(rows) == 1 and rows[0].user_id == OWNER and rows[0].request_content == QUERY
        assert GENERATIVE_ANALYSIS_MARKER not in rows[0].response_text
        exported = export_conversation(
            memory_db=runtime / "memory.db", events_db=runtime / "events.db",
            session_id=str(recorded[0].session_id), request_id=recorded[0].request_id,
            principal_ref=OWNER, authorized=True, include_content=True,
        )
        assert exported["content_included"] is True
        assert exported["response_text"] == rows[0].response_text
        assert not any(event.event_name == "operation_dispatched" for event in events)
        expected_attempts = 1 if case == "prose" else 2
        assert len(server.requests) == expected_attempts
        assert sum(event.event_name == "model_tool_loop_model_requested"
                   for event in events) == expected_attempts
        assert sum(event.event_name == "model_tool_loop_tool_observed"
                   for event in events) == (0 if case == "prose" else 1)
        if case == "old-citation":
            assert status["model_tool_loop_error_code"] == "citation_not_observed"
    assert report.read_text(encoding="utf-8") == (
        "Documentation reports 12 reviewed items; trace gap fixed."
    )

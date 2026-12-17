"""Native tools over real TCP/CLI/Core/SQLite; the peer is scripted, not weights.

The peer derives its answer solely from the latest HTTP request: historical
user messages supply the preference and current tool results supply report
facts/citations. No expected preference, source text or arm is passed to it.
"""

import json
import re
import shutil
import socketserver
import threading
from contextlib import contextmanager

import pytest
from test_local_memory_control_flow import _annex_values, _readback
from test_local_model_tool_loop_cli_flow import MODEL, QUERY, SESSION, _invoke

from apps.jarvis_console.voice_pilot import _isolated_core
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER

_PREFIX = "<jarvis-native-context>\n"
_SUFFIX = "\n</jarvis-native-context>"
_PREFERENCE = re.compile(r"Preferred response label: ([a-z0-9-]+)\.")


def _call(identity, name, arguments):
    return {"id": identity, "type": "function", "function": {
        "name": name, "arguments": json.dumps(arguments, ensure_ascii=False),
    }}


def _completion(calls):
    return {"id": "native-http-fixture", "object": "chat.completion", "model": MODEL,
            "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
                "role": "assistant", "content": None, "tool_calls": calls,
            }}]}


def _parts(request):
    """Interpret only this fixture's independently specified native wire shape."""
    messages = request["messages"]
    indexes = [index for index, item in enumerate(messages)
               if item["role"] == "user" and item["content"].startswith(_PREFIX)]
    assert len(indexes) == 1
    metadata_index = indexes[0]
    encoded = messages[metadata_index]["content"]
    assert encoded.endswith(_SUFFIX)
    metadata = json.loads(encoded[len(_PREFIX):-len(_SUFFIX)])
    query = messages[metadata_index - 1]
    assert query["role"] == "user"
    history = messages[1:metadata_index - 1]
    pairs = messages[metadata_index + 1:]
    assert len(pairs) % 2 == 0
    observations = []
    for index in range(0, len(pairs), 2):
        proposed, result = pairs[index:index + 2]
        assert set(proposed) == {"role", "content", "tool_calls"}
        assert proposed["role"] == "assistant" and proposed["content"] is None
        assert len(proposed["tool_calls"]) == 1
        call = proposed["tool_calls"][0]
        assert call["type"] == "function" and call["function"]["name"] == "read_local_report"
        assert set(result) == {"role", "tool_call_id", "content"}
        assert result["role"] == "tool" and result["tool_call_id"] == call["id"]
        arguments = json.loads(call["function"]["arguments"])
        assert set(arguments) == {"resource_id"}
        observations.append({"call_id": call["id"], "resource_id": arguments["resource_id"],
                             "text": result["content"]})
    return query["content"], history, metadata, observations


class _PayloadOnlyPeer:
    """No state or constructor can supply remembered labels or report facts."""

    def __call__(self, request):
        query, history, metadata, observations = _parts(request)
        unread = metadata["continuation"]["unread_resource_ids"]
        if unread:
            return _completion([_call(f"native-read-{len(observations) + 1}",
                                     "read_local_report", {"resource_id": unread[0]})])
        queries = [message["content"] for message in history if message["role"] == "user"]
        labels = [match.group(1) for text in [*queries, query]
                  for match in _PREFERENCE.finditer(text)]
        label = labels[-1] if labels else "not-available"
        text = "\n".join(item["text"] for item in observations)
        reviewed = re.search(r"(\d+) reviewed items", text)
        latency = re.search(r"p95 latency of (\d+)ms", text)
        assert reviewed and latency and len(observations) == 2
        gap = "fixed" if all("trace gap fixed" in item["text"]
                             for item in observations) else "unresolved"
        return _completion([_call("native-final", "submit_analysis", {
            "analysis": (f"Response label: {label}. Reviewed items: {reviewed.group(1)}. "
                         f"p95: {latency.group(1)}ms. Trace gap: {gap}."),
            "citations": [{"call_id": item["call_id"], "quote": item["text"]}
                          for item in observations],
        })])


@contextmanager
def _native_server(respond, *, max_requests=9):
    """Physical HTTP peer, returning native calls rather than wrapped text JSON."""
    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            try:
                self.request.settimeout(5)
                raw = b""
                while b"\r\n\r\n" not in raw:
                    part = self.request.recv(8192)
                    if not part:
                        return
                    raw += part
                    if len(raw) > 524288:
                        raise ValueError("fixture_request_too_large")
                headers, body = raw.split(b"\r\n\r\n", 1)
                lines = headers.decode("ascii").split("\r\n")
                fields = dict(line.split(": ", 1) for line in lines[1:])
                length = int(fields["Content-Length"])
                assert 0 < length <= 524288
                while len(body) < length:
                    part = self.request.recv(min(8192, length - len(body)))
                    if not part:
                        return
                    body += part
                request = json.loads(body)
                self.server.requests.append((lines[0], fields, request))
                assert len(self.server.requests) <= max_requests
                response = json.dumps(respond(request), ensure_ascii=False).encode("utf-8")
                self.request.sendall(
                    b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: "
                    + str(len(response)).encode("ascii") + b"\r\nConnection: close\r\n\r\n"
                    + response,
                )
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            except Exception as exc:
                self.server.errors.append(type(exc).__name__)

    class Server(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    server = Server(("127.0.0.1", 0), Handler)
    server.requests, server.errors = [], []
    worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01},
                              daemon=True)
    worker.start()
    try:
        yield server, f"http://127.0.0.1:{server.server_address[1]}/v1/chat/completions"
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)
        assert not worker.is_alive() and server.errors == []


def _run(directory, endpoint, documentation, observability, *, query=QUERY, history=False):
    extra = ["--native-tool-calls", "--include-content", "--include-phase-diagnostics",
             "--report", "observability=" + str(observability)]
    if history:
        extra.append("--include-canonical-history")
    process = _invoke(directory, endpoint, documentation, query=query, extra=tuple(extra))
    assert process.returncode == 0 and process.stderr == b"", process.stdout
    result = json.loads(process.stdout)
    assert result["canonical_turn_recorded"] is True
    assert result["model_tool_loop_status"] == "completed"
    assert result["model_tool_loop_observation_count"] == 2
    assert result["model_tool_loop_evidence_mode"] == "live"  # Physical HTTP only.
    assert result["real_model_verified"] is result["local_weights_verified"] is False
    assert result["account_used"] is result["operation_dispatched"] is False
    assert result["authority"] == "none" and result["content_included"] is True
    assert result["native_tool_calls_requested"] is True
    assert result["native_tool_calls_protocol"] == "chat_completions"
    assert "structured_output_requested" not in result
    assert len(result["phase_diagnostics"]) == 21
    return result


def test_native_cli_tcp_tools_memory_restart_and_no_history_control(tmp_path):
    label = "marigold-copper-842"
    seed_query = QUERY + f" Preferred response label: {label}. Literal note: café azul."
    documentation, observability = (tmp_path / name for name in ("docs.txt", "metrics.txt"))
    old_reports = ("Documentation reports 12 reviewed items; trace gap remains.",
                   "Observability reports p95 latency of 180ms; trace gap remains.")
    new_reports = ("Documentation reports 13 reviewed items; trace gap fixed.",
                   "Observability reports p95 latency of 170ms; trace gap fixed.")
    documentation.write_text(old_reports[0], encoding="utf-8")
    observability.write_text(old_reports[1], encoding="utf-8")
    seed, assisted, control = (tmp_path / name for name in ("seed", "assisted", "control"))
    for directory in (seed, assisted, control):
        directory.mkdir()
    with _native_server(_PayloadOnlyPeer()) as (server, endpoint):
        first = _run(seed, endpoint, documentation, observability, query=seed_query)
        assert len(server.requests) == 3
        _readback(seed, first)
        # This public CLI intentionally replays the screened planning projection,
        # not a prior untrusted model-analysis annex. Preserve that exact projection.
        retained_assistant = (
            first["response_text"].split(GENERATIVE_ANALYSIS_MARKER, 1)[0].rstrip()
            + "\n\n[Prior untrusted model analysis withheld from planning context.]"
        )
        shutil.copytree(seed / "runtime", assisted / "runtime")
        shutil.copytree(seed / "runtime", control / "runtime")
        documentation.write_text(new_reports[0], encoding="utf-8")
        observability.write_text(new_reports[1], encoding="utf-8")
        assert label not in QUERY
        assert all(label not in report for report in old_reports + new_reports)
        second = _run(assisted, endpoint, documentation, observability, history=True)
        without_history = _run(control, endpoint, documentation, observability)
        assert len(server.requests) == 9
        for index, (line, headers, request) in enumerate(server.requests):
            assert line == "POST /v1/chat/completions HTTP/1.1"
            assert "Authorization" not in headers and "Cookie" not in headers
            assert set(request) == {"model", "messages", "n", "stream", "tools",
                                    "tool_choice", "parallel_tool_calls"}
            assert request["model"] == MODEL and request["stream"] is False
            assert request["n"] == 1 and request["parallel_tool_calls"] is False
            assert [item["function"]["name"] for item in request["tools"]] == [
                "read_local_report", "submit_analysis",
            ]
            assert all(item["function"]["strict"] is True for item in request["tools"])
            assert label not in json.dumps(request["tools"])
            assert label not in request["messages"][0]["content"]
            assert str(documentation) not in json.dumps(request)
            query, history, metadata, observations = _parts(request)
            assert set(metadata) == {"available_resource_ids", "tool", "continuation"}
            assert metadata["available_resource_ids"] == ["documentation", "observability"]
            expected_query = seed_query if index < 3 else QUERY
            assert query.encode("utf-8") == expected_query.encode("utf-8")
            assert len(observations) == index % 3
            expected_choice = "read_local_report" if index % 3 < 2 else "submit_analysis"
            assert request["tool_choice"] == {
                "type": "function", "function": {"name": expected_choice},
            }
            assert metadata["continuation"]["step"] == index % 3 + 1
            assert metadata["continuation"]["remaining_tool_calls"] == 3 - index % 3
            reports = old_reports if index < 3 else new_reports
            assert [observation["text"] for observation in observations] == list(
                reports[:index % 3],
            )
            if 3 <= index < 6:
                assert [item["role"] for item in history] == ["user", "assistant"]
                assert history[0]["content"].encode("utf-8") == seed_query.encode("utf-8")
                assert (history[1]["content"].encode("utf-8")
                        == retained_assistant.encode("utf-8"))
                assert sum(len(item["content"]) for item in history) <= 4000
                # Metadata, schemas and fresh tool results never supply the label.
                assert label not in json.dumps(metadata)
                assert all(label not in observation["text"] for observation in observations)
            else:
                assert history == []
                if index >= 6:
                    assert label not in json.dumps(request)
    assert _annex_values(first, "Analysis: ") == [
        f"Response label: {label}. Reviewed items: 12. p95: 180ms. Trace gap: unresolved.",
    ]
    assert _annex_values(second, "Analysis: ") == [
        f"Response label: {label}. Reviewed items: 13. p95: 170ms. Trace gap: fixed.",
    ]
    assert _annex_values(without_history, "Analysis: ") == [
        "Response label: not-available. Reviewed items: 13. p95: 170ms. Trace gap: fixed.",
    ]
    assert _annex_values(first, "Observed quote: ") == list(old_reports)
    assert _annex_values(second, "Observed quote: ") == list(new_reports)
    assert _annex_values(without_history, "Observed quote: ") == list(new_reports)
    _readback(assisted, second, first_result=first)
    _readback(control, without_history, first_result=first)


@pytest.mark.parametrize("conflicting", ["--structured-tool-output", "--hermes-context"])
def test_native_cli_conflicting_modes_refuse_before_http_or_runtime(tmp_path, conflicting):
    report = tmp_path / "not-read.txt"
    def forbidden_peer(_payload):
        pytest.fail("HTTP must not be called")

    with _native_server(forbidden_peer) as (server, endpoint):
        process = _invoke(tmp_path, endpoint, report,
                          extra=("--native-tool-calls", conflicting))
        assert process.returncode == 2 and process.stderr == b""
        assert json.loads(process.stdout) == {
            "status": "refused", "error_code": "invalid_local_model_tool_loop_input",
        }
        assert server.requests == []
    assert not report.exists() and not (tmp_path / "runtime").exists()


@pytest.mark.parametrize("case", ["multiple", "forbidden", "legacy-mode"])
def test_native_calls_cannot_expand_tool_authority_or_activate_in_legacy_mode(tmp_path, case):
    report = tmp_path / "must-not-be-read.txt"
    calls = [_call("native-read-1", "read_local_report", {"resource_id": "documentation"})]
    if case == "multiple":
        calls.append(_call("native-forbidden", "delete_file", {"path": "private.txt"}))
    elif case == "forbidden":
        calls = [_call("native-forbidden", "delete_file", {"path": "private.txt"})]
    options = () if case == "legacy-mode" else ("--native-tool-calls",)
    with _native_server(lambda _payload: _completion(calls), max_requests=1) as (server, endpoint):
        process = _invoke(tmp_path, endpoint, report, extra=("--include-content", *options))
        assert process.returncode == 0 and process.stderr == b""
        result = json.loads(process.stdout)
        assert result["canonical_turn_recorded"] is True
        assert result["model_tool_loop_status"] in {"failed", "refused"}
        assert result["model_tool_loop_observation_count"] == 0
        assert result["operation_dispatched"] is False and len(server.requests) == 1
        assert GENERATIVE_ANALYSIS_MARKER not in result["response_text"]
        assert ("tools" in server.requests[0][2]) is (case != "legacy-mode")
    assert not report.exists()
    restarted = _isolated_core(tmp_path / "runtime")
    turns = restarted.memory_service.repository.fetch_recent_turns(SESSION, 10)
    assert len(turns) == 1 and turns[0].response_text == result["response_text"]
    events = restarted.observability_service.repository.list_events(session_id=SESSION, limit=100)
    assert sum(event.event_name == "model_tool_loop_model_requested" for event in events) == 1
    assert not any(event.event_name in {
        "model_tool_loop_tool_observed", "model_tool_loop_governance_checked",
    } for event in events)


def test_native_final_cannot_cite_a_noncurrent_call_after_a_real_report_read(tmp_path):
    report = tmp_path / "report.txt"
    text = "Documentation reports 12 reviewed items; trace gap fixed."
    report.write_text(text, encoding="utf-8")

    def peer(request):
        _, _, _, observations = _parts(request)
        if not observations:
            return _completion([_call("native-current", "read_local_report",
                                     {"resource_id": "documentation"})])
        return _completion([_call("native-final", "submit_analysis", {
            "analysis": "The source was reviewed.",
            "citations": [{"call_id": "old-history-call", "quote": observations[0]["text"]}],
        })])

    with _native_server(peer, max_requests=2) as (server, endpoint):
        process = _invoke(tmp_path, endpoint, report,
                          extra=("--native-tool-calls", "--include-content"))
        assert process.returncode == 0 and process.stderr == b""
        result = json.loads(process.stdout)
        assert result["model_tool_loop_status"] == "refused"
        assert result["model_tool_loop_error_code"] == "citation_not_observed"
        # Failed finals deliberately withhold observations from the published result.
        assert result["model_tool_loop_observation_count"] == 0
        assert result["operation_dispatched"] is False and len(server.requests) == 2
        assert GENERATIVE_ANALYSIS_MARKER not in result["response_text"]
        assert _parts(server.requests[-1][2])[3] == [
            {"call_id": "native-current", "resource_id": "documentation", "text": text},
        ]
    assert report.read_text(encoding="utf-8") == text
    restarted = _isolated_core(tmp_path / "runtime")
    events = restarted.observability_service.repository.list_events(session_id=SESSION, limit=100)
    assert sum(event.event_name == "model_tool_loop_tool_observed" for event in events) == 1
    assert sum(event.event_name == "model_tool_loop_model_requested" for event in events) == 2

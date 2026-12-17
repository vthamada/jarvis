"""Real local relay sockets with synthetic upstream boundaries; no account/model."""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import socket
import ssl
import threading
import time
from email.message import Message
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest
from inference_service import codex_app_server_relay as relay_module
from inference_service.codex_app_server_relay import (
    CodexSingleRequestRelay,
)

SSE = b'data: {"type":"response.completed"}\n\n'


def body(**changes):
    return json.dumps(
        {
            "model": "gpt-6.1-sol",
            "store": False,
            "stream": True,
            "input": [{"role": "user", "content": "Public synthetic question."}],
            **changes,
        }
    ).encode()


class Response:
    status = 200

    def __init__(self, *, raw=SSE, headers=None, status=200, failure=False):
        self.buffer = io.BytesIO(raw)
        self.headers = (
            [
                ("Content-Type", "text/event-stream; charset=utf-8"),
                ("Content-Length", str(len(raw))),
            ]
            if headers is None
            else headers
        )
        self.status, self.failure, self.closed = status, failure, False
        self.reads = 0

    def getheaders(self):
        return self.headers

    def read1(self, count):
        self.reads += 1
        if self.failure and self.reads > 1:
            raise OSError("access_token=synthetic-error-secret")
        return self.buffer.read(count)

    def close(self):
        self.closed = True
        self.buffer.close()


class Connection:
    sock = None

    def __init__(self, response):
        self.response, self.requests, self.closed = response, [], False

    def request(self, method, path, *, body, headers):
        self.requests.append((method, path, body, headers))

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


def prepared(*, response=None, fixture_endpoint=None, token_supplier=None):
    connection = Connection(Response() if response is None else response)
    calls, tokens = [], []

    def factory(*args, **kwargs):
        calls.append((args, kwargs))
        return connection

    def token():
        tokens.append(True)
        return "synthetic-remote-token"

    supplier = None if fixture_endpoint else token if token_supplier is None else token_supplier
    relay = CodexSingleRequestRelay(
        token_supplier=supplier,
        deadline=time.monotonic() + 5,
        cancellation=threading.Event(),
        fixture_endpoint=fixture_endpoint,
        connection_factory=factory,
    )
    return relay, connection, calls, tokens


def post(relay, raw=None, *, authorization=None, path="/v1/responses", headers=None,
         headers_only=False):
    endpoint = urlsplit(relay.endpoint)
    connection = http.client.HTTPConnection(endpoint.hostname, endpoint.port, timeout=3)
    try:
        auth = "Bearer " + relay.bearer_token if authorization is None else authorization
        raw = body() if raw is None else raw
        fields = {"Authorization": auth, "Content-Type": "application/json",
                  **({} if headers is None else headers)}
        if headers_only:
            # An early rejection is independent of body parsing. Sending the
            # whole POST races a deliberately unread body against socket close,
            # which can reset the client before it receives the empty refusal.
            connection.putrequest("POST", path)
            for key, value in {"Content-Length": str(len(raw)), **fields}.items():
                connection.putheader(key, value)
            connection.endheaders()
        else:
            connection.request("POST", path, body=raw, headers=fields)
        response = connection.getresponse()
        return response.status, response.getheaders(), response.read()
    finally:
        connection.close()


def test_constructor_is_inert_and_capability_does_not_reveal_account():
    relay, connection, calls, tokens = prepared()
    assert not calls and not tokens
    assert len(relay.bearer_token) >= 40
    assert "synthetic-remote-token" not in repr(relay) + json.dumps(relay.snapshot())
    relay.close()
    assert relay.snapshot()["cleanup_confirmed"] is True
    assert not connection.requests


def test_one_post_verbatim_body_fixed_tls_and_duplicate_burns_no_more_calls():
    relay, connection, calls, tokens = prepared()
    raw = b'{ "model":"gpt-6.1-sol", "store":false, "stream":true, "input":[] }'
    relay.start()
    try:
        status, headers, data = post(relay, raw)
        assert status == 200 and data == SSE
        assert not any(key.lower() in {"transfer-encoding", "content-length"} for key, _ in headers)
        assert post(relay, raw)[0] == 409
        assert len(calls) == len(tokens) == len(connection.requests) == 1
        args, options = calls[0]
        assert args == ("api.openai.com", 443)
        assert options["context"].check_hostname is True
        assert options["context"].verify_mode == ssl.CERT_REQUIRED
        assert 0 < options["timeout"] <= 5
        assert connection.requests[0][:3] == ("POST", "/v1/responses", raw)
        forwarded_headers = connection.requests[0][3]
        assert forwarded_headers["Authorization"] == "Bearer synthetic-remote-token"
        assert relay.bearer_token not in forwarded_headers["Authorization"]
        current = relay.snapshot()
        assert current["forwarded_requests"] == current["reserved_requests"] == 1
        assert current["extra_requests_rejected"] == 1
        assert current["forwarded_body_sha256"] == hashlib.sha256(raw).hexdigest()
        assert current["outcome"] == "completed"
    finally:
        relay.close()
    assert connection.closed and connection.response.closed
    assert relay.snapshot()["cleanup_confirmed"] is True
    relay.close()  # Idempotent successful cleanup.


@pytest.mark.parametrize(
    "authorization,path",
    [
        ("Bearer wrong-capability", "/v1/responses"),
        ("Bearer wrong-capability", "/anything"),
        (None, "/v1/models"),
    ],
)
def test_bad_capability_or_path_never_reads_token(authorization, path):
    relay, connection, calls, tokens = prepared()
    relay.start()
    try:
        assert post(relay, authorization=authorization, path=path, headers_only=True)[0] == 403
        assert not calls and not tokens and not connection.requests
        assert relay.snapshot()["reserved_requests"] == 0
    finally:
        relay.close()


@pytest.mark.parametrize(
    "raw",
    [
        b"invalid",
        b"NaN",
        b'{"model":1e9999}',
        b'{"model":"a","model":"gpt-6.1-sol","store":false,"stream":true}',
        body(model="other-model"),
        body(store=0),
        body(stream=False),
        body(tools=[{"type": "function", "name": "shell"}]),
        body(tools=None),
    ],
)
def test_invalid_body_is_rejected_before_reservation_token_or_upstream(raw):
    relay, connection, calls, tokens = prepared()
    relay.start()
    try:
        assert post(relay, raw)[0] == 400
        assert not calls and not tokens and not connection.requests
        assert relay.snapshot()["reserved_requests"] == 0
    finally:
        relay.close()


def test_oversized_declared_body_is_refused_before_read_or_upstream():
    relay, connection, calls, tokens = prepared()
    relay.start()
    try:
        # Even one unread byte can reset a Windows socket on close. The handler
        # test below independently verifies the case with a buffered body.
        status, _, data = post(relay, headers={"Content-Length": "512001"}, headers_only=True)
        assert status == 400 and data == b""
        assert not calls and not tokens and not connection.requests
        assert relay.snapshot()["reserved_requests"] == 0
    finally:
        relay.close()


@pytest.mark.parametrize(
    "headers,status,media",
    [
        ([], 200, "missing"),
        ([("Content-Type", "application/json")], 200, "unsupported"),
        ([("Content-Type", "text /event-stream")], 200, "unsupported"),
        (
            [("Content-Type", "text/event-stream"), ("Content-Type", "text/event-stream")],
            200,
            "unsupported",
        ),
        ([("Content-Type", "text/event-stream"), ("Content-Encoding", "gzip")], 200, "sse"),
        ([("Content-Type", "text/event-stream"), ("Content-Length", "4000001")], 200, "sse"),
        ([("Content-Type", "text/event-stream")], 401, "sse"),
    ],
)
def test_bad_upstream_headers_or_status_return_content_free_502(headers, status, media):
    relay, connection, calls, tokens = prepared(response=Response(headers=headers, status=status))
    relay.start()
    try:
        local_status, _, data = post(relay)
        assert local_status == 502 and data == b""
        current = relay.snapshot()
        assert current["upstream_status"] == status
        assert current["upstream_media_type"] == media
        assert current["outcome"] == "failed" and current["bytes_forwarded"] == 0
        assert len(calls) == len(tokens) == 1
        assert connection.response.reads == 0
    finally:
        relay.close()


def test_stream_failure_is_not_repaired_and_secret_exception_is_never_exposed():
    relay, _, _, _ = prepared(
        response=Response(headers=[("Content-Type", "text/event-stream")], failure=True)
    )
    relay.start()
    try:
        status, _, data = post(relay)
        assert status == 200 and data == SSE
        current = relay.snapshot()
        assert current["outcome"] == "failed"
        assert current["last_error"] == "codex_transport_failed"
        assert "synthetic-error-secret" not in json.dumps(current) + repr(relay)
    finally:
        relay.close()


def test_actual_local_fixture_upstream_uses_no_account_supplier():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_POST(self):
            seen.append(
                (
                    self.path,
                    self.headers.get("Authorization"),
                    self.rfile.read(int(self.headers["Content-Length"])),
                )
            )
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(SSE)))
            self.end_headers()
            self.wfile.write(SSE)

    upstream = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=upstream.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    relay = CodexSingleRequestRelay(
        token_supplier=None,
        deadline=time.monotonic() + 5,
        cancellation=threading.Event(),
        fixture_endpoint=f"http://127.0.0.1:{upstream.server_port}/v1",
    )
    relay.start()
    try:
        assert post(relay)[2] == SSE
        assert seen == [("/v1/responses", "Bearer jarvis-relay-fixture", body())]
    finally:
        relay.close()
        upstream.shutdown()
        upstream.server_close()
        thread.join(timeout=1)
    assert not thread.is_alive()


def test_cancel_close_shutdown_unblocks_active_upstream_read():
    entered, released, cancel = threading.Event(), threading.Event(), threading.Event()

    class OwnedSocket:
        def settimeout(self, _timeout):
            pass

        def shutdown(self, how):
            assert how == socket.SHUT_RDWR
            released.set()

    class BlockingResponse(Response):
        def read1(self, _count):
            entered.set()
            if not released.wait(2):
                raise TimeoutError
            raise OSError("owned socket shut down")

    connection = Connection(BlockingResponse(headers=[("Content-Type", "text/event-stream")]))
    connection.sock = OwnedSocket()
    relay = CodexSingleRequestRelay(
        token_supplier=lambda: "synthetic-token",
        deadline=time.monotonic() + 5,
        cancellation=cancel,
        connection_factory=lambda *_args, **_options: connection,
    )
    relay.start()
    results = []

    def read_client():
        try:
            results.append(post(relay))
        except OSError:
            results.append("closed")

    client = threading.Thread(target=read_client)
    client.start()
    try:
        assert entered.wait(1)
        cancel.set()
        relay.close()
    finally:
        released.set()
        client.join(timeout=1)
    assert not client.is_alive() and results
    assert relay.snapshot()["cleanup_confirmed"] is True
    assert connection.closed and connection.response.closed


def test_token_failure_burns_reservation_and_does_not_leak_secret():
    def failed_token():
        raise RuntimeError("account-secret-do-not-persist")

    relay, _, calls, _ = prepared(token_supplier=failed_token)
    relay.start()
    try:
        assert post(relay)[0] == 502
        assert post(relay)[0] == 409
        assert not calls
        current = relay.snapshot()
        assert current["reserved_requests"] == 1 and current["forwarded_requests"] == 0
        assert "account-secret-do-not-persist" not in json.dumps(current) + repr(relay)
    finally:
        relay.close()


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://127.0.0.1:1/v1",
        "http://localhost:1/v1",
        "http://127.0.0.1:1/v1?key=x",
        "http://127.0.0.1:1/other",
    ],
)
def test_fixture_origin_is_exact_loopback_only(endpoint):
    with pytest.raises(ValueError, match="invalid_codex_relay_fixture_endpoint"):
        CodexSingleRequestRelay(
            token_supplier=None,
            deadline=time.monotonic() + 1,
            cancellation=threading.Event(),
            fixture_endpoint=endpoint,
        )


class _DuplicateSocket:
    def __init__(self):
        self.timeout, self.timeouts = 0.5, []

    def gettimeout(self):
        return self.timeout

    def settimeout(self, value):
        self.timeout = value
        self.timeouts.append(value)


class _DuplicateBody(io.BytesIO):
    def __init__(self, raw, *, maximum=8192):
        super().__init__(raw)
        self.reads, self.read1s, self.before_read1 = [], [], None
        self.maximum = maximum

    @property
    def unread(self):
        return len(self.getbuffer()) - self.tell()

    def read(self, count=-1):
        self.reads.append(count)
        return super().read(count)

    def read1(self, count=-1):
        self.read1s.append(count)
        if self.before_read1 is not None:
            self.before_read1()
        return io.BytesIO.read(self, min(count, self.maximum))


class _DuplicateHandler:
    def __init__(self, relay, raw, *, lengths=None, transfer=None, authorization=None):
        self.path, self.close_connection = "/v1/responses", False
        self.headers = Message()
        self.headers["Authorization"] = (
            "Bearer " + relay.bearer_token if authorization is None else authorization
        )
        for value in ([str(len(raw))] if lengths is None else lengths):
            self.headers["Content-Length"] = value
        if transfer is not None:
            self.headers["Transfer-Encoding"] = transfer
        self.rfile, self.wfile = _DuplicateBody(raw), io.BytesIO()
        self.connection, self.responses, self.sent_headers = _DuplicateSocket(), [], []

    def send_response(self, status):
        # Observe body state AT header publication, not only after _handle ends.
        self.responses.append((status, self.rfile.unread))

    def send_header(self, name, value):
        self.sent_headers.append((name, value))

    def end_headers(self):
        pass


def test_oversized_first_request_leaves_buffered_body_unread():
    relay, connection, calls, tokens = prepared()
    try:
        handler = _DuplicateHandler(relay, b"x", lengths=["512001"])
        relay._handle(handler)
        assert handler.responses == [(400, 1)]
        assert handler.rfile.reads == handler.rfile.read1s == []
        assert handler.rfile.unread == 1 and handler.close_connection
        assert not calls and not tokens and not connection.requests
        assert relay.snapshot()["reserved_requests"] == 0
    finally:
        relay.close()


@pytest.fixture
def reserved_duplicate(monkeypatch):
    clock = SimpleNamespace(now=time.monotonic())
    monkeypatch.setattr(relay_module.time, "monotonic", lambda: clock.now)
    relay, connection, factories, tokens = prepared()
    accepted = _DuplicateHandler(relay, body())
    relay._handle(accepted)
    assert accepted.responses == [(200, 0)] and accepted.wfile.getvalue() == SSE
    assert len(factories) == len(tokens) == len(connection.requests) == 1
    before = relay.snapshot()
    try:
        yield relay, connection, factories, tokens, clock, before
    finally:
        relay.close()


def _no_more_upstream(value):
    relay, connection, factories, tokens, _, before = value
    assert len(factories) == len(tokens) == len(connection.requests) == 1
    after = relay.snapshot()
    for key in ("reserved_requests", "forwarded_requests", "forwarded_body_sha256",
                "bytes_forwarded", "outcome", "last_error"):
        assert after[key] == before[key]
    assert after["extra_requests_rejected"] == before["extra_requests_rejected"] + 1
    assert after["rejected_requests"] == before["rejected_requests"] + 1


def test_authenticated_duplicate_small_body_is_consumed_before_409(
    reserved_duplicate, monkeypatch,
):
    relay, *_ = reserved_duplicate
    duplicate = _DuplicateHandler(relay, b"not-json-and-not-utf8:\xff")

    def must_not_parse_or_authenticate_again(*_args, **_kwargs):
        pytest.fail("duplicate discard must not parse JSON or obtain another upstream resource")

    monkeypatch.setattr(relay_module, "_body", must_not_parse_or_authenticate_again)
    relay._handle(duplicate)
    assert duplicate.responses == [(409, 0)]
    assert duplicate.rfile.reads == [] and duplicate.rfile.read1s
    assert duplicate.wfile.getvalue() == b"" and duplicate.close_connection
    assert duplicate.sent_headers == [("Content-Length", "0"), ("Connection", "close")]
    assert duplicate.connection.gettimeout() == 0.5
    assert all(0 < value <= 0.05 for value in duplicate.connection.timeouts[:-1])
    _no_more_upstream(reserved_duplicate)


@pytest.mark.parametrize("size", [8193, 512000])
def test_duplicate_discard_chunks_and_total_bytes_are_bounded(reserved_duplicate, size):
    relay, *_ = reserved_duplicate
    duplicate = _DuplicateHandler(relay, b"x" * size)
    relay._handle(duplicate)
    assert duplicate.responses == [(409, 0)]
    assert sum(duplicate.rfile.read1s) == size
    assert all(1 <= count <= 8192 for count in duplicate.rfile.read1s)
    assert duplicate.rfile.reads == []
    _no_more_upstream(reserved_duplicate)


@pytest.mark.parametrize(
    "lengths,transfer",
    [([], None), (["1", "1"], None), (["1,1"], None), (["-1"], None),
     (["0"], None), (["one"], None), (["１"], None), (["512001"], None),
     (["9" * 4301], None),
     (["1"], "chunked"), (["1"], "identity"), (["1"], "")],
)
def test_duplicate_unsafe_framing_never_reads_body(reserved_duplicate, lengths, transfer):
    relay, *_ = reserved_duplicate
    duplicate = _DuplicateHandler(relay, b"x", lengths=lengths, transfer=transfer)
    relay._handle(duplicate)
    assert duplicate.responses == [(409, 1)]
    assert duplicate.rfile.reads == duplicate.rfile.read1s == []
    assert duplicate.connection.timeouts == []
    _no_more_upstream(reserved_duplicate)


@pytest.mark.parametrize("case", ["delayed", "stalled", "deadline", "cancel", "eof"])
def test_duplicate_discard_deadline_cancel_and_incomplete_body_are_finite(
    reserved_duplicate, case,
):
    relay, _, _, _, clock, _ = reserved_duplicate
    duplicate = _DuplicateHandler(relay, b"x" * 8193)
    if case == "deadline":
        clock.now = relay._deadline - 0.01
    if case == "cancel":
        duplicate.rfile.before_read1 = relay._cancel.set
    elif case == "eof":
        duplicate.rfile = _DuplicateBody(b"x")
    else:
        def simulate_delay():
            delay = 0.03 if case == "delayed" else 1.0
            timeout = duplicate.connection.gettimeout()
            clock.now += min(delay, timeout)
            if delay >= timeout:
                raise socket.timeout("synthetic stalled duplicate")

        duplicate.rfile.before_read1 = simulate_delay
    started = clock.now
    relay._handle(duplicate)
    assert duplicate.responses[-1][0] == 409 and duplicate.close_connection
    assert clock.now - started <= 0.050001
    assert len(duplicate.rfile.read1s) <= 2
    assert all(1 <= count <= 8192 for count in duplicate.rfile.read1s)
    assert duplicate.rfile.reads == []
    assert duplicate.connection.gettimeout() == 0.5
    if case == "delayed":
        assert duplicate.responses == [(409, 1)]
    elif case in {"stalled", "deadline"}:
        assert duplicate.responses == [(409, 8193)]
    _no_more_upstream(reserved_duplicate)


def test_unauthenticated_duplicate_never_discards_body(reserved_duplicate):
    relay, connection, factories, tokens, _, before = reserved_duplicate
    duplicate = _DuplicateHandler(relay, b"untrusted", authorization="Bearer wrong-capability")
    relay._handle(duplicate)
    assert duplicate.responses == [(403, len(b"untrusted"))]
    assert duplicate.rfile.reads == duplicate.rfile.read1s == []
    assert len(factories) == len(tokens) == len(connection.requests) == 1
    assert relay.snapshot()["extra_requests_rejected"] == before["extra_requests_rejected"]


@pytest.mark.parametrize("wrong_path", [False, True])
def test_initial_bad_capability_or_path_never_reads_body_and_leaves_reservation_available(
    wrong_path, monkeypatch,
):
    relay, connection, factories, tokens = prepared()
    rejected = _DuplicateHandler(
        relay, b"untrusted-and-not-json",
        authorization=None if wrong_path else "Bearer wrong-capability",
    )
    if wrong_path:
        rejected.path = "/anything"
    try:
        with monkeypatch.context() as patch:
            def must_not_read_or_parse(*_args, **_options):
                pytest.fail("unauthorized requests must not read or parse the body")

            patch.setattr(rejected.rfile, "read", must_not_read_or_parse)
            patch.setattr(rejected.rfile, "read1", must_not_read_or_parse)
            patch.setattr(relay_module, "_body", must_not_read_or_parse)
            relay._handle(rejected)
        assert rejected.responses == [(403, len(b"untrusted-and-not-json"))]
        assert rejected.close_connection and rejected.wfile.getvalue() == b""
        assert not factories and not tokens and not connection.requests
        assert relay.snapshot()["reserved_requests"] == 0
        accepted = _DuplicateHandler(relay, body())
        relay._handle(accepted)
        assert accepted.responses == [(200, 0)] and accepted.wfile.getvalue() == SSE
        assert len(factories) == len(tokens) == len(connection.requests) == 1
    finally:
        relay.close()


@pytest.mark.parametrize("authorization,path", [
    ("Bearer wrong-capability", "/v1/responses"),
    ("Bearer wrong-capability", "/anything"),
    (None, "/v1/models"),
])
def test_full_post_racing_early_refusal_is_fail_closed_without_retry(authorization, path):
    relay, connection, factories, tokens = prepared()
    relay.start()
    try:
        try:
            assert post(relay, authorization=authorization, path=path)[0] == 403
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError,
                http.client.RemoteDisconnected):
            # No delivery claim: an unread-body close can surface as a reset.
            # A timeout or any other error still fails; there is no second POST.
            pass
        assert not factories and not tokens and not connection.requests
        snapshot = relay.snapshot()
        assert snapshot["reserved_requests"] == snapshot["forwarded_requests"] == 0
    finally:
        relay.close()
    assert relay.snapshot()["cleanup_confirmed"] is True


def test_real_loopback_duplicate_fragmented_invalid_json_consumes_body_and_no_extra_upstream():
    relay, connection, factories, tokens = prepared()
    relay.start()
    try:
        assert post(relay)[0] == 200
        before = relay.snapshot()
        endpoint = urlsplit(relay.endpoint)
        raw = b"\xff" + b"x" * 16383
        with socket.create_connection((endpoint.hostname, endpoint.port), timeout=1) as client:
            headers = (
                "POST /v1/responses HTTP/1.1\r\nHost: 127.0.0.1\r\n"
                f"Authorization: Bearer {relay.bearer_token}\r\n"
                f"Content-Length: {len(raw)}\r\nConnection: close\r\n\r\n"
            ).encode("ascii")
            client.sendall(headers)
            for offset in range(0, len(raw), 8192):
                client.sendall(raw[offset:offset + 8192])
            response = http.client.HTTPResponse(client)
            try:
                response.begin()
                assert response.status == 409 and response.read() == b""
            finally:
                response.close()
        assert len(factories) == len(tokens) == len(connection.requests) == 1
        after = relay.snapshot()
        assert after["reserved_requests"] == after["forwarded_requests"] == 1
        assert after["forwarded_body_sha256"] == before["forwarded_body_sha256"]
        assert after["extra_requests_rejected"] == 1 and after["outcome"] == "completed"
    finally:
        relay.close()
    assert relay.snapshot()["cleanup_confirmed"] is True

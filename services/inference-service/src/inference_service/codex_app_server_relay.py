"""One-shot bounded Responses relay; native harness retries cannot spend twice."""

from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import math
import re
import secrets
import socket
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit

_BODY_LIMIT = 512_000
_STREAM_LIMIT = 4_000_000


class CodexAppServerRelayError(Exception):
    def __init__(self, code, status="failed"):
        self.code, self.status = code, status
        super().__init__(code)


def _pairs(items):
    value = {}
    for key, item in items:
        if key in value:
            raise ValueError("duplicate_key")
        value[key] = item
    return value


def _invalid(_value):
    raise ValueError("invalid_json_number")


def _body(raw):
    value = json.loads(
        raw.decode("utf-8", "strict"), object_pairs_hook=_pairs, parse_constant=_invalid
    )
    json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8", "strict")
    if (
        type(value) is not dict
        or value.get("model") != "gpt-6.1-sol"
        or value.get("store") is not False
        or value.get("stream") is not True
        or ("tools" in value and (type(value["tools"]) is not list or value["tools"]))
    ):
        raise ValueError("unsupported_relay_body")


class CodexSingleRequestRelay:
    """Own one local listener and at most one upstream request reservation.

    The application owns account eligibility and refresh. The CLI receives only
    a random local capability, never the account token. Fixture endpoints and
    connection factories are test seams, not evidence of a real model.
    """

    def __init__(
        self,
        *,
        token_supplier,
        deadline,
        cancellation,
        fixture_endpoint=None,
        connection_factory=None,
    ):
        if (
            type(deadline) not in {int, float}
            or not math.isfinite(deadline)
            or not isinstance(cancellation, threading.Event)
            or (token_supplier is not None and not callable(token_supplier))
            or (connection_factory is not None and not callable(connection_factory))
        ):
            raise ValueError("invalid_codex_relay_options")
        port = None
        if fixture_endpoint is not None:
            try:
                address = urlsplit(fixture_endpoint)
                if (
                    address.scheme != "http"
                    or address.hostname != "127.0.0.1"
                    or not address.port
                    or address.path != "/v1"
                    or address.query
                    or address.fragment
                    or address.username
                    or address.password
                    or token_supplier is not None
                ):
                    raise ValueError
                port = address.port
            except (ValueError, TypeError, AttributeError):
                raise ValueError("invalid_codex_relay_fixture_endpoint") from None
        elif token_supplier is None:
            raise ValueError("invalid_codex_relay_options")
        self._token, self._deadline, self._cancel = token_supplier, deadline, cancellation
        self._fixture_port, self._factory = port, connection_factory
        self._cap = secrets.token_urlsafe(32)
        self._initial = (
            token_supplier,
            type(deadline),
            deadline,
            cancellation,
            type(port),
            port,
            connection_factory,
            self._cap,
        )
        self._lock, self._stop = threading.Lock(), threading.Event()
        self._server = self._thread = self._connection = self._response = self._client = None
        self._sockets = []
        self._resources_ok = True
        self._data = {
            "state": "idle",
            "outcome": "not_started",
            "reserved_requests": 0,
            "forwarded_requests": 0,
            "extra_requests_rejected": 0,
            "rejected_requests": 0,
            "upstream_status": None,
            "upstream_media_type": "unobserved",
            "response_media_type_present": False,
            "bytes_forwarded": 0,
            "forwarded_body_sha256": None,
            "cleanup_confirmed": False,
            "last_error": None,
            "request_limit": 1,
        }

    def __repr__(self):
        return "CodexSingleRequestRelay(request_limit=1, authority='none')"

    @property
    def bearer_token(self):
        return self._cap

    @property
    def endpoint(self):
        with self._lock:
            if self._server is None or self._data["state"] != "listening":
                raise CodexAppServerRelayError("codex_unsafe_config")
            return f"http://127.0.0.1:{self._server.server_port}/v1"

    def snapshot(self):
        with self._lock:
            return dict(self._data)

    def _record(self, **values):
        with self._lock:
            self._data.update(values)

    def _remaining(self):
        initial = self._initial
        if (
            self._token is not initial[0]
            or type(self._deadline) is not initial[1]
            or self._deadline != initial[2]
            or self._cancel is not initial[3]
            or type(self._fixture_port) is not initial[4]
            or self._fixture_port != initial[5]
            or self._factory is not initial[6]
            or type(self._cap) is not str
            or self._cap != initial[7]
        ):
            raise CodexAppServerRelayError("codex_unsafe_config")
        if self._cancel.is_set() or self._stop.is_set():
            raise CodexAppServerRelayError("codex_cancelled", "cancelled")
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise CodexAppServerRelayError("codex_timeout", "timed_out")
        return remaining

    def start(self):
        self._remaining()
        with self._lock:
            if self._data["state"] != "idle":
                raise CodexAppServerRelayError("codex_unsafe_config")
            relay = self

            class Server(HTTPServer):
                def get_request(self):
                    client, address = super().get_request()
                    client.settimeout(min(0.5, max(0.001, relay._deadline - time.monotonic())))
                    with relay._lock:
                        relay._client = client
                    return client, address

            class Handler(BaseHTTPRequestHandler):
                protocol_version = "HTTP/1.0"

                def log_message(self, *_args):
                    pass

                def do_POST(self):
                    relay._handle(self)

                def do_GET(self):
                    relay._refuse(self, 405)

            self._server = Server(("127.0.0.1", 0), Handler)
            self._server.timeout = 0.05
            self._data["state"] = "listening"
            self._thread = threading.Thread(
                target=self._serve, name="jarvis-codex-relay", daemon=True
            )
            self._thread.start()
        return self

    def _serve(self):
        try:
            while not self._stop.is_set() and not self._cancel.is_set():
                if time.monotonic() >= self._deadline:
                    return
                self._server.handle_request()
        except (OSError, ValueError):
            if not self._stop.is_set():
                self._record(outcome="failed", last_error="codex_transport_failed")

    def _refuse(self, handler, status):
        with self._lock:
            self._data["rejected_requests"] += 1
        try:
            handler.send_response(status)
            handler.send_header("Content-Length", "0")
            handler.send_header("Connection", "close")
            handler.end_headers()
        except OSError:
            pass
        handler.close_connection = True

    def _discard_duplicate_body(self, handler, lengths):
        # Authenticated one-shot duplicates cannot spend another reservation.
        # Consume only unambiguous, bounded framing before the empty refusal:
        # closing with a ready POST body unread can reset a loopback peer.
        # This is best effort, not request parsing or universal RST prevention.
        if (
            len(lengths) != 1
            or not lengths[0].isascii()
            or not lengths[0].isdigit()
            or handler.headers.get("Transfer-Encoding") is not None
        ):
            return
        try:
            remaining_bytes = int(lengths[0])
        except ValueError:
            return
        if not 1 <= remaining_bytes <= _BODY_LIMIT:
            return
        previous_timeout = handler.connection.gettimeout()
        end = min(self._deadline, time.monotonic() + 0.05)
        try:
            while remaining_bytes:
                budget = min(0.05, end - time.monotonic(), self._remaining())
                if budget <= 0:
                    return
                handler.connection.settimeout(budget)
                chunk = handler.rfile.read1(min(8192, remaining_bytes))
                if not chunk:
                    return
                remaining_bytes -= len(chunk)
        except (OSError, ValueError, CodexAppServerRelayError):
            pass  # No content or private exception details enter diagnostics.
        finally:
            try:
                handler.connection.settimeout(previous_timeout)
            except OSError:
                pass

    def _handle(self, handler):
        sent_headers = False
        try:
            self._remaining()
            auth = handler.headers.get_all("Authorization", [])
            lengths = handler.headers.get_all("Content-Length", [])
            if (
                handler.path != "/v1/responses"
                or len(auth) != 1
                or not hmac.compare_digest(auth[0], "Bearer " + self._cap)
            ):
                self._refuse(handler, 403)
                return
            with self._lock:
                duplicate = self._data["reserved_requests"] != 0
                if duplicate:
                    self._data["extra_requests_rejected"] += 1
            if duplicate:
                self._discard_duplicate_body(handler, lengths)
                self._refuse(handler, 409)
                return
            if (
                len(lengths) != 1
                or not lengths[0].isascii()
                or not lengths[0].isdigit()
                or not 1 <= int(lengths[0]) <= _BODY_LIMIT
                or handler.headers.get("Transfer-Encoding") is not None
            ):
                self._refuse(handler, 400)
                return
            raw = handler.rfile.read(int(lengths[0]))
            if len(raw) != int(lengths[0]):
                raise ValueError
            _body(raw)
            self._remaining()
            with self._lock:
                if self._data["reserved_requests"]:
                    self._data["extra_requests_rejected"] += 1
                    duplicate = True
                else:
                    self._data["reserved_requests"] = 1
                    duplicate = False
            if duplicate:
                self._refuse(handler, 409)
                return
            secret = "jarvis-relay-fixture" if self._fixture_port is not None else self._token()
            self._remaining()
            if (
                type(secret) is not str
                or not 1 <= len(secret) <= 8192
                or any(not 33 <= ord(char) <= 126 for char in secret)
            ):
                raise CodexAppServerRelayError("codex_not_authorized")
            if self._fixture_port is None:
                factory = self._factory or http.client.HTTPSConnection
                connection = factory(
                    "api.openai.com",
                    443,
                    context=ssl.create_default_context(),
                    timeout=self._remaining(),
                )
            else:
                factory = self._factory or http.client.HTTPConnection
                connection = factory("127.0.0.1", self._fixture_port, timeout=self._remaining())
            with self._lock:
                self._connection = connection
                self._data.update(
                    forwarded_requests=1,
                    outcome="forwarding",
                    forwarded_body_sha256=hashlib.sha256(raw).hexdigest(),
                )
            self._remaining()
            connection.request(
                "POST",
                "/v1/responses",
                body=raw,
                headers={
                    "Authorization": "Bearer " + secret,
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream",
                    "Accept-Encoding": "identity",
                    "Content-Length": str(len(raw)),
                },
            )
            with self._lock:
                if getattr(connection, "sock", None) is not None:
                    self._sockets.append(connection.sock)
            if self._sockets:
                self._sockets[-1].settimeout(self._remaining())
            response = connection.getresponse()
            with self._lock:
                self._response = response
            headers = response.getheaders()
            media = [value for key, value in headers if key.lower() == "content-type"]
            encoding = [value for key, value in headers if key.lower() == "content-encoding"]
            length = [value for key, value in headers if key.lower() == "content-length"]
            supported = (
                len(media) == 1
                and type(media[0]) is str
                and re.fullmatch(
                    r'text/event-stream(?:[ \t]*;[ \t]*charset[ \t]*=[ \t]*(?:utf-8|"utf-8"))?',
                    media[0].strip(),
                    re.IGNORECASE,
                )
                is not None
            )
            self._record(
                upstream_status=response.status if type(response.status) is int else None,
                response_media_type_present=bool(media),
                upstream_media_type=("sse" if supported else "unsupported" if media else "missing"),
            )
            if (
                response.status != 200
                or not supported
                or len(encoding) > 1
                or (encoding and encoding[0].strip().lower() != "identity")
                or len(length) > 1
                or (
                    length
                    and (
                        not length[0].isascii()
                        or not length[0].isdigit()
                        or int(length[0]) > _STREAM_LIMIT
                    )
                )
            ):
                raise CodexAppServerRelayError("codex_protocol_error")
            self._remaining()
            handler.send_response(200)
            handler.send_header("Content-Type", "text/event-stream")
            handler.send_header("Connection", "close")
            handler.end_headers()
            sent_headers = True
            self._record(outcome="streaming")
            total = 0
            while True:
                self._remaining()
                if self._sockets:
                    self._sockets[-1].settimeout(self._remaining())
                chunk = response.read1(min(65_536, _STREAM_LIMIT - total + 1))
                if not chunk:
                    break
                total += len(chunk)
                if total > _STREAM_LIMIT:
                    raise CodexAppServerRelayError("codex_output_limit")
                self._remaining()
                handler.wfile.write(chunk)
                handler.wfile.flush()
                self._record(bytes_forwarded=total)
            if length and total != int(length[0]):
                raise CodexAppServerRelayError("codex_protocol_error")
            self._remaining()
            self._record(outcome="completed")
        except CodexAppServerRelayError as error:
            outcome = {"codex_cancelled": "cancelled", "codex_timeout": "timed_out"}.get(
                error.code, "failed"
            )
            self._record(outcome=outcome, last_error=error.code)
            if not sent_headers:
                self._refuse(handler, 502)
        except (ValueError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError):
            self._record(outcome="failed", last_error="codex_protocol_error")
            if not sent_headers:
                self._refuse(handler, 400)
        except Exception:
            stopped = self._cancel.is_set() or self._stop.is_set()
            late = time.monotonic() >= self._deadline
            code = (
                "codex_cancelled"
                if stopped
                else "codex_timeout"
                if late
                else "codex_transport_failed"
            )
            self._record(
                outcome="cancelled" if stopped else "timed_out" if late else "failed",
                last_error=code,
            )
            if not sent_headers:
                self._refuse(handler, 502)
        finally:
            handler.close_connection = True
            for resource in (self._response, self._connection):
                if resource is not None:
                    try:
                        resource.close()
                    except Exception:
                        self._resources_ok = False
            with self._lock:
                self._response = self._connection = self._client = None

    def close(self):
        self._stop.set()
        with self._lock:
            server, thread, client = self._server, self._thread, self._client
            sockets = list(self._sockets) + ([client] if client is not None else [])
            connection = self._connection
            if connection is not None and getattr(connection, "sock", None) is not None:
                sockets.append(connection.sock)
        for owned in sockets:
            try:
                owned.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            except Exception:
                self._resources_ok = False
        if server is not None:
            try:
                server.server_close()
            except Exception:
                self._resources_ok = False
        if thread is not None:
            try:
                thread.join(timeout=3)
            except Exception:
                self._resources_ok = False
        confirmed = (thread is None or not thread.is_alive()) and self._resources_ok
        self._record(cleanup_confirmed=confirmed, state="closed" if confirmed else "cleanup_failed")
        if not confirmed:
            raise CodexAppServerRelayError("codex_cleanup_failed")

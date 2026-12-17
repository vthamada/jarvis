"""Bounded same-origin loopback HTTP adapter; never constructs or bypasses Core."""

from __future__ import annotations

import json
import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .contracts import (
    CLIENT_HEADER,
    MAX_BODY_BYTES,
    MAX_QUERY_CHARACTERS,
    TICKET_PATTERN,
    LocalWebRejected,
)
from .local_auth import LocalAuth

ASSET_ROOT = Path(__file__).resolve().parent.parent / "jarvis_web"
ASSETS = {
    "/": ("live-index.html", "text/html; charset=utf-8"),
    "/live-app.mjs": ("live-app.mjs", "text/javascript; charset=utf-8"),
    "/live-schema.mjs": ("live-schema.mjs", "text/javascript; charset=utf-8"),
    "/live-agent-profiles.mjs": ("live-agent-profiles.mjs", "text/javascript; charset=utf-8"),
    "/live-group-chat.mjs": ("live-group-chat.mjs", "text/javascript; charset=utf-8"),
    "/live-window-review.mjs": ("live-window-review.mjs", "text/javascript; charset=utf-8"),
    "/live-window-focus.mjs": ("live-window-focus.mjs", "text/javascript; charset=utf-8"),
    "/live-window-voice.mjs": ("live-window-voice.mjs", "text/javascript; charset=utf-8"),
    "/live-chat-view.mjs": ("live-chat-view.mjs", "text/javascript; charset=utf-8"),
    "/live-chat-presence.mjs": ("live-chat-presence.mjs", "text/javascript; charset=utf-8"),
    "/live-conversation-history.mjs": (
        "live-conversation-history.mjs", "text/javascript; charset=utf-8"
    ),
    "/live-controller.mjs": ("live-controller.mjs", "text/javascript; charset=utf-8"),
    '/live-conversation-projection.mjs': (
        'live-conversation-projection.mjs', 'text/javascript; charset=utf-8'),
    '/live-dialogue-projection.mjs': (
        'live-dialogue-projection.mjs', 'text/javascript; charset=utf-8'),
    '/live-dialogue-tools-projection.mjs': (
        'live-dialogue-tools-projection.mjs', 'text/javascript; charset=utf-8'),
    "/live-job-activity.mjs": ("live-job-activity.mjs", "text/javascript; charset=utf-8"),
    "/live-browser-missions.mjs": ("live-browser-missions.mjs", "text/javascript; charset=utf-8"),
    "/live-generative-projection.mjs": (
        "live-generative-projection.mjs", "text/javascript; charset=utf-8"
    ),
    "/live-style.css": ("live-style.css", "text/css; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/particle-sphere.mjs": ("particle-sphere.mjs", "text/javascript; charset=utf-8"),
    "/cinematic.css": ("cinematic.css", "text/css; charset=utf-8"),
    "/app-shell.css": ("app-shell.css", "text/css; charset=utf-8"),
    "/live-presence.mjs": ("live-presence.mjs", "text/javascript; charset=utf-8"),
    "/local-voice-playback.mjs": ("local-voice-playback.mjs", "text/javascript; charset=utf-8"),
    "/microphone-capture.mjs": ("microphone-capture.mjs", "text/javascript; charset=utf-8"),
    "/live-conversation-voice.mjs": (
        "live-conversation-voice.mjs", "text/javascript; charset=utf-8"
    ),
    "/live-voice-controls.mjs": ("live-voice-controls.mjs", "text/javascript; charset=utf-8"),
}
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'none'; font-src 'none'; media-src 'none'; worker-src 'none'; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
)
COOKIE_NAME = "jarvis_local_session"
MAX_REQUEST_THREADS = 8
REQUEST_READ_SECONDS = 5.0
_TOKEN = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_AGENT_ACTION = re.compile(r"/api/agents/(agent-[0-9a-f]{32})/(status|conversations)\Z",
                           re.ASCII)
_GROUP_CHAT = re.compile(r"/api/groups/(group-[0-9a-f]{32})/chat"
                         r"(?:/before/([1-9][0-9]{0,19}))?\Z", re.ASCII)
_GROUP_INTERRUPTIONS = re.compile(r"/api/groups/(group-[0-9a-f]{32})/interruptions"
                                  r"(?:/before/([1-9][0-9]{0,19}))?\Z", re.ASCII)
_GROUP_SEND = re.compile(r"/api/groups/(group-[0-9a-f]{32})/messages\Z", re.ASCII)
_GROUP_RESUME = re.compile(r"/api/groups/(group-[0-9a-f]{32})/runs/"
                           r"(group-run-[0-9a-f]{32})/resume\Z", re.ASCII)
_GROUP_RUN = re.compile(r"/api/group-runs/(group-run-[0-9a-f]{32})(/cancel)?\Z", re.ASCII)
_HISTORY_LIST = re.compile(r"/api/conversations(?:/page/([1-9][0-9]{0,19}))?\Z", re.ASCII)
_HISTORY_PREVIEWS = re.compile(
    r"/api/conversations/previews(?:/page/([1-9][0-9]{0,19}))?\Z", re.ASCII,
)
_HISTORY_SELECT = re.compile(r"/api/conversations/(conversation-[0-9a-f]{32})/select\Z", re.ASCII)
_CONVERSATION_HEADER = re.compile(r"conversation-[0-9a-f]{32}\Z", re.ASCII)
_HISTORY_TURNS = re.compile(
    r"/api/conversations/(conversation-[0-9a-f]{32})/turns(?:/before/([1-9][0-9]{0,19}))?\Z",
    re.ASCII,
)
_RESULT_CANCEL = re.compile(r"/api/results/(web-request-[0-9a-f]{32})/cancel\Z", re.ASCII)
_RESULT_EVENTS = re.compile(r"/api/results/(web-request-[0-9a-f]{32})/events\Z", re.ASCII)
_ERROR_STATUS = {
    "auth_unavailable": 503,
    "pairing_unavailable": 403,
    "pairing_rate_limited": 429,
    "pairing_refused": 403,
    "session_refused": 401,
    "csrf_refused": 403,
    "analysis_invalid": 400,
    "analysis_busy": 409,
    "analysis_ticket_refused": 403,
    "analysis_closed": 503,
    "generative_unavailable": 409,
    "conversation_unavailable": 409,
    "conversation_history_disabled": 409,
    "conversation_history_refused": 403,
    "conversation_history_unavailable": 503,
    "agent_profiles_refused": 403,
    "agent_profiles_unavailable": 503,
    "agent_profiles_disabled": 409,
    "agent_destination_unavailable": 409,
    "group_chat_invalid": 400,
    "group_chat_refused": 403,
    "group_chat_disabled": 409,
    "group_chat_unavailable": 503,
    "group_profile_unavailable": 409,
    "group_author_evidence_unavailable": 409,
    "group_chat_budget_exhausted": 409,
    "group_chat_cancelled": 409,
    "group_chat_timed_out": 504,
    "job_activity_disabled": 409,
    "job_activity_unavailable": 503,
    "voice_disabled": 409,
    "voice_busy": 409,
    "voice_invalid": 400,
    "voice_unavailable": 503,
    "voice_cancelled": 409,
    "voice_expired": 409,
    "voice_ticket_refused": 403,
}


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise LocalWebRejected("request_invalid")
        result[key] = value
    return result


class LocalWebServer(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    request_queue_size = MAX_REQUEST_THREADS

    def __init__(self, service: object, port: int, auth: LocalAuth, job_activity_profile=None,
                 voice_profile=None, voice_service=None, browser_panel=None):
        self.browser_panel = browser_panel
        if job_activity_profile is not None:
            from .job_activity_profile import JobActivityProfile

            if type(job_activity_profile) is not JobActivityProfile:
                raise ValueError("invalid_job_activity_profile")
        self.job_activity_profile = job_activity_profile
        self.auth = auth
        self.analysis_service = service
        from .voice_service import LocalVoiceService

        if voice_service is not None and type(voice_service) is not LocalVoiceService:
            raise ValueError("invalid_voice_service")
        self.voice_service = voice_service or LocalVoiceService(service, voice_profile)
        self._slots = threading.BoundedSemaphore(MAX_REQUEST_THREADS)
        self._requests: set[socket.socket] = set()
        self._requests_lock = threading.Lock()
        super().__init__(("127.0.0.1", port), LocalWebHandler)

    def process_request(self, request: socket.socket, client_address: tuple[str, int]) -> None:
        if not self._slots.acquire(blocking=False):
            try:
                # Consume a small bounded header prefix before closing: on Windows
                # unread incoming bytes can reset the connection before the 503.
                deadline = time.monotonic() + 0.05
                incoming = bytearray()
                while len(incoming) < 8192 and b"\r\n\r\n" not in incoming:
                    request.settimeout(max(0.001, deadline - time.monotonic()))
                    chunk = request.recv(min(4096, 8192 - len(incoming)))
                    if not chunk:
                        break
                    incoming.extend(chunk)
                    if time.monotonic() >= deadline:
                        break
                request.settimeout(0.2)
                payload = b'{"error_code":"server_busy"}'
                request.sendall(
                    b"HTTP/1.0 503 Service Unavailable\r\nContent-Type: application/json\r\n"
                    b"Connection: close\r\nCache-Control: no-store\r\n"
                    b"X-Content-Type-Options: nosniff\r\nContent-Security-Policy: "
                    + CSP.encode("ascii")
                    + b"\r\nContent-Length: "
                    + str(len(payload)).encode("ascii")
                    + b"\r\n\r\n"
                    + payload
                )
            except OSError:
                pass
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(
        self, request: socket.socket, client_address: tuple[str, int]
    ) -> None:
        try:
            with self._requests_lock:
                self._requests.add(request)
            super().process_request_thread(request, client_address)
        finally:
            with self._requests_lock:
                self._requests.discard(request)
            self._slots.release()

    def handle_error(self, request: object, client_address: object) -> None:
        pass  # Never print request, body, identity or exception payloads.

    def server_close(self) -> None:
        self.voice_service.close()
        self.auth.close()
        with self._requests_lock:
            for request in self._requests:
                try:
                    request.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        super().server_close()


class LocalWebHandler(BaseHTTPRequestHandler):
    server_version = "JarvisLocal/1"
    sys_version = ""
    server: LocalWebServer

    def setup(self) -> None:
        self.request.settimeout(2.0)
        super().setup()
        self._body_read = False
        self._deadline = threading.Timer(REQUEST_READ_SECONDS, self._abort_read)
        self._deadline.daemon = True
        self._deadline.start()

    def _abort_read(self) -> None:
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def finish(self) -> None:
        self._deadline.cancel()
        super().finish()

    def log_message(self, format: str, *args: object) -> None:
        pass

    def _reply(
        self,
        status: int,
        payload: bytes,
        content_type: str = "application/json; charset=utf-8",
        *,
        cookie: str | None = None,
        head: bool = False,
    ) -> None:
        self.close_connection = True
        self.send_response(status)
        for key, value in (
            ("Content-Type", content_type),
            ("Content-Length", str(len(payload))),
            ("Content-Security-Policy", CSP),
            ("X-Content-Type-Options", "nosniff"),
            ("Referrer-Policy", "no-referrer"),
            ("Cache-Control", "no-store"),
            ("Permissions-Policy", "camera=(), microphone=" + (
                "(self)" if self.server.voice_service.config()["asr_enabled"] else "()"
            ) + ", geolocation=()"),
            ("Connection", "close"),
        ):
            self.send_header(key, value)
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        if not head:
            self.wfile.write(payload)

    def _json(
        self,
        status: int,
        payload: object,
        *,
        cookie: str | None = None,
        fence: tuple[str, object, bool] | None = None,
    ) -> None:
        rendered = json.dumps(
            payload, ensure_ascii=True, allow_nan=False, separators=(",", ":")
        ).encode("ascii")
        if fence is not None:
            self._fence(*fence)
        self._reply(status, rendered, cookie=cookie)

    def _fence(self, token: str, identity: object, csrf: bool = True) -> None:
        current = (
            self.server.auth.csrf(token, self.headers.get("X-Jarvis-CSRF", ""))
            if csrf
            else self.server.auth.authenticate(token)
        )
        if current is not identity:
            raise LocalWebRejected("session_refused")

    def _error(self, status: int, code: str) -> None:
        self._discard_rejected_body()
        self._json(status, {"error_code": code})

    def _discard_rejected_body(self) -> None:
        """Bounded discard, never validation: preserve deny response on Windows."""
        if self._body_read or not hasattr(self, "headers"):
            return
        if (
            self.command != "POST"
            and self.headers.get("Content-Length") is None
            and self.headers.get("Transfer-Encoding") is None
        ):
            return
        maximum = MAX_BODY_BYTES + 8192
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) == 1 and re.fullmatch(r"[0-9]{1,9}", lengths[0], re.ASCII):
            maximum = min(maximum, int(lengths[0]))
        deadline = time.monotonic() + 0.05
        try:
            while maximum > 0:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self.connection.settimeout(remaining)
                chunk = self.rfile.read1(min(4096, maximum))
                if not chunk:
                    break
                maximum -= len(chunk)
        except OSError:
            pass
        finally:
            self.connection.settimeout(2.0)
            self._body_read = True

    def send_error(self, code: int, message=None, explain=None) -> None:
        self._error(code if code in {400, 401, 403, 409, 413, 429, 503} else 400, "request_invalid")

    def _boundary(self, *, post: bool, api: bool) -> None:
        names = [name.lower() for name in self.headers.keys()]
        if len(names) != len(set(names)) or any(
            "\r" in value or "\n" in value for value in self.headers.values()
        ):
            raise LocalWebRejected("request_invalid")
        origin = f"http://127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != origin[7:]:
            raise LocalWebRejected("origin_refused")
        if post and self.headers.get("Origin") != origin:
            raise LocalWebRejected("origin_refused")
        if not post and self.headers.get("Origin") not in {None, origin}:
            raise LocalWebRejected("origin_refused")
        if self.headers.get("Sec-Fetch-Site") not in {None, "same-origin", "none"}:
            raise LocalWebRejected("origin_refused")
        if api and self.headers.get("X-Jarvis-Client") != CLIENT_HEADER:
            raise LocalWebRejected("client_refused")
        if (
            "?" in self.path
            or "#" in self.path
            or not self.path.startswith("/")
            or self.path.startswith("//")
        ):
            raise LocalWebRejected("request_invalid")
        if (
            self.headers.get("Transfer-Encoding") is not None
            or self.headers.get("Expect") is not None
        ):
            raise LocalWebRejected("request_invalid")
        if not post and self.headers.get("Content-Length") not in {None, "0"}:
            raise LocalWebRejected("request_invalid")

    def _body(self, keys: set[str], *, allow_coverage=False,
              optional: tuple[str, ...] = ()) -> dict[str, object]:
        if self.headers.get("Content-Type") not in {
            "application/json",
            "application/json; charset=utf-8",
        }:
            raise LocalWebRejected("request_invalid")
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"0|[1-9][0-9]{0,8}", length, re.ASCII):
            raise LocalWebRejected("request_invalid")
        if int(length) > MAX_BODY_BYTES:
            raise LocalWebRejected("request_too_large")
        raw = self.rfile.read(int(length))
        if len(raw) != int(length):
            raise LocalWebRejected("request_invalid")
        self._body_read = True
        try:
            value = json.loads(
                raw.decode("utf-8", errors="strict"),
                object_pairs_hook=_object,
                parse_constant=lambda _: (_ for _ in ()).throw(ValueError()),
            )
        except (ValueError, UnicodeError, RecursionError):
            raise LocalWebRejected("request_invalid") from None
        if type(value) is not dict:
            raise LocalWebRejected("request_invalid")
        if allow_coverage and "coverage" in value:
            if (value["coverage"] != "all_authorized"
                    or getattr(self.server.analysis_service, "adaptive_dialogue_enabled", False)
                    is not True):
                raise LocalWebRejected("request_invalid")
            keys = keys | {"coverage"}
        if set(value).difference(optional) != keys:
            raise LocalWebRejected("request_invalid")
        self._deadline.cancel()
        return value

    def _group_send_body(self):
        body = self._body({"content", "recipient_ids", "consent", "parent_message_id",
                           "delegation_consent"},
                          optional=("review_key", "return_review", "send_key", "staged",
                                    "author_evidence_consent"),
                          allow_coverage=True)
        if "author_evidence_consent" in body and (
            body["author_evidence_consent"] is not True or body.get("return_review") is not True
        ):
            raise LocalWebRejected("request_invalid")
        if "staged" in body and (
            body["staged"] is not True or "coverage" in body or "send_key" not in body
            or getattr(self.server.analysis_service, "adaptive_groups_enabled", False) is not True
            or type(body["recipient_ids"]) is not list or len(body["recipient_ids"]) not in (2, 3)
        ):
            raise LocalWebRejected("request_invalid")
        if "coverage" in body and (
            getattr(self.server.analysis_service, "adaptive_groups_enabled", False) is not True
            or "send_key" not in body or type(body["recipient_ids"]) is not list
            or len(body["recipient_ids"]) != 1
        ):
            raise LocalWebRejected("request_invalid")
        if "send_key" in body:
            key = body["send_key"]
            if (type(key) is not str or not re.fullmatch(r"[0-9a-f]{32}", key)
                    or "review_key" in body or "return_review" in body
                    or body["parent_message_id"] is not None
                    or body["consent"] is not True or body["delegation_consent"] is not False):
                raise LocalWebRejected("request_invalid")
            # Keep mention resolution and the effective target order in the host.
            return body
        if "return_review" in body and (
                body["return_review"] is not True or "review_key" not in body):
            raise LocalWebRejected("request_invalid")
        if "review_key" not in body:
            return body
        # An explicit null or malformed key must never become an ordinary
        # handoff. Membership, parent scope and replay remain host decisions.
        key, parent, targets = body["review_key"], body["parent_message_id"], body["recipient_ids"]
        if (type(key) is not str or not re.fullmatch(r"[0-9a-f]{32}", key)
                or body["consent"] is not True or body["delegation_consent"] is not True
                or type(parent) is not str or not re.fullmatch(r"chat-message-[0-9a-f]{32}", parent)
                or type(targets) is not list or len(targets) != 1
                or type(targets[0]) is not str
                or not re.fullmatch(r"agent-[0-9a-f]{32}", targets[0])):
            raise LocalWebRejected("request_invalid")
        return body

    def _token(self) -> str:
        cookie = self.headers.get("Cookie", "")
        parts = [part.strip().split("=", 1) for part in cookie.split(";")]
        names = [part[0] for part in parts]
        if any(len(part) != 2 for part in parts) or len(names) != len(set(names)):
            raise LocalWebRejected("session_refused")
        tokens = [part[1] for part in parts if part[0] == COOKIE_NAME]
        if len(tokens) != 1 or not _TOKEN.fullmatch(tokens[0]):
            raise LocalWebRejected("session_refused")
        return tokens[0]

    def _voice_body(self) -> bytes:
        from .voice_service import MAX_CAPTURE_BYTES

        if (self.headers.get("Content-Type") != "audio/wav"
                or self.headers.get("X-Jarvis-Voice-Consent") != "local-audio-v1"):
            raise LocalWebRejected("voice_invalid")
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[1-9][0-9]{0,8}", length, re.ASCII):
            raise LocalWebRejected("voice_invalid")
        if int(length) > MAX_CAPTURE_BYTES:
            raise LocalWebRejected("request_too_large")
        raw = self.rfile.read(int(length))
        self._body_read = True
        self._deadline.cancel()
        if len(raw) != int(length):
            raise LocalWebRejected("voice_invalid")
        return raw

    def _identity(self, *, csrf: bool):
        token = self._token()
        if csrf:
            return token, self.server.auth.csrf(token, self.headers.get("X-Jarvis-CSRF", ""))
        return token, self.server.auth.authenticate(token)

    def _browser_missions(self, token, identity, *, cancel=None):
        panel = self.server.browser_panel
        if panel is None:
            raise LocalWebRejected("job_activity_disabled")
        self._fence(token, identity)
        items = panel(cancel=cancel)
        self._json(200, {
            "schema_version": "jarvis-local-browser-missions-v1",
            "session_ref": identity.session_ref,
            "missions": items,
        }, fence=(token, identity, True))

    def _history_service(self):
        service = self.server.analysis_service
        if getattr(service, "history_enabled", False) is not True:
            raise LocalWebRejected("conversation_history_disabled")
        return service

    def _stream_result_events(self, token: str, identity: object, ticket: str) -> None:
        service = self.server.analysis_service
        wait_fn = getattr(service, "wait_for_change", None)
        if not callable(wait_fn):
            raise LocalWebRejected("service_unavailable")
        self._fence(token, identity)
        phase, current = wait_fn(identity, ticket, None, timeout=0.0)
        self.close_connection = True
        self.send_response(200)
        for key, value in (
            ("Content-Type", "text/event-stream; charset=utf-8"),
            ("Content-Security-Policy", CSP),
            ("X-Content-Type-Options", "nosniff"),
            ("Referrer-Policy", "no-referrer"),
            ("Cache-Control", "no-store"),
            ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
            ("Connection", "close"),
        ):
            self.send_header(key, value)
        self.end_headers()

        def emit(event_name: str, payload: object) -> None:
            encoded = json.dumps(
                payload, ensure_ascii=True, allow_nan=False, separators=(",", ":"),
            ).encode("ascii")
            frame = b"event: " + event_name.encode("ascii") + b"\ndata: " + encoded + b"\n\n"
            self._fence(token, identity)
            self.wfile.write(frame)
            self.wfile.flush()

        deadline = time.monotonic() + 25.0
        last_key: tuple[str, str] | None = None
        try:
            while True:
                self._fence(token, identity)
                key = (current["status"], phase)
                if current["status"] in {"completed", "failed"}:
                    emit("done", current)
                    return
                if key != last_key:
                    emit("status", {
                        "ticket": ticket, "status": current["status"], "phase": phase,
                    })
                    last_key = key
                remaining = deadline - time.monotonic()
                if remaining <= 0 or current["status"] != "running":
                    return
                phase, current = wait_fn(identity, ticket, last_key, timeout=min(1.5, remaining))
        except (LocalWebRejected, OSError):
            return

    def _issue_ticket(self, identity, mode, *, consent=False, all_reports=False):
        service = self.server.analysis_service
        coverage = {"all_reports": True} if all_reports else {}
        if getattr(service, "history_enabled", False) is True:
            expected = self.headers.get("X-Jarvis-Conversation", "")
            if expected == "none":
                expected = None
            elif not _CONVERSATION_HEADER.fullmatch(expected):
                raise LocalWebRejected("conversation_history_refused")
            return service.issue_bound_ticket(
                identity, mode, expected_conversation_id=expected, consent=consent, **coverage,
            )
        if mode == "native":
            return service.issue_ticket(identity)
        dispatch = {"generative": "issue_generative_ticket",
                    "conversation": "issue_conversation_ticket",
                    "dialogue": "issue_dialogue_ticket"}
        return getattr(service, dispatch[mode])(identity, consent=consent, **coverage)

    def _handle(self, *, post: bool = False, head: bool = False) -> None:
        try:
            api = self.path.startswith("/api/")
            self._boundary(post=post, api=api)
            service, auth = self.server.analysis_service, self.server.auth
            if head and api:
                self._error(400, "request_invalid")
                return
            if post:
                if self.path == "/api/pair":
                    body = self._body({"secret"})
                    token, _, identity = auth.pair(body["secret"])
                    bind = getattr(type(service), "bind_web_session", None)
                    if bind is not None:
                        bind(service, identity, auth.work_cancellation)
                    payload = auth.session_payload(token, service.current_ticket(identity))
                    self._json(
                        200,
                        payload,
                        cookie=(
                            f"{COOKIE_NAME}={token}; HttpOnly; SameSite=Strict; Path=/; "
                            f"Max-Age={payload['expires_in_seconds']}"
                        ),
                        fence=(token, identity, False),
                    )
                    return
                token, identity = self._identity(csrf=True)
                if match := re.fullmatch(r"/api/browser-missions/(browser-[a-f0-9]{32})/cancel",
                                         self.path):
                    self._body(set())
                    self._browser_missions(token, identity, cancel=match[1])
                elif self.path == "/api/native-account":
                    body = self._body({"action", "model_ref", "consent"}, optional=("challenge",))
                    if (body["action"] not in ("status", "login")
                            or ("challenge" in body) != (body["action"] == "login")
                            or "challenge" in body and (
                                type(body["challenge"]) is not str
                                or not re.fullmatch("[a-f0-9]{32}", body["challenge"]))):
                        raise LocalWebRejected("request_invalid")
                    if getattr(service, "native_accounts_enabled", False) is not True:
                        raise LocalWebRejected("agent_profiles_refused")
                    self._fence(token, identity)
                    result = self._history_service().native_account(identity, **body)
                    self._json(200, result, fence=(token, identity, True))
                elif self.path == "/api/agents":
                    body = self._body({"name", "role", "model_ref"})
                    self._fence(token, identity)
                    result = self._history_service().agent_create(identity, **body)
                    self._json(201, result, fence=(token, identity, True))
                elif self.path == "/api/groups":
                    body = self._body({"title", "agent_ids"})
                    self._fence(token, identity)
                    result = self._history_service().agent_group_create(identity, **body)
                    self._json(201, result, fence=(token, identity, True))
                elif match := _GROUP_RESUME.fullmatch(self.path):
                    body = self._body({"consent", "proof", "recipient_ids"})
                    targets = body["recipient_ids"]
                    if (body["consent"] is not True or type(body["proof"]) is not str
                            or re.fullmatch(r"[0-9a-f]{64}", body["proof"]) is None
                            or type(targets) is not list or not 1 <= len(targets) <= 3
                            or any(type(value) is not str
                                   or not re.fullmatch(r"agent-[0-9a-f]{32}", value)
                                   for value in targets)
                            or len(set(targets)) != len(targets)):
                        raise LocalWebRejected("request_invalid")
                    self._fence(token, identity)
                    result = self._history_service().group_resume(
                        identity, match[1], match[2], **body,
                    )
                    self._json(202, result, fence=(token, identity, True))
                elif match := _GROUP_SEND.fullmatch(self.path):
                    body = self._group_send_body()
                    self._fence(token, identity)
                    result = self._history_service().group_send(identity, match[1], **body)
                    self._json(202, result, fence=(token, identity, True))
                elif (match := _GROUP_RUN.fullmatch(self.path)) and match[2] == "/cancel":
                    self._body(set())
                    self._fence(token, identity)
                    result = self._history_service().group_cancel(identity, match[1])
                    self._json(200, result, fence=(token, identity, True))
                elif match := _AGENT_ACTION.fullmatch(self.path):
                    body = self._body({"status"} if match[2] == "status" else set())
                    self._fence(token, identity)
                    host = self._history_service()
                    result = (host.agent_status(identity, match[1], **body) if match[2] == "status"
                              else host.agent_conversation_create(identity, match[1]))
                    self._json(200 if match[2] == "status" else 201, result,
                               fence=(token, identity, True))
                elif self.path == "/api/conversations":
                    self._body(set())
                    self._fence(token, identity)
                    result = self._history_service().conversation_create(identity)
                    self._json(201, result, fence=(token, identity, True))
                elif match := _HISTORY_SELECT.fullmatch(self.path):
                    self._body(set())
                    self._fence(token, identity)
                    result = self._history_service().conversation_select(identity, match[1])
                    self._json(200, result, fence=(token, identity, True))
                elif self.path == "/api/voice/transcriptions":
                    if not self.server.voice_service.config()["asr_enabled"]:
                        raise LocalWebRejected("voice_disabled")
                    raw = self._voice_body()
                    self._fence(token, identity)
                    result = self.server.voice_service.start_transcription(
                        identity, raw, consent=True,
                    )
                    self._json(202, result, fence=(token, identity, True))
                elif self.path == "/api/voice/speech":
                    body = self._body({"ticket", "consent"})
                    self._fence(token, identity)
                    result = self.server.voice_service.start_speech(
                        identity, body["ticket"], consent=body["consent"],
                    )
                    self._json(202, result, fence=(token, identity, True))
                elif self.path == "/api/voice/cancel":
                    body = self._body({"job_id"})
                    self._fence(token, identity)
                    result = self.server.voice_service.cancel(identity, body["job_id"])
                    self._json(200, result, fence=(token, identity, True))
                elif self.path == "/api/tickets":
                    self._body(set())
                    self._fence(token, identity)
                    result = self._issue_ticket(identity, "native")
                    self._json(201, result, fence=(token, identity, True))
                elif self.path == "/api/generative-tickets":
                    body = self._body({"consent"})
                    if body["consent"] is not True:
                        raise LocalWebRejected("analysis_invalid")
                    self._fence(token, identity)
                    result = self._issue_ticket(identity, "generative", consent=True)
                    self._json(201, result, fence=(token, identity, True))
                elif self.path == '/api/conversation-tickets':
                    body = self._body({'consent'})
                    if body['consent'] is not True:
                        raise LocalWebRejected('analysis_invalid')
                    self._fence(token, identity)
                    result = self._issue_ticket(identity, "conversation", consent=True)
                    self._json(201, result, fence=(token, identity, True))
                elif self.path == '/api/dialogue-tickets':
                    body = self._body({'consent'}, allow_coverage=True)
                    if body['consent'] is not True:
                        raise LocalWebRejected('analysis_invalid')
                    self._fence(token, identity)
                    result = self._issue_ticket(identity, "dialogue", consent=True,
                                                all_reports="coverage" in body)
                    self._json(201, result, fence=(token, identity, True))
                elif self.path in {
                    "/api/analysis", "/api/generative-analysis",
                    '/api/conversation', '/api/dialogue',
                }:
                    generative = self.path == "/api/generative-analysis"
                    conversation = self.path == '/api/conversation'
                    dialogue = self.path == '/api/dialogue'
                    body = self._body(
                        {"ticket", "query", "consent"} if generative or conversation or dialogue
                        else {"ticket", "query"},
                        allow_coverage=dialogue,
                    )
                    if (generative or conversation or dialogue) and body["consent"] is not True:
                        raise LocalWebRejected("analysis_invalid")
                    if type(body["ticket"]) is not str or not TICKET_PATTERN.fullmatch(
                        body["ticket"]
                    ):
                        raise LocalWebRejected("analysis_invalid")
                    query = body["query"]
                    if (
                        type(query) is not str
                        or not 1 <= len(query) <= MAX_QUERY_CHARACTERS
                        or not query.strip()
                    ):
                        raise LocalWebRejected("analysis_invalid")
                    try:
                        query.encode("utf-8", errors="strict")
                    except UnicodeError:
                        raise LocalWebRejected("analysis_invalid") from None
                    self._fence(token, identity)
                    if generative:
                        result = service.submit_generative(
                            identity, body["ticket"], body["query"], consent=True,
                        )
                    elif dialogue:
                        result = service.submit_dialogue(
                            identity, body['ticket'], body['query'], consent=True,
                            **({"all_reports": True} if "coverage" in body else {}),
                        )
                    elif conversation:
                        result = service.submit_conversation(
                            identity, body['ticket'], body['query'], consent=True,
                        )
                    else:
                        result = service.submit(identity, body["ticket"], body["query"])
                    self._json(202, result, fence=(token, identity, True))
                elif match := _RESULT_CANCEL.fullmatch(self.path):
                    self._body(set())
                    self._fence(token, identity)
                    cancel_fn = getattr(service, "cancel_ticket", None)
                    if not callable(cancel_fn):
                        raise LocalWebRejected("service_unavailable")
                    result = cancel_fn(identity, match[1])
                    self._json(200, result, fence=(token, identity, True))
                elif self.path == "/api/disconnect":
                    self._body(set())
                    self._fence(token, identity)
                    self.server.voice_service.revoke(identity)
                    auth.revoke(token)
                    service.revoke(identity)
                    self._json(
                        200,
                        {"status": "disconnected"},
                        cookie=f"{COOKIE_NAME}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0",
                    )
                else:
                    self._error(400, "request_invalid")
                return
            self._deadline.cancel()
            if self.path == "/api/session":
                token, identity = self._identity(csrf=False)
                self._json(
                    200,
                    auth.session_payload(token, service.current_ticket(identity)),
                    fence=(token, identity, False),
                )
            elif self.path == "/api/capabilities":
                token, identity = self._identity(csrf=True)
                self._fence(token, identity)
                modes = service.configured_modes(identity)
                voice = self.server.voice_service.config()
                self._json(
                    200,
                    {
                        "schema_version": "jarvis-local-capabilities-v1",
                        "generative": modes["generative"] is True,
                        "conversation": modes["conversation"] is True,
                        "dialogue": modes["dialogue"] is True,
                        "job_activity": self.server.job_activity_profile is not None,
                        **({"browser_missions": True} if self.server.browser_panel is not None
                           else {}),
                        "voice": bool(voice.get("asr_enabled") or voice.get("tts_enabled")),
                        "history": service.history_enabled is True,
                        "agent_profiles": service.agent_profiles_enabled is True,
                    },
                    fence=(token, identity, True),
                )
            elif match := _HISTORY_PREVIEWS.fullmatch(self.path):
                token, identity = self._identity(csrf=True)
                self._fence(token, identity)
                result = self._history_service().conversation_previews(identity, before=match[1])
                self._json(200, result, fence=(token, identity, True))
            elif match := _GROUP_RESUME.fullmatch(self.path):
                token, identity = self._identity(csrf=True)
                self._fence(token, identity)
                result = self._history_service().group_resume_plan(identity, match[1], match[2])
                self._json(200, result, fence=(token, identity, True))
            elif match := _GROUP_INTERRUPTIONS.fullmatch(self.path):
                token, identity = self._identity(csrf=True)
                self._fence(token, identity)
                if self.headers.get_all("X-Jarvis-Group-Receipts") != ["1"]:
                    self._error(400, "request_invalid")
                    return
                result = self._history_service().group_interruptions(
                    identity, match[1], before=match[2],
                )
                self._json(200, result, fence=(token, identity, True))
            elif match := _GROUP_CHAT.fullmatch(self.path):
                token, identity = self._identity(csrf=True)
                self._fence(token, identity)
                options = ({"include_interruptions": True}
                           if self.headers.get_all("X-Jarvis-Group-Receipts") == ["1"] else {})
                result = self._history_service().group_chat(identity, match[1], before=match[2],
                                                            **options)
                # Older v1 readers reject additional message keys. Negotiate
                # display hints only; admission remains independent of this GET.
                if self.headers.get("X-Jarvis-Review-Return") != "1":
                    hints = ("return_to_agent_id", "handoff_closed")
                    result = {**result, "messages": [
                        {k: v for k, v in row.items() if k not in hints}
                        for row in result["messages"]
                    ]}
                self._json(200, result, fence=(token, identity, True))
            elif (match := _GROUP_RUN.fullmatch(self.path)) and match[2] is None:
                token, identity = self._identity(csrf=True)
                self._fence(token, identity)
                result = self._history_service().group_run(identity, match[1])
                self._json(200, result, fence=(token, identity, True))
            elif self.path in {"/api/agents", "/api/agent-context"}:
                token, identity = self._identity(csrf=True)
                self._fence(token, identity)
                host = self._history_service()
                if self.path == "/api/agent-context":
                    result = host.agent_context(identity)
                elif self.headers.get("X-Jarvis-Agent-Info") == "1":
                    result = host.agent_profiles(identity, include_destinations=True)
                else:
                    result = host.agent_profiles(identity)
                self._json(200, result, fence=(token, identity, True))
            elif match := _HISTORY_LIST.fullmatch(self.path):
                token, identity = self._identity(csrf=True)
                self._fence(token, identity)
                result = self._history_service().conversation_list(identity, before=match[1])
                self._json(200, result, fence=(token, identity, True))
            elif match := _HISTORY_TURNS.fullmatch(self.path):
                token, identity = self._identity(csrf=True)
                self._fence(token, identity)
                result = self._history_service().conversation_turns(
                    identity, match[1], before=match[2],
                )
                self._json(200, result, fence=(token, identity, True))
            elif self.path == "/api/voice/config":
                token, identity = self._identity(csrf=True)
                self._json(200, self.server.voice_service.config(), fence=(token, identity, True))
            elif self.path.startswith(("/api/voice/jobs/", "/api/voice/audio/")):
                from .voice_service import JOB_PATTERN

                token, identity = self._identity(csrf=True)
                self._fence(token, identity)
                job_id = self.path.split("/", 4)[-1]
                if not JOB_PATTERN.fullmatch(job_id):
                    raise LocalWebRejected("voice_ticket_refused")
                if self.path.startswith("/api/voice/audio/"):
                    audio = self.server.voice_service.audio(identity, job_id)
                    self._fence(token, identity)
                    self._reply(200, audio, "audio/wav")
                else:
                    result = self.server.voice_service.get(identity, job_id)
                    self._json(200, result, fence=(token, identity, True))
            elif match := _RESULT_EVENTS.fullmatch(self.path):
                token, identity = self._identity(csrf=True)
                self._stream_result_events(token, identity, match[1])
                return
            elif self.path.startswith("/api/results/"):
                ticket = self.path.removeprefix("/api/results/")
                if not TICKET_PATTERN.fullmatch(ticket):
                    raise LocalWebRejected("analysis_ticket_refused")
                token, identity = self._identity(csrf=True)
                result = service.get_result(identity, ticket)
                self._json(200, result, fence=(token, identity, True))
            elif self.path == "/api/browser-missions":
                token, identity = self._identity(csrf=True)
                self._browser_missions(token, identity)
            elif self.path == "/api/job-activity":
                token, identity = self._identity(csrf=True)
                profile = self.server.job_activity_profile
                if profile is None:
                    raise LocalWebRejected("job_activity_disabled")
                from .job_activity_profile import JobActivityUnavailable

                self._fence(token, identity)
                try:
                    activity = profile.read()
                except JobActivityUnavailable:
                    raise LocalWebRejected("job_activity_unavailable") from None
                # A paired browser can view only the host-selected summary.
                # Ledger scope is not the browser principal or a Core grant.
                self._json(200, {
                    "schema_version": "jarvis-local-job-activity-v1",
                    "session_ref": identity.session_ref,
                    "activity": activity,
                }, fence=(token, identity, True))
            elif self.path in ASSETS:
                filename, content_type = ASSETS[self.path]
                asset = ASSET_ROOT / filename
                if (
                    asset.is_symlink()
                    or asset.resolve().parent != ASSET_ROOT
                    or not asset.is_file()
                ):
                    self._error(503, "asset_unavailable")
                else:
                    content = asset.read_bytes()
                    if (filename == "live-index.html"
                            and getattr(service, "history_enabled", False) is True):
                        marker = b'data-history-enabled="false"'
                        if content.count(marker) != 1:
                            self._error(503, "asset_unavailable")
                            return
                        content = content.replace(marker, b'data-history-enabled="true"', 1)
                    if (filename == "live-index.html"
                            and getattr(service, "agent_profiles_enabled", False) is True):
                        marker = b'data-agent-profiles-enabled="false"'
                        if content.count(marker) != 1:
                            self._error(503, "asset_unavailable")
                            return
                        content = content.replace(marker, b'data-agent-profiles-enabled="true"', 1)
                        marker = b'data-group-send-receipts="false"'
                        if content.count(marker) != 1:
                            self._error(503, "asset_unavailable")
                            return
                        content = content.replace(marker, b'data-group-send-receipts="true"', 1)
                    if (filename == "live-index.html"
                            and getattr(service, "adaptive_dialogue_enabled", False) is True):
                        marker = b'data-adaptive-dialogue="false"'
                        if content.count(marker) != 1:
                            self._error(503, "asset_unavailable")
                            return
                        content = content.replace(marker, b'data-adaptive-dialogue="true"', 1)
                        if getattr(service, "adaptive_agents_enabled", False) is True:
                            marker = b'data-adaptive-agents="false"'
                            if content.count(marker) != 1:
                                self._error(503, "asset_unavailable")
                                return
                            content = content.replace(marker, b'data-adaptive-agents="true"', 1)
                            if getattr(service, "adaptive_groups_enabled", False) is True:
                                marker = b'data-adaptive-groups="false"'
                                if content.count(marker) != 1:
                                    self._error(503, "asset_unavailable")
                                    return
                                content = content.replace(marker, b'data-adaptive-groups="true"', 1)
                    if (filename == "live-index.html"
                            and getattr(service, "native_accounts_enabled", False) is True):
                        marker = b'data-native-accounts="false"'
                        if content.count(marker) != 1:
                            self._error(503, "asset_unavailable")
                            return
                        content = content.replace(marker, b'data-native-accounts="true"', 1)
                    if (filename == "live-index.html"
                            and getattr(service, "local_dialogue_enabled", False) is True):
                        marker = b'data-local-dialogue="false"'
                        if content.count(marker) != 1:
                            self._error(503, "asset_unavailable")
                            return
                        content = content.replace(marker, b'data-local-dialogue="true"', 1)
                        if getattr(service, "studio_dialogue_enabled", False) is True:
                            marker = b'data-studio-dialogue="false"'
                            if content.count(marker) != 1:
                                self._error(503, "asset_unavailable")
                                return
                            content = content.replace(marker, b'data-studio-dialogue="true"', 1)
                    self._reply(200, content, content_type, head=head)
            else:
                self._error(400, "request_invalid")
        except LocalWebRejected as error:
            code = (
                error.code
                if error.code in _ERROR_STATUS
                or error.code
                in {"request_invalid", "request_too_large", "origin_refused", "client_refused"}
                else "service_unavailable"
            )
            status = _ERROR_STATUS.get(
                code,
                {
                    "request_too_large": 413,
                    "origin_refused": 403,
                    "client_refused": 403,
                    "request_invalid": 400,
                }.get(code, 503),
            )
            self._error(status, code)
        except Exception:
            self._error(503, "service_unavailable")

    def do_GET(self) -> None:
        self._handle()

    def do_HEAD(self) -> None:
        self._handle(head=True)

    def do_POST(self) -> None:
        self._handle(post=True)

    def _reject(self) -> None:
        self._error(400, "request_invalid")

    do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_TRACE = do_CONNECT = _reject


def create_server(
    service: object, port: int = 0, *, auth: LocalAuth | None = None,
    job_activity_profile=None,
    voice_profile=None, voice_service=None, browser_panel=None,
) -> LocalWebServer:
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("invalid_port")
    return LocalWebServer(service, port, auth if auth is not None else LocalAuth(),
                          job_activity_profile, voice_profile, voice_service, browser_panel)

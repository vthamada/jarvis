"""Default-off model proposal port; Codex never executes a JARVIS tool here.

Each call carries the Core's complete bounded context in one user message. The
transport owns an isolated process, not canonical memory, authorization or final
synthesis. Output is returned verbatim for the existing Core parser, not repaired.
"""

from __future__ import annotations

import json
from threading import Event
from time import monotonic

from inference_service.chat_completions_provider import (
    _bound_request,
    _constant,
    _float,
    _number,
    _object,
    _request_state,
)
from inference_service.codex_app_server_transport import (
    CODEX_APP_SERVER_ERROR_CODES,
    CodexAppServerTransport,
    CodexAppServerTransportError,
)
from inference_service.progress_schema import progress_response_format
from shared.model_inference import InferenceRequest, InferenceResult

_PROVIDER_ID = "codex_app_server_experiment"
_RESULT_FIELDS = {"model", "status", "text", "input_tokens", "output_tokens"}
_RESPONSE_LIMIT_BYTES = 512_000


def _encoded(value):
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8", "strict")


class _Failure(Exception):
    def __init__(self, code, status="failed"):
        self.code, self.status = code, status
        super().__init__(code)


class CodexAppServerInferenceProvider:
    """One configured model and one transport invocation per Core inference.

    No constructor I/O, session refresh, login, tool callback, model switch,
    fallback, retry or cross-request provider conversation is introduced.
    ``live`` requires the exact reviewed transport class and its own live checks;
    an injected callable cannot promote itself by exposing an evidence property.
    """

    provider_id = _PROVIDER_ID

    def __init__(
        self, transport, *, model, authorized=False, clock=monotonic, bound_tool_progress=False
    ):
        if (
            type(model) is not str
            or not 1 <= len(model) <= 160
            or any(not 33 <= ord(char) <= 126 for char in model)
            or not callable(transport)
            or not callable(clock)
            or type(authorized) is not bool
            or type(bound_tool_progress) is not bool
        ):
            raise ValueError("invalid_codex_app_server_options")
        self._transport, self._model = transport, model
        self._authorized, self._clock = authorized, clock
        self._bound_tool_progress = bound_tool_progress
        self._initial = (transport, model, authorized, clock, bound_tool_progress)

    def __repr__(self):
        return "CodexAppServerInferenceProvider(authority='none', lazy=True)"

    @property
    def evidence_mode(self):
        try:
            self._fence(self._initial)
            transport = self._transport
            if type(transport) is CodexAppServerTransport and transport.evidence_mode == "live":
                return "live"
        except Exception:
            pass
        return "injected_transport"

    def _fence(self, initial):
        transport, model, authorized, clock, progress = initial
        if (
            self._initial is not initial
            or self._transport is not transport
            or self._clock is not clock
            or type(self._model) is not str
            or self._model != model
            or type(self._authorized) is not bool
            or self._authorized != authorized
            or type(self._bound_tool_progress) is not bool
            or self._bound_tool_progress != progress
            or self.provider_id != _PROVIDER_ID
        ):
            raise _Failure("codex_unsafe_config")

    def infer(self, request: InferenceRequest, *, cancellation: Event | None = None):
        bound, original = _bound_request(request)
        initial = self._initial
        transport, model, authorized, clock, progress = initial
        evidence = "injected_transport"
        values = {"request_id": bound.request_id, "model": bound.model, "provider_id": _PROVIDER_ID}
        try:
            self._fence(initial)
            if not authorized:
                raise _Failure("codex_not_authorized")
            if (
                bound.model != model
                or len(bound.messages) != 1
                or bound.messages[0].role != "user"
                or (cancellation is not None and not isinstance(cancellation, Event))
            ):
                raise _Failure("codex_invalid_request")
            token = cancellation if cancellation is not None else Event()
            payload = None
            payload_state = None
            start = clock()
            if not _number(start):
                raise _Failure("codex_unsafe_config")
            deadline, last = start + bound.timeout_seconds, start
            if not _number(deadline) or deadline <= start:
                raise _Failure("codex_unsafe_config")

            def fence():
                self._fence(initial)
                try:
                    if _request_state(request) != original:
                        raise ValueError
                    if payload_state is not None and _encoded(payload) != payload_state:
                        raise ValueError
                except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError):
                    raise _Failure("codex_invalid_request") from None

            def check():
                nonlocal last
                fence()
                if token.is_set():
                    raise _Failure("codex_cancelled", "cancelled")
                now = clock()
                fence()
                if token.is_set():
                    raise _Failure("codex_cancelled", "cancelled")
                if not _number(now) or now < last:
                    raise _Failure("codex_unsafe_config")
                last = now
                if now >= deadline:
                    raise _Failure("codex_timeout", "timed_out")
                return deadline - now

            check()
            schema = None
            messages = [{"role": "user", "content": bound.messages[0].content}]
            if progress:
                schema_messages = (
                    [{"role": "system", "content": bound.instructions}]
                    if bound.instructions
                    else []
                ) + messages
                try:
                    schema = progress_response_format(schema_messages)["json_schema"]["schema"]
                except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
                    raise _Failure("codex_invalid_request") from None
            payload = {
                "model": model,
                "instructions": bound.instructions,
                "messages": messages,
                "output_schema": schema,
                "max_output_chars": bound.max_output_chars,
            }
            payload_state = _encoded(payload)
            evidence = self.evidence_mode
            raw = transport(payload, timeout_seconds=check(), cancellation=token)
            check()
            if type(raw) is not bytes or not 1 <= len(raw) <= _RESPONSE_LIMIT_BYTES:
                raise _Failure("codex_output_limit")
            try:
                response = json.loads(
                    raw.decode("utf-8", "strict"),
                    object_pairs_hook=_object,
                    parse_constant=_constant,
                    parse_float=_float,
                )
                if (
                    type(response) is not dict
                    or set(response) != _RESULT_FIELDS
                    or type(response["model"]) is not str
                    or response["model"] != model
                    or type(response["status"]) is not str
                    or response["status"] != "completed"
                    or type(response["text"]) is not str
                    or not response["text"].strip()
                    or "\x00" in response["text"]
                ):
                    raise ValueError
                response["text"].encode("utf-8", "strict")
                if len(response["text"]) > bound.max_output_chars:
                    raise _Failure("codex_output_limit")
                for key in ("input_tokens", "output_tokens"):
                    count = response[key]
                    if count is not None and (type(count) is not int or not 0 <= count <= 10**9):
                        raise ValueError
            except _Failure:
                raise
            except (ValueError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
                raise _Failure("codex_protocol_error") from None
            current_evidence = self.evidence_mode
            check()
            if evidence == "live" and current_evidence != "live":
                raise _Failure("codex_unsafe_config")
            return InferenceResult(
                **values,
                status="completed",
                text=response["text"],
                evidence_mode=evidence,
                input_tokens=response["input_tokens"],
                output_tokens=response["output_tokens"],
            )
        except CodexAppServerTransportError as exc:
            code = exc.code
            if type(code) is not str or code not in CODEX_APP_SERVER_ERROR_CODES:
                code = "codex_transport_failed"
            status = {"codex_timeout": "timed_out", "codex_cancelled": "cancelled"}.get(
                code,
                "failed",
            )
        except _Failure as exc:
            code, status = exc.code, exc.status
        except TimeoutError:
            code, status = "codex_timeout", "timed_out"
        except Exception:
            code, status = "codex_transport_failed", "failed"
        return InferenceResult(**values, status=status, error_code=code, evidence_mode=evidence)

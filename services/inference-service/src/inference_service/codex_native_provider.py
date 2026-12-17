"""Opt-in native Codex proposal port; Core still owns tools and canonical memory."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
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
    CodexAppServerTransportError,
)
from inference_service.codex_native_app_server_transport import NativeSession
from inference_service.progress_schema import progress_response_format
from shared.model_inference import InferenceRequest, InferenceResult

_MODEL = "gpt-6.1-sol"
_PROVIDER_ID = "codex_native_app_server_experiment"
_RESULT_FIELDS = {"model", "status", "text", "input_tokens", "output_tokens"}
_PAYLOAD_FIELDS = {"model", "instructions", "messages", "output_schema", "max_output_chars"}
_REAL_NATIVE_SESSION = NativeSession
_RESPONSE_LIMIT_BYTES = 512_000


def _encoded(value):
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8", "strict")


def _transport_error(code):
    return CodexAppServerTransportError(
        code,
        {
            "codex_timeout": "timed_out",
            "codex_cancelled": "cancelled",
        }.get(code, "failed"),
    )


class NativeTransport:
    """Fresh native process/thread per proposal, persistent private CLI auth only.

    No account tokens are imported/read by this wrapper, no relay is introduced,
    and no upstream-call or expired-only-refresh guarantee is claimed. Native
    background requests and native-managed token renewal remain uncounted.
    """

    def __init__(
        self,
        *,
        executable,
        profile,
        runtime_parent,
        model_catalog,
        authorized=False,
        process_factory=None,
        expected_account_binding_sha256=None,
        native_slot="primary",
    ):
        if (
            type(authorized) is not bool
            or type(native_slot) is not str or native_slot not in ("primary", "agent")
            or (process_factory is not None and not callable(process_factory))
            or (
                expected_account_binding_sha256 is not None
                and (
                    type(expected_account_binding_sha256) is not str
                    or len(expected_account_binding_sha256) != 64
                    or any(
                        char not in "0123456789abcdef" for char in expected_account_binding_sha256
                    )
                )
            )
        ):
            raise ValueError("invalid_codex_native_transport_options")
        self._executable, self._profile = Path(executable), Path(profile)
        self._parent, self._catalog = Path(runtime_parent), Path(model_catalog)
        self._authorized, self._factory = authorized, process_factory
        self._expected_account_binding = expected_account_binding_sha256
        self._session_class = NativeSession
        self._native_slot = native_slot
        self._initial = (
            self._executable,
            self._profile,
            self._parent,
            self._catalog,
            authorized,
            process_factory,
            self._session_class,
            self._native_slot,
            expected_account_binding_sha256,
        )
        self._initial_identity = self._initial
        self.last_native_snapshot = None

    def __repr__(self):
        return "NativeTransport(authority='none', authentication='native_chatgpt', lazy=True)"

    def _fence(self):
        if (
            self._initial is not self._initial_identity
            or type(self._authorized) is not bool
            or type(self._native_slot) is not str
            or type(self._expected_account_binding) is not type(self._initial_identity[-1])
            or (
                self._executable,
                self._profile,
                self._parent,
                self._catalog,
                self._authorized,
                self._factory,
                self._session_class,
                self._native_slot,
                self._expected_account_binding,
            )
            != self._initial
        ):
            raise _transport_error("codex_unsafe_config")

    def _session(self):
        return self._session_class(
            self._executable,
            self._profile,
            self._parent,
            self._catalog,
            self._authorized,
            process_factory=self._factory,
            expected_account_binding_sha256=self._expected_account_binding,
            **({"native_slot": "agent"} if self._native_slot == "agent" else {}),
        )

    @property
    def evidence_mode(self):
        try:
            self._fence()
            if (
                self._authorized
                and self._factory is None
                and self._session_class is _REAL_NATIVE_SESSION
                and self._expected_account_binding is not None
            ):
                # NativeSession checks exact executable/catalog pins, the owned
                # explicit profile and its nonsecret marker, never auth files.
                self._session()._validate_profile()
                self._fence()
                return "live"
        except Exception:
            pass
        return "injected_transport"

    def __call__(self, payload, *, timeout_seconds, cancellation):
        self._fence()
        self.last_native_snapshot = None
        if not self._authorized:
            raise _transport_error("codex_not_authorized")
        try:
            original = _encoded(payload)
            if (
                type(payload) is not dict
                or set(payload) != _PAYLOAD_FIELDS
                or payload["model"] != _MODEL
                or type(payload["instructions"]) is not str
                or len(payload["instructions"]) > 16_000
                or type(payload["messages"]) is not list
                or len(payload["messages"]) != 1
                or type(payload["messages"][0]) is not dict
                or set(payload["messages"][0]) != {"role", "content"}
                or payload["messages"][0]["role"] != "user"
                or type(payload["messages"][0]["content"]) is not str
                or not payload["messages"][0]["content"].strip()
                or len(payload["messages"][0]["content"]) > 32_000
                or type(payload["max_output_chars"]) is not int
                or not 1 <= payload["max_output_chars"] <= 64_000
                or not (payload["output_schema"] is None or type(payload["output_schema"]) is dict)
                or type(timeout_seconds) not in {int, float}
                or not 0 < timeout_seconds <= 120
                or not isinstance(cancellation, Event)
                or any(
                    "\x00" in text
                    for text in (payload["instructions"], payload["messages"][0]["content"])
                )
            ):
                raise ValueError
        except (ValueError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
            raise _transport_error("codex_invalid_request") from None
        deadline = monotonic() + timeout_seconds

        def remaining():
            self._fence()
            if cancellation.is_set():
                raise _transport_error("codex_cancelled")
            if monotonic() >= deadline:
                raise _transport_error("codex_timeout")
            try:
                if _encoded(payload) != original:
                    raise ValueError
            except (ValueError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
                raise _transport_error("codex_invalid_request") from None
            return deadline - monotonic()

        session, raw, failure = None, None, None
        try:
            remaining()
            session = self._session()
            session.start(timeout_seconds=remaining(), cancellation=cancellation)
            remaining()
            raw = session.propose(payload, timeout_seconds=remaining(), cancellation=cancellation)
            remaining()
            if type(raw) is not bytes or not 1 <= len(raw) <= _RESPONSE_LIMIT_BYTES:
                raise _transport_error("codex_output_limit")
        except CodexAppServerTransportError as error:
            failure = (
                error.code
                if type(error.code) is str and error.code in CODEX_APP_SERVER_ERROR_CODES
                else "codex_transport_failed"
            )
        except Exception:
            failure = "codex_transport_failed"
        finally:
            if session is not None:
                try:
                    session.close()
                except Exception:
                    failure = "codex_cleanup_failed"
                try:
                    snapshot = session.snapshot()
                    self.last_native_snapshot = json.loads(_encoded(snapshot))
                    if snapshot.get("cleanup_confirmed") is not True:
                        failure = "codex_cleanup_failed"
                except Exception:
                    failure = "codex_cleanup_failed"
        if failure is not None:
            raise _transport_error(failure)
        remaining()
        snapshot = self.last_native_snapshot
        if (
            snapshot is None
            or type(snapshot.get("native_turns_started")) is not int
            or snapshot["native_turns_started"] != 1
            or snapshot.get("native_retry_observed") is not False
            or snapshot.get("native_items_observed") != []
            or (
                self._expected_account_binding is not None
                and snapshot.get("account_binding_sha256") != self._expected_account_binding
            )
        ):
            raise _transport_error("codex_unsafe_config")
        try:
            with (self._profile / ".jarvis-native-profile.json").open("rb") as stream:
                marker = stream.read(4097)
            if len(marker) > 4096 or hashlib.sha256(marker).hexdigest() != snapshot.get(
                "profile_binding_sha256"
            ):
                raise ValueError
        except (OSError, ValueError, TypeError):
            raise _transport_error("codex_unsafe_config") from None
        remaining()
        return raw


class _Failure(Exception):
    def __init__(self, code, status="failed"):
        self.code, self.status = code, status
        super().__init__(code)


class CodexNativeInferenceProvider:
    """Native CLI-managed ChatGPT route; output is data for unchanged Core checks."""

    provider_id = _PROVIDER_ID

    def __init__(
        self, transport, *, model, authorized=False, clock=monotonic, bound_tool_progress=False
    ):
        if (
            type(model) is not str
            or model != _MODEL
            or not callable(transport)
            or not callable(clock)
            or type(authorized) is not bool
            or type(bound_tool_progress) is not bool
        ):
            raise ValueError("invalid_codex_native_provider_options")
        self._transport, self._model = transport, model
        self._authorized, self._clock = authorized, clock
        self._bound_tool_progress = bound_tool_progress
        self._initial = (transport, model, authorized, clock, bound_tool_progress)
        self._initial_identity = self._initial

    def __repr__(self):
        return (
            "CodexNativeInferenceProvider(authority='none', "
            "authentication='native_chatgpt', lazy=True)"
        )

    @property
    def evidence_mode(self):
        try:
            self._fence(self._initial_identity)
            if type(self._transport) is NativeTransport and self._transport.evidence_mode == "live":
                self._fence(self._initial_identity)
                return "live"
        except Exception:
            pass
        return "injected_transport"

    def _fence(self, initial):
        transport, model, authorized, clock, progress = initial
        if (
            self._initial is not initial
            or self._initial_identity is not initial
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
        initial = self._initial_identity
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
            payload = payload_state = None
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
                except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError):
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
            messages = [{"role": "user", "content": bound.messages[0].content}]
            schema = None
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
                    or response.get("status") != "completed"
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
        except CodexAppServerTransportError as error:
            code = error.code
            if type(code) is not str or code not in CODEX_APP_SERVER_ERROR_CODES:
                code = "codex_transport_failed"
            status = {"codex_timeout": "timed_out", "codex_cancelled": "cancelled"}.get(
                code, "failed"
            )
        except _Failure as error:
            code, status = error.code, error.status
        except TimeoutError:
            code, status = "codex_timeout", "timed_out"
        except Exception:
            code, status = "codex_transport_failed", "failed"
        return InferenceResult(**values, status=status, error_code=code, evidence_mode=evidence)

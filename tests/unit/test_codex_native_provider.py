"""Native wrapper/port boundaries with synthetic sessions; no account or process."""

from __future__ import annotations

import hashlib
import json
from threading import Event

import inference_service.codex_native_provider as native
import pytest
from inference_service.codex_app_server_transport import CodexAppServerTransportError

from shared.model_inference import InferenceMessage, InferenceRequest

MODEL = "gpt-6.1-sol"
TEXT = '{"kind":"final","analysis":"Synthetic data only.","citations":[]}'


def completion(**changes):
    return json.dumps(
        {
            "model": MODEL,
            "status": "completed",
            "text": TEXT,
            "input_tokens": None,
            "output_tokens": None,
            **changes,
        }
    ).encode()


def request(**changes):
    return InferenceRequest(
        "native-fixture",
        MODEL,
        (InferenceMessage("user", "Current Core context exactly."),),
        instructions="Core instructions exactly.",
        **changes,
    )


def payload():
    return {
        "model": MODEL,
        "instructions": "Core instructions exactly.",
        "messages": [{"role": "user", "content": "Current Core context exactly."}],
        "output_schema": None,
        "max_output_chars": 32_000,
    }


class Peer:
    evidence_mode = "live"  # A fake cannot promote its own claim.

    def __init__(self, raw=None, hook=None):
        self.raw = completion() if raw is None else raw
        self.hook, self.calls = hook, []

    def __call__(self, value, **options):
        self.calls.append((value, options))
        if self.hook:
            self.hook(value)
        return self.raw


def test_provider_constructor_inert_default_off_and_distinct_native_identity():
    peer = Peer()
    port = native.CodexNativeInferenceProvider(peer, model=MODEL)
    assert peer.calls == []
    result = port.infer(request())
    assert result.provider_id == "codex_native_app_server_experiment"
    assert result.error_code == "codex_not_authorized" and result.text == ""
    assert peer.calls == [] and result.evidence_mode == "injected_transport"


def test_provider_preserves_request_and_candidate_without_repair_or_hidden_history():
    peer = Peer(completion(input_tokens=10, output_tokens=3))
    port = native.CodexNativeInferenceProvider(peer, model=MODEL, authorized=True)
    result = port.infer(request())
    assert result.status == "completed" and result.text == TEXT
    assert result.provider_id == "codex_native_app_server_experiment"
    assert result.evidence_mode == "injected_transport"
    assert (result.input_tokens, result.output_tokens) == (10, 3)
    assert len(peer.calls) == 1 and peer.calls[0][0] == payload()
    assert 0 < peer.calls[0][1]["timeout_seconds"] <= 30
    assert "Current Core" not in repr(port) and "Current Core" not in repr(result)


@pytest.mark.parametrize(
    "changes",
    [
        {"model": "other-model"},
        {"status": "failed", "text": "partial"},
        {"text": ""},
        {"text": "x\x00y"},
        {"input_tokens": True},
        {"output_tokens": -1},
        {"output_tokens": 10**9 + 1},
        {"unknown": "value"},
    ],
)
def test_provider_invalid_envelopes_never_publish_or_retry(changes):
    peer = Peer(completion(**changes))
    result = native.CodexNativeInferenceProvider(peer, model=MODEL, authorized=True).infer(
        request()
    )
    assert result.status == "failed" and result.error_code == "codex_protocol_error"
    assert result.text == "" and len(peer.calls) == 1


@pytest.mark.parametrize("raw", [b"invalid", b"NaN", b"{}", b"\xff", b'{"model":"a","model":"b"}'])
def test_provider_invalid_json_is_text_free(raw):
    result = native.CodexNativeInferenceProvider(Peer(raw), model=MODEL, authorized=True).infer(
        request()
    )
    assert result.error_code == "codex_protocol_error" and result.text == ""


def test_provider_cancellation_and_mutation_fences():
    cancel = Event()
    peer = Peer(hook=lambda _value: cancel.set())
    result = native.CodexNativeInferenceProvider(peer, model=MODEL, authorized=True).infer(
        request(),
        cancellation=cancel,
    )
    assert result.status == "cancelled" and result.text == "" and len(peer.calls) == 1
    peer = Peer(hook=lambda value: value.update(output_schema={"type": "string"}))
    result = native.CodexNativeInferenceProvider(peer, model=MODEL, authorized=True).infer(
        request()
    )
    assert result.error_code == "codex_invalid_request" and result.text == ""


def test_provider_snapshot_replacement_is_rejected():
    peer = Peer()
    port = native.CodexNativeInferenceProvider(peer, model=MODEL, authorized=True)
    peer.hook = lambda _value: setattr(port, "_initial", tuple(list(port._initial)))
    result = port.infer(request())
    assert result.error_code == "codex_unsafe_config" and result.text == ""


def test_provider_progress_schema_remains_opt_in_and_context_bound():
    peer = Peer()
    port = native.CodexNativeInferenceProvider(
        peer, model=MODEL, authorized=True, bound_tool_progress=True
    )
    result = port.infer(request())
    assert result.error_code == "codex_invalid_request" and not peer.calls


@pytest.fixture
def wrapper(tmp_path, monkeypatch):
    profile = tmp_path / "profile"
    profile.mkdir()
    marker = profile / ".jarvis-native-profile.json"
    marker.write_bytes(b"nonsecret-test-marker")
    expected_hash = hashlib.sha256(marker.read_bytes()).hexdigest()

    class Session:
        instances = []
        effect = None
        close_effect = None
        startup_error = False
        close_error = False
        native_items = []
        retry_observed = False

        def __init__(self, *_args, **_options):
            self.started, self.closed, self.turns = False, False, 0
            self.calls = []
            self.instances.append(self)

        def start(self, **options):
            self.started = True
            self.calls.append(("start", options))
            if self.startup_error:
                raise CodexAppServerTransportError("codex_not_authorized")
            return self

        def propose(self, value, **options):
            self.turns += 1
            self.calls.append(("propose", options))
            if type(self).effect is not None:
                type(self).effect(value)
            return completion()

        def close(self):
            self.closed = True
            if type(self).close_effect is not None:
                type(self).close_effect()
            if self.close_error:
                raise RuntimeError("private-native-cleanup-error")

        def snapshot(self):
            return {
                "state": "closed",
                "cleanup_confirmed": not self.close_error,
                "native_turns_started": self.turns,
                "native_retry_observed": self.retry_observed,
                "native_items_observed": self.native_items,
                "profile_binding_sha256": expected_hash,
                "upstream_requests": "unknown",
            }

    monkeypatch.setattr(native, "NativeSession", Session)
    port = native.NativeTransport(
        executable=tmp_path / "not-an-executable",
        profile=profile,
        runtime_parent=tmp_path / "runtime",
        model_catalog=tmp_path / "catalog",
        authorized=True,
    )
    return port, Session, marker


def test_wrapper_constructor_inert_and_each_call_has_fresh_session(wrapper):
    port, Session, marker = wrapper
    assert Session.instances == [] and port.last_native_snapshot is None
    assert port.evidence_mode == "injected_transport"
    for _ in range(2):
        assert json.loads(port(payload(), timeout_seconds=30, cancellation=Event()))["text"] == TEXT
    assert len(Session.instances) == 2
    assert all(item.started and item.closed and item.turns == 1 for item in Session.instances)
    assert marker.read_bytes() == b"nonsecret-test-marker"
    assert port.last_native_snapshot["cleanup_confirmed"] is True
    assert port.last_native_snapshot["upstream_requests"] == "unknown"


def test_wrapper_default_off_never_constructs_native_session(wrapper):
    original, Session, _ = wrapper
    port = native.NativeTransport(
        executable=original._executable,
        profile=original._profile,
        runtime_parent=original._parent,
        model_catalog=original._catalog,
    )
    with pytest.raises(CodexAppServerTransportError) as error:
        port(payload(), timeout_seconds=30, cancellation=Event())
    assert error.value.code == "codex_not_authorized" and not Session.instances


def test_wrapper_cancel_before_start_never_constructs_session(wrapper):
    port, Session, _ = wrapper
    cancel = Event()
    cancel.set()
    with pytest.raises(CodexAppServerTransportError) as error:
        port(payload(), timeout_seconds=30, cancellation=cancel)
    assert error.value.code == "codex_cancelled" and not Session.instances


def test_wrapper_cleanup_failure_is_not_silenced_and_snapshot_is_saved(wrapper):
    port, Session, _ = wrapper
    Session.close_error = True
    with pytest.raises(CodexAppServerTransportError) as error:
        port(payload(), timeout_seconds=30, cancellation=Event())
    assert error.value.code == "codex_cleanup_failed"
    assert port.last_native_snapshot["cleanup_confirmed"] is False
    assert "private-native" not in repr(error.value)


def test_wrapper_start_failure_still_cleans_its_owned_session(wrapper):
    port, Session, _ = wrapper
    Session.startup_error = True
    with pytest.raises(CodexAppServerTransportError) as error:
        port(payload(), timeout_seconds=30, cancellation=Event())
    assert error.value.code == "codex_not_authorized"
    assert len(Session.instances) == 1 and Session.instances[0].closed
    assert port.last_native_snapshot["native_turns_started"] == 0


@pytest.mark.parametrize(
    "attribute,value", [("native_items", ["unsupported_item"]), ("retry_observed", True)]
)
def test_wrapper_never_accepts_candidate_after_observed_native_activity(wrapper, attribute, value):
    port, Session, _ = wrapper
    setattr(Session, attribute, value)
    with pytest.raises(CodexAppServerTransportError) as error:
        port(payload(), timeout_seconds=30, cancellation=Event())
    assert error.value.code == "codex_unsafe_config" and Session.instances[0].closed


def test_wrapper_detects_late_marker_change_without_reading_credentials(wrapper):
    port, Session, marker = wrapper
    Session.close_effect = lambda: marker.write_bytes(b"changed-marker")
    with pytest.raises(CodexAppServerTransportError) as error:
        port(payload(), timeout_seconds=30, cancellation=Event())
    assert error.value.code == "codex_unsafe_config" and Session.instances[0].closed


def test_wrapper_total_deadline_includes_cleanup(wrapper, monkeypatch):
    port, Session, _ = wrapper

    class Clock:
        now = 0

        def __call__(self):
            return self.now

    clock = Clock()
    monkeypatch.setattr(native, "monotonic", clock)
    Session.close_effect = lambda: setattr(clock, "now", 31)
    with pytest.raises(CodexAppServerTransportError) as error:
        port(payload(), timeout_seconds=30, cancellation=Event())
    assert error.value.code == "codex_timeout" and Session.instances[0].closed


def test_wrapper_payload_mutation_cleans_session_before_failure(wrapper):
    port, Session, _ = wrapper
    Session.effect = lambda value: value["messages"][0].update(content="replaced")
    with pytest.raises(CodexAppServerTransportError) as error:
        port(payload(), timeout_seconds=30, cancellation=Event())
    assert error.value.code == "codex_invalid_request" and Session.instances[0].closed

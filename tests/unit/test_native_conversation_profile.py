"""Host-only native composition fixtures; no Codex, account, model or network.

Prepared in ART for Root to apply as tests/unit/test_native_conversation_profile.py.
The author did not execute these tests. Path content is synthetic and temporary.
"""

import json
from dataclasses import replace
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest
from operational_service.adapters.local_report_reader import LocalReportReadError
from orchestrator_service.model_tool_loop import ModelToolLoopConfig

from apps.jarvis_api import native_conversation_profile as MODULE
from shared.model_inference import InferenceMessage, InferenceRequest, InferenceResult

MODEL = "gpt-6.1-sol"
PROVIDER = "codex_native_app_server_experiment"
SCHEMA = "jarvis-native-conversation-profile-v1"


def options(tmp_path, **changes):
    values = {
        "authorized": True,
        "model": MODEL,
        "executable": tmp_path / "not-real-codex.exe",
        "profile_dir": tmp_path / "synthetic-native-profile",
        "runtime_parent": tmp_path / "synthetic-runtimes",
        "model_catalog": tmp_path / "synthetic-catalog.json",
        "account_binding_sha256": "a" * 64,
        "reports": {
            "documentation": tmp_path / "documentation.txt",
            "observability": tmp_path / "observability.txt",
        },
        "timeout_seconds": 5,
        "max_application_turns": 4,
        "include_canonical_history": True,
        "acknowledge_upstream_egress": True,
        "acknowledge_native_internal_requests": True,
    }
    values.update(changes)
    return values


def request(**changes):
    values = {
        "request_id": "native-web-fixture-request",
        "model": MODEL,
        "messages": (InferenceMessage("user", "synthetic private request, not real data"),),
        "timeout_seconds": 5,
        "max_output_chars": 128,
    }
    values.update(changes)
    return InferenceRequest(**values)


class Backend:
    provider_id = PROVIDER
    evidence_mode = "injected_transport"

    def __init__(self, hook=None):
        self.calls, self.hook = [], hook

    def infer(self, value, *, cancellation=None):
        self.calls.append((replace(value), cancellation))
        result = InferenceResult(
            value.request_id,
            value.model,
            PROVIDER,
            "completed",
            text="synthetic completed answer",
            evidence_mode="injected_transport",
        )
        return self.hook(value, cancellation, result) if self.hook is not None else result


def composed(tmp_path, *, backend=None, factory_hook=None, **changes):
    peer, factories = backend if backend is not None else Backend(), []

    def factory():
        factories.append(True)
        if factory_hook is not None:
            factory_hook()
        return peer

    profile = MODULE.NativeConversationProfile(**options(tmp_path, port_factory=factory, **changes))
    return profile, peer, factories


def refused(result):
    assert type(result) is InferenceResult
    assert result.status != "completed" and result.text == "" and result.error_code
    assert result.provider_id == PROVIDER
    assert result.evidence_mode == "injected_transport"


def test_constructor_and_config_for_are_inert_including_factory(tmp_path, monkeypatch):
    calls = []

    def forbidden(*_args, **_kwargs):
        pytest.fail("native composition performed IO or called a factory before inference")

    # Modules above are already imported; these guards target profile/report IO,
    # not Python's own module importer. No runtime or installed CLI is invoked.
    for name in ("open", "stat", "lstat", "exists", "read_text", "read_bytes", "mkdir"):
        monkeypatch.setattr(Path, name, forbidden)
    profile = MODULE.NativeConversationProfile(
        **options(tmp_path, port_factory=lambda: calls.append(True))
    )
    config = profile.config_for(Event())
    assert type(config) is ModelToolLoopConfig and calls == []
    assert profile.application_turns_reserved == 0
    assert profile.evidence_mode == config.expected_evidence_mode == "injected_transport"
    assert config.expected_provider_id == config.port.provider_id == PROVIDER
    assert config.model == MODEL and config.include_canonical_history is True
    assert config.grounded_recall is True
    assert str(tmp_path) not in repr(profile) and "a" * 64 not in repr(profile)


def test_default_composition_does_not_construct_transport_until_eligible_infer(
    tmp_path, monkeypatch
):
    from inference_service import codex_native_provider

    calls = []

    def forbidden(**_options):
        calls.append(True)
        pytest.fail("native transport constructed without a provider invocation")

    monkeypatch.setattr(codex_native_provider, "NativeTransport", forbidden)
    profile = MODULE.NativeConversationProfile(**options(tmp_path))
    profile.config_for(Event())
    assert not calls and profile.application_turns_reserved == 0


@pytest.mark.parametrize(
    "field,value",
    [
        ("authorized", False),
        ("authorized", 1),
        ("model", "other-model"),
        ("account_binding_sha256", "A" * 64),
        ("account_binding_sha256", "a" * 63),
        ("executable", Path("relative")),
        ("profile_dir", "C:/not-a-Path"),
        ("timeout_seconds", True),
        ("timeout_seconds", 0),
        ("timeout_seconds", 110.01),
        ("timeout_seconds", float("nan")),
        ("timeout_seconds", float("inf")),
        ("max_application_turns", True),
        ("max_application_turns", 0),
        ("max_application_turns", 65),
        ("include_canonical_history", 1),
        ("acknowledge_upstream_egress", False),
        ("acknowledge_native_internal_requests", False),
        ("port_factory", object()),
    ],
)
def test_invalid_host_options_refused_without_factory(tmp_path, field, value):
    values = options(tmp_path, port_factory=lambda: pytest.fail("unexpected factory"))
    values[field] = value
    with pytest.raises(ValueError):
        MODULE.NativeConversationProfile(**values)


@pytest.mark.parametrize("count", [1, 2, 3])
def test_tool_call_bound_matches_exact_host_report_allowlist(tmp_path, count):
    reports = {f"report-{index}": tmp_path / f"report-{index}.txt" for index in range(count)}
    profile, _, factories = composed(tmp_path, reports=reports)
    config = profile.config_for(Event())
    assert config.max_tool_calls == count
    assert tuple(config.reader.resource_ids) == tuple(sorted(reports))
    assert not factories


def test_shared_finite_budget_last_call_delivered_exhaustion_cannot_infer(tmp_path):
    profile, peer, factories = composed(tmp_path, max_application_turns=2)
    first = profile.config_for(Event()).port
    second = profile.config_for(Event()).port
    assert first.infer(request()).status == "completed"  # consumer None is valid
    assert second.infer(request(request_id="native-fixture-final-permit")).status == "completed"
    assert profile.application_turns_reserved == 2
    for port in (first, second, first):
        refused(port.infer(request()))
    assert profile.application_turns_reserved == 2
    assert len(peer.calls) == 2 and factories == [True]
    with pytest.raises(ValueError):
        profile.config_for(Event())


def test_first_factory_failure_is_counted_and_stops_without_retry_or_private_error(tmp_path):
    def fail_factory():
        raise RuntimeError("synthetic-private-factory-error")

    profile, peer, factories = composed(tmp_path, factory_hook=fail_factory)
    port = profile.config_for(Event()).port
    result = port.infer(request())
    refused(result)
    assert "synthetic-private" not in repr(result) and not peer.calls
    refused(port.infer(request()))
    assert profile.application_turns_reserved == 1 and factories == [True]


@pytest.mark.parametrize(
    "field,value",
    [
        ("provider_id", "responses_plan"),
        ("evidence_mode", "live"),
        ("infer", None),
    ],
)
def test_invalid_provider_metadata_burns_attempt_but_never_calls_infer(tmp_path, field, value):
    peer = Backend()
    setattr(peer, field, value)
    profile, _, factories = composed(tmp_path, backend=peer)
    port = profile.config_for(Event()).port
    refused(port.infer(request()))
    refused(port.infer(request()))
    assert profile.application_turns_reserved == 1 and factories == [True] and not peer.calls


@pytest.mark.parametrize(
    "field,value",
    [
        ("request_id", "another-request"),
        ("model", "another-model"),
        ("provider_id", "responses_plan"),
        ("evidence_mode", "live"),
        ("text", "x" * 129),
    ],
)
def test_invalid_result_binding_or_request_output_limit_is_content_free(tmp_path, field, value):
    peer = Backend(lambda _req, _token, result: replace(result, **{field: value}))
    profile, _, factories = composed(tmp_path, backend=peer)
    port = profile.config_for(Event()).port
    refused(port.infer(request()))
    refused(port.infer(request()))
    assert profile.application_turns_reserved == 1 and len(peer.calls) == 1
    assert factories == [True]


@pytest.mark.parametrize("field,value", [("status", "not-a-status"), ("input_tokens", -1)])
def test_mutated_result_revalidated_before_return(tmp_path, field, value):
    def forge(_req, _token, result):
        object.__setattr__(result, field, value)
        return result

    peer = Backend(forge)
    profile, _, _ = composed(tmp_path, backend=peer)
    refused(profile.config_for(Event()).port.infer(request()))
    assert profile.application_turns_reserved == 1 and len(peer.calls) == 1


def test_wrong_request_model_burns_one_attempt_before_factory_and_stops(tmp_path):
    profile, peer, factories = composed(tmp_path)
    port = profile.config_for(Event()).port
    refused(port.infer(request(model="not-the-authorized-model")))
    refused(port.infer(request()))
    assert profile.application_turns_reserved == 1 and not factories and not peer.calls


@pytest.mark.parametrize(
    "field,value",
    [
        ("provider_id", "responses_plan"),
        ("evidence_mode", "live"),
    ],
)
def test_provider_metadata_drift_during_inference_is_not_accepted(tmp_path, field, value):
    peer = Backend()

    def drift(_req, _token, result):
        setattr(peer, field, value)
        return result

    peer.hook = drift
    profile, _, _ = composed(tmp_path, backend=peer)
    refused(profile.config_for(Event()).port.infer(request()))
    assert profile.application_turns_reserved == 1 and len(peer.calls) == 1


def test_noncompleted_provider_result_stops_all_ports_without_retry(tmp_path):
    def fail(value, _token, _result):
        return InferenceResult(
            value.request_id,
            MODEL,
            PROVIDER,
            "timed_out",
            error_code="codex_timeout",
            evidence_mode="injected_transport",
        )

    peer = Backend(fail)
    profile, _, _ = composed(tmp_path, backend=peer)
    port = profile.config_for(Event()).port
    assert port.infer(request()).status == "timed_out"
    refused(port.infer(request()))
    assert profile.application_turns_reserved == 1 and len(peer.calls) == 1


@pytest.mark.parametrize("which", ["service", "consumer"])
@pytest.mark.parametrize("stage", ["before", "factory", "inference"])
def test_cancellation_at_each_boundary_discards_output_and_stops(tmp_path, which, stage):
    service, consumer = Event(), Event()
    selected = service if which == "service" else consumer
    peer = Backend()

    def factory_hook():
        if stage == "factory":
            selected.set()

    def infer_hook(_req, token, result):
        selected.set()
        assert isinstance(token, Event) and token.is_set()
        return result

    if stage == "before":
        selected.set()
    if stage == "inference":
        peer.hook = infer_hook
    profile, _, factories = composed(tmp_path, backend=peer, factory_hook=factory_hook)
    port = profile.config_for(service).port
    refused(port.infer(request(), cancellation=consumer))
    refused(port.infer(request(), cancellation=Event()))
    assert profile.application_turns_reserved == 1
    assert len(factories) == (0 if stage == "before" else 1)
    assert len(peer.calls) == (1 if stage == "inference" else 0)


def test_service_cancel_before_default_infer_never_constructs_real_native_transport(
    tmp_path, monkeypatch
):
    from inference_service import codex_native_provider

    calls = []

    def forbidden(**_options):
        calls.append(True)
        pytest.fail("cancelled request constructed a native transport")

    monkeypatch.setattr(codex_native_provider, "NativeTransport", forbidden)
    profile = MODULE.NativeConversationProfile(**options(tmp_path))
    service = Event()
    port = profile.config_for(service).port
    service.set()
    result = port.infer(request())
    assert result.status != "completed" and not result.text and not calls
    assert profile.application_turns_reserved == 1


@pytest.mark.parametrize("host_budget,request_budget", [(5, 30), (5, 2)])
def test_factory_elapsed_time_and_host_ceiling_bound_forwarded_request(
    tmp_path, monkeypatch, host_budget, request_budget
):
    current = [0.0]
    monkeypatch.setattr(MODULE, "time", SimpleNamespace(monotonic=lambda: current[0]))
    effective = min(host_budget, request_budget)
    profile, peer, _ = composed(
        tmp_path,
        timeout_seconds=host_budget,
        factory_hook=lambda: current.__setitem__(0, effective / 2),
    )
    result = profile.config_for(Event()).port.infer(request(timeout_seconds=request_budget))
    assert result.status == "completed"
    assert peer.calls[0][0].timeout_seconds == pytest.approx(effective / 2)
    assert profile.application_turns_reserved == 1


@pytest.mark.parametrize("stage", ["factory", "inference"])
def test_total_host_deadline_discards_late_output_without_retry(tmp_path, monkeypatch, stage):
    current = [0.0]
    monkeypatch.setattr(MODULE, "time", SimpleNamespace(monotonic=lambda: current[0]))
    peer = Backend()

    def factory_hook():
        if stage == "factory":
            current[0] = 5

    def infer_hook(_req, _token, result):
        current[0] = 5
        return result

    if stage == "inference":
        peer.hook = infer_hook
    profile, _, factories = composed(tmp_path, backend=peer, factory_hook=factory_hook)
    port = profile.config_for(Event()).port
    refused(port.infer(request(timeout_seconds=30)))
    refused(port.infer(request()))
    assert profile.application_turns_reserved == 1 and factories == [True]
    assert len(peer.calls) == (1 if stage == "inference" else 0)


@pytest.mark.parametrize("stage", ["before", "factory", "inference"])
def test_host_configuration_drift_stops_without_publishing(tmp_path, stage):
    peer = Backend()

    def mutate():
        profile.timeout_seconds = 6

    def factory_hook():
        if stage == "factory":
            mutate()

    def infer_hook(_req, _token, result):
        mutate()
        return result

    if stage == "inference":
        peer.hook = infer_hook
    profile, _, factories = composed(tmp_path, backend=peer, factory_hook=factory_hook)
    port = profile.config_for(Event()).port
    if stage == "before":
        mutate()
    refused(port.infer(request()))
    assert len(factories) == (0 if stage == "before" else 1)
    assert len(peer.calls) == (1 if stage == "inference" else 0)
    with pytest.raises(ValueError):
        profile.config_for(Event())


def test_reports_copied_and_fresh_reader_pins_allow_new_interaction_only(tmp_path):
    path = tmp_path / "report.txt"
    path.write_text("synthetic first revision", encoding="utf-8")
    reports = {"documentation": path}
    profile, peer, factories = composed(tmp_path, reports=reports)
    first = profile.config_for(Event())
    assert first.reader.read("documentation") == "synthetic first revision"
    reports["documentation"] = tmp_path / "unselected-report.txt"
    reports["unselected"] = tmp_path / "extra.txt"
    path.write_text("synthetic different second revision", encoding="utf-8")
    with pytest.raises(LocalReportReadError) as error:
        first.reader.read("documentation")
    assert error.value.code == "report_drift"
    second = profile.config_for(Event())
    assert first.reader is not second.reader
    assert second.reader.read("documentation") == "synthetic different second revision"
    assert second.reader.resource_ids == ("documentation",)
    assert profile.resource_ids == ("documentation",)
    assert not factories and not peer.calls and profile.application_turns_reserved == 0


def document(tmp_path):
    data = options(tmp_path)
    data.pop("authorized")
    for field in ("executable", "profile_dir", "runtime_parent", "model_catalog"):
        data[field] = str(data[field])
    data["reports"] = {key: str(value) for key, value in data["reports"].items()}
    return {"schema_version": SCHEMA, **data}


def write_document(tmp_path, data=None):
    path = tmp_path / "synthetic-native-profile-config.json"
    path.write_text(json.dumps(document(tmp_path) if data is None else data), encoding="utf-8")
    return path


def test_loader_explicit_nonsecret_private_config_is_lazy(tmp_path):
    profile = MODULE.load_native_conversation_profile(
        write_document(tmp_path), tmp_path / "workspace-not-containing-private-config"
    )
    assert type(profile) is MODULE.NativeConversationProfile
    assert profile.application_turns_reserved == 0
    assert profile.resource_ids == ("documentation", "observability")
    assert profile.config_for(Event()).expected_evidence_mode == "live"
    assert not (tmp_path / "synthetic-native-profile").exists()
    assert not (tmp_path / "synthetic-runtimes").exists()


@pytest.mark.parametrize("nested", [False, True])
def test_loader_duplicate_json_keys_refused(tmp_path, nested):
    data = document(tmp_path)
    if nested:
        # A duplicate nested resource must not be silently replaced either.
        text = json.dumps(data)
        original = json.dumps(data["reports"])
        pair = json.dumps("documentation") + ":" + json.dumps(data["reports"]["documentation"])
        text = text.replace(original, "{" + pair + "," + pair + "}")
    else:
        text = json.dumps(data)[:-1] + ',"model":"gpt-6.1-sol"}'
    path = tmp_path / "duplicate-native-config.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="^invalid_native_conversation_profile$"):
        MODULE.load_native_conversation_profile(path, tmp_path / "workspace")


@pytest.mark.parametrize(
    "field",
    [
        "api_key",
        "access_token",
        "refresh_token",
        "base_url",
        "endpoint",
        "port_factory",
        "authorized",
    ],
)
def test_loader_rejects_secret_endpoint_and_unknown_fields(tmp_path, field):
    data = document(tmp_path)
    data[field] = "synthetic-noncredential-field-value"
    with pytest.raises(ValueError, match="^invalid_native_conversation_profile$"):
        MODULE.load_native_conversation_profile(
            write_document(tmp_path, data), tmp_path / "workspace"
        )


def test_loader_workspace_config_file_refused_before_content_read(tmp_path, monkeypatch):
    path = write_document(tmp_path)
    original = Path.read_text

    def forbid_workspace_content(candidate, *args, **kwargs):
        if candidate == path:
            pytest.fail("workspace profile contents read before location admission")
        return original(candidate, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", forbid_workspace_content)
    with pytest.raises(ValueError, match="^invalid_native_conversation_profile$"):
        MODULE.load_native_conversation_profile(path, tmp_path)


def test_loader_onedrive_config_refused_before_content_read(tmp_path):
    private = tmp_path / "OneDrive-Synthetic-Fixture"
    private.mkdir()
    with pytest.raises(ValueError, match="^invalid_native_conversation_profile$"):
        MODULE.load_native_conversation_profile(write_document(private), tmp_path / "workspace")


@pytest.mark.parametrize("text", ["", " " * 16385, "[]", "{invalid json", '{"model":NaN}'])
def test_loader_malformed_oversized_or_wrong_shape_is_sanitized(tmp_path, text):
    path = tmp_path / "invalid-native-config.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="^invalid_native_conversation_profile$"):
        MODULE.load_native_conversation_profile(path, tmp_path / "workspace")

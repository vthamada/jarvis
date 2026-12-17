"""Explicit host-only native Codex composition; no account access at construction."""

from __future__ import annotations

import json
import math
import re
import time
from dataclasses import replace
from pathlib import Path
from threading import Event, RLock

from apps.jarvis_api.generative_profile import _Cancellation
from shared.group_chat import NATIVE_AGENT_REF
from shared.model_inference import InferenceResult

MODEL = "gpt-6.1-sol"
PROVIDER = "codex_native_app_server_experiment"


def _invalid():
    raise ValueError("invalid_native_conversation_profile") from None


class _BoundedConversationProfile:
    """Shared reservation and cancellation boundary; subclasses pin their own port."""

    @property
    def _provider_id(self):
        return PROVIDER

    @property
    def evidence_mode(self):
        return "injected_transport" if self._factory is not None else "live"

    @property
    def resource_ids(self):
        return tuple(name for name, _ in self._reports)

    @property
    def interaction_scope(self):
        return self._scope

    @property
    def group_history_enabled(self):
        self._fence()
        return self._history is True

    @property
    def application_turns_reserved(self):
        with self._lock:
            return self._used

    def agent_availability(self):
        """Local snapshot only; never wait on a model or query a provider account."""
        if not self._lock.acquire(blocking=False):
            return "unavailable", None
        try:
            self._fence()
            if self._scope not in {"dialogue", "dialogue_tools"}:
                return "not_dialogue", None
            remaining = self._maximum - self._used
            if self._stopped:
                return "stopped", remaining
            return ("configured" if remaining else "exhausted"), remaining
        finally:
            self._lock.release()

    def _fence(self):
        if (type(self._scope) is not str or type(self._lexical) is not bool
                or self._snapshot() != self._initial
                or self._factory is not self._initial[-1]):
            _invalid()

    def ensure_available(self):
        with self._lock:
            self._fence()
            if self._stopped or self._used >= self._maximum:
                _invalid()

    def stop(self):
        with self._lock:
            self._stopped = True

    def config_for(self, cancellation):
        """Fresh report pins per interaction; canonical history remains Core-owned."""
        from operational_service.adapters.local_report_reader import LocalReportReader
        from orchestrator_service.model_tool_loop import ModelToolLoopConfig

        self.ensure_available()
        if not isinstance(cancellation, Event):
            _invalid()
        profile = self

        class Port:
            provider_id, evidence_mode = profile._provider_id, profile.evidence_mode

            def infer(self, request, *, cancellation=None):
                return profile._infer(request, cancellation, service_cancel)

        service_cancel = cancellation
        port = Port()
        if self._scope in {"dialogue", "dialogue_tools"}:
            from orchestrator_service.model_dialogue import ModelDialogueConfig

            tools = None
            if self._scope == "dialogue_tools":
                tools = ModelToolLoopConfig(
                    port=port, model=self.model, reader=LocalReportReader(dict(self._reports)),
                    expected_provider_id=profile._provider_id,
                    expected_evidence_mode=self.evidence_mode,
                    timeout_seconds=self.timeout_seconds, max_tool_calls=len(self._reports),
                    cancellation=cancellation, include_canonical_history=self._history,
                    grounded_recall=True,
                    include_lexical_history=self._lexical,
                )
            return ModelDialogueConfig(
                port=port, model=self.model, expected_provider_id=profile._provider_id,
                expected_evidence_mode=self.evidence_mode, timeout_seconds=self.timeout_seconds,
                cancellation=cancellation, include_canonical_history=self._history,
                report_tools=tools,
                include_lexical_history=self._lexical,
            )
        return ModelToolLoopConfig(
            port=port,
            model=self.model,
            reader=LocalReportReader(dict(self._reports)),
            expected_provider_id=profile._provider_id,
            expected_evidence_mode=self.evidence_mode,
            timeout_seconds=self.timeout_seconds,
            max_tool_calls=len(self._reports),
            cancellation=cancellation,
            include_canonical_history=self._history,
            grounded_recall=True,
            include_lexical_history=self._lexical,
        )

    def _infer(self, request, consumer_cancel, service_cancel):
        started = time.monotonic()
        with self._lock:
            try:
                self.ensure_available()
                self._used += 1  # burn before any provider/factory/account work
                if consumer_cancel is not None and not isinstance(consumer_cancel, Event):
                    _invalid()
                cancellation = _Cancellation(service_cancel, consumer_cancel or Event())
                if cancellation.is_set():
                    raise ValueError
                if request.model != self.model:
                    _invalid()
                budget = min(request.timeout_seconds, self.timeout_seconds)
                provider = self._provider()
                self._fence()
                remaining = budget - (time.monotonic() - started)
                if remaining <= 0 or cancellation.is_set():
                    raise ValueError
                bound = replace(request, timeout_seconds=remaining)
                result = provider.infer(bound, cancellation=cancellation)
                self._fence()
                if (
                    self._port is not provider
                    or provider.provider_id != self._provider_id
                    or provider.evidence_mode != self.evidence_mode
                ):
                    _invalid()
                if type(result) is not InferenceResult:
                    _invalid()
                result = replace(result)
                if (
                    type(result) is not InferenceResult
                    or result.request_id != request.request_id
                    or result.model != self.model
                    or result.provider_id != self._provider_id
                    or result.evidence_mode != self.evidence_mode
                    or len(result.text) > request.max_output_chars
                    or time.monotonic() - started >= budget
                    or cancellation.is_set()
                ):
                    _invalid()
                if result.status != "completed":
                    self._stopped = True
                return result
            except Exception:
                self._stopped = True
                return InferenceResult(
                    request.request_id,
                    self.model,
                    self._provider_id,
                    "failed",
                    error_code="inference_failed",
                    evidence_mode=self.evidence_mode,
                )


class NativeConversationProfile(_BoundedConversationProfile):
    """One finite host-server budget, not a reusable authorization campaign.

    Native internal requests/refresh remain unknown. Each provider invocation
    reserves an application attempt, including failed factory/transport calls.
    No browser value selects the profile, reports, model, budget or endpoint.
    """

    def __init__(
        self,
        *,
        authorized=False,
        model,
        executable,
        profile_dir,
        runtime_parent,
        model_catalog,
        account_binding_sha256,
        reports,
        timeout_seconds,
        max_application_turns,
        include_canonical_history,
        acknowledge_upstream_egress,
        acknowledge_native_internal_requests,
        port_factory=None,
        interaction_scope="reports",
        include_lexical_history=False,
        native_slot="primary",
    ):
        from operational_service.adapters.local_report_reader import LocalReportReader

        paths = (executable, profile_dir, runtime_parent, model_catalog)
        if (
            authorized is not True
            or type(native_slot) is not str or native_slot not in ("primary", "agent")
            or native_slot == "agent" and interaction_scope == "reports"
            or model != MODEL
            or any(not isinstance(p, Path) or not p.is_absolute() for p in paths)
            or type(account_binding_sha256) is not str
            or re.fullmatch("[0-9a-f]{64}", account_binding_sha256) is None
            or type(reports) is not dict
            or type(interaction_scope) is not str
            or interaction_scope not in {"reports", "dialogue", "dialogue_tools"}
            or (interaction_scope in {"reports", "dialogue_tools"}
                and not 1 <= len(reports) <= 3)
            or (interaction_scope == "dialogue" and bool(reports))
            or type(timeout_seconds) not in {int, float}
            or not math.isfinite(timeout_seconds)
            or not 0 < timeout_seconds <= 110
            or type(max_application_turns) is not int
            or not 1 <= max_application_turns <= 64
            or type(include_canonical_history) is not bool
            or type(include_lexical_history) is not bool
            or include_lexical_history and not include_canonical_history
            or acknowledge_upstream_egress is not True
            or acknowledge_native_internal_requests is not True
            or (port_factory is not None and not callable(port_factory))
        ):
            _invalid()
        if interaction_scope in {"reports", "dialogue_tools"}:
            LocalReportReader(dict(reports))  # lexical validation; never opens reports
        self.model, self.timeout_seconds = model, float(timeout_seconds)
        self._paths, self._account = paths, account_binding_sha256
        self._native_slot = native_slot
        self._reports = tuple(sorted(reports.items()))
        self._scope = interaction_scope
        self._maximum, self._history = max_application_turns, include_canonical_history
        self._lexical = include_lexical_history
        self._factory = port_factory
        self._initial = self._snapshot()
        self._used, self._stopped, self._port = 0, False, None
        self._lock = RLock()

    def __repr__(self):
        return "NativeConversationProfile(authority='none', lazy=True, bounded=True)"

    @property
    def model_ref(self):
        return NATIVE_AGENT_REF if self._native_slot == "agent" else "default"

    def separate_from(self, personal):
        """The binary may be shared. Credentials, runtime and catalog may not."""
        if type(personal) is not NativeConversationProfile:
            return True
        # The transport also pins real paths and rejects reparse points before
        # starting a client. Do not open the profiles just to build the menu.
        return (self._account != personal._account
                and all(not (a.is_relative_to(b) or b.is_relative_to(a) or ".." in a.parts
                             or ".." in b.parts)
                        for a in self._paths[1:] for b in personal._paths[1:]))

    def _snapshot(self):
        return (
            self.model,
            self.timeout_seconds,
            self._paths,
            self._account,
            self._reports,
            self._maximum,
            self._history,
            self._scope,
            self._lexical,
            self._native_slot,
            self._factory,
        )

    def _provider(self):
        if self._port is None:
            if self._factory is not None:
                self._port = self._factory()
            else:
                from inference_service.codex_native_provider import (
                    CodexNativeInferenceProvider,
                    NativeTransport,
                )

                executable, profile, parent, catalog = self._paths
                transport = NativeTransport(
                    executable=executable,
                    profile=profile,
                    runtime_parent=parent,
                    model_catalog=catalog,
                    authorized=True,
                    expected_account_binding_sha256=self._account,
                    **({"native_slot": "agent"} if self._native_slot == "agent" else {}),
                )
                self._port = CodexNativeInferenceProvider(
                    transport, model=self.model, authorized=True, bound_tool_progress=False
                )
        if (
            getattr(self._port, "provider_id", None) != PROVIDER
            or getattr(self._port, "evidence_mode", None) != self.evidence_mode
            or not callable(getattr(self._port, "infer", None))
        ):
            _invalid()
        return self._port


def load_native_conversation_profile(path: Path, workspace_root: Path, *, native_slot="primary"):
    """Read only the explicitly selected nonsecret private configuration file."""
    from inference_service.codex_native_app_server_transport import (
        NATIVE_CATALOG_NAMES,
        native_profile_path,
    )

    from apps.jarvis_console.persistent_tts import _local_path_syntax, _local_volume
    from apps.jarvis_voice_lab.lab import _plain_path

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                _invalid()
            result[key] = value
        return result

    try:
        if type(native_slot) is not str or native_slot not in ("primary", "agent"):
            _invalid()
        secondary = native_profile_path("agent").parent
        if (path.name.casefold() in {"auth.json", ".jarvis-native-profile.json"}
                or native_slot == "agent" and path != secondary / "conversation-v2.json"
                or native_slot == "primary" and path.is_relative_to(secondary)):
            _invalid()
        _local_path_syntax(path)
        _local_volume(path)
        path = _plain_path(path)
        if (
            path.is_relative_to(workspace_root.resolve())
            or any(p.casefold().startswith("onedrive") for p in path.parts)
            or not 1 <= path.stat().st_size <= 16384
        ):
            _invalid()
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
        keys = {
            "schema_version",
            "model",
            "executable",
            "profile_dir",
            "runtime_parent",
            "model_catalog",
            "account_binding_sha256",
            "reports",
            "timeout_seconds",
            "max_application_turns",
            "include_canonical_history",
            "acknowledge_upstream_egress",
            "acknowledge_native_internal_requests",
        }
        version = data.get("schema_version") if type(data) is dict else None
        if native_slot == "agent":
            keys.add("native_slot")
            if type(data) is not dict or data.get("native_slot") != "agent":
                _invalid()
        if type(data) is dict and "include_lexical_history" in data:
            keys.add("include_lexical_history")  # Explicit host opt-in; old profiles stay recent.
        if version == "jarvis-native-conversation-profile-v2":
            keys.add("interaction_scope")
            if data.get("interaction_scope") != "dialogue":
                _invalid()
        elif version == "jarvis-native-conversation-profile-v3":
            keys.add("interaction_scope")
            if data.get("interaction_scope") != "dialogue_tools":
                _invalid()
        if (
            type(data) is not dict
            or set(data) != keys
            or version not in {
                "jarvis-native-conversation-profile-v1", "jarvis-native-conversation-profile-v2",
                "jarvis-native-conversation-profile-v3",
            }
            or type(data["reports"]) is not dict
        ):
            _invalid()
        data.pop("schema_version")
        for key in ("executable", "profile_dir", "runtime_parent", "model_catalog"):
            if type(data[key]) is not str:
                _invalid()
            data[key] = Path(data[key])
        if any(type(value) is not str for value in data["reports"].values()):
            _invalid()
        data["reports"] = {key: Path(value) for key, value in data["reports"].items()}
        if native_slot == "agent":
            if (path != secondary / "conversation-v2.json"
                    or data["profile_dir"] != native_profile_path("agent")
                    or data["runtime_parent"] != secondary / "codex-setup-runtime"
                    or data["model_catalog"].parent != secondary
                    or data["model_catalog"].name not in NATIVE_CATALOG_NAMES
                    or any(key not in {"documentation", "observability"}
                           or report != secondary / "jarvis-reports" / (key + ".txt")
                           for key, report in data["reports"].items())):
                _invalid()
        elif any(item.is_relative_to(secondary) for item in (
            path, data["profile_dir"], data["runtime_parent"], data["model_catalog"],
            *data["reports"].values(),
        )):
            _invalid()
        return NativeConversationProfile(authorized=True, **data)
    except Exception:
        _invalid()

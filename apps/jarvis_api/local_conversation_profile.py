"""Opt-in local chat. No account, discovery, startup or downloads."""
from __future__ import annotations

import math
import re
from threading import RLock

from apps.jarvis_api.native_conversation_profile import _BoundedConversationProfile
from shared.group_chat import LOCAL_AGENT_REF, STUDIO_AGENT_REF


def studio_label(model):
    """Public identifier selected by the operator; never accept a URL or path."""
    if (type(model) is not str or not 1 <= len(model) <= 60 or ".." in model
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*(?:/[A-Za-z0-9][A-Za-z0-9._-]*)?",
                                model)):
        raise ValueError("invalid_local_conversation_profile")
    return "LM Studio local · " + model


class LocalConversationProfile(_BoundedConversationProfile):
    """One host process and a fixed numeric loopback; no browser-selected destination."""

    def __init__(self, *, authorized=False, reports, timeout_seconds, max_application_turns,
                 include_canonical_history, acknowledge_upstream_egress, port_factory=None,
                 studio_model=None):
        from operational_service.adapters.local_report_reader import LocalReportReader

        if (authorized is not True or acknowledge_upstream_egress is not True
                or type(reports) is not dict or not 1 <= len(reports) <= 2
                or type(timeout_seconds) not in (int, float) or not math.isfinite(timeout_seconds)
                or not 0 < timeout_seconds <= 85 or type(max_application_turns) is not int
                or not 1 <= max_application_turns <= 64
                or type(include_canonical_history) is not bool
                or port_factory is not None and not callable(port_factory)):
            raise ValueError("invalid_local_conversation_profile")
        LocalReportReader(dict(reports))
        if studio_model is not None:
            studio_label(studio_model)
        self.model_ref = STUDIO_AGENT_REF if studio_model is not None else LOCAL_AGENT_REF
        self.model = studio_model if studio_model is not None else "qwen3:4b-instruct"
        self.timeout_seconds = float(timeout_seconds)
        self._scope = "dialogue_tools"
        self._reports = tuple(sorted(reports.items()))
        self._history, self._lexical = include_canonical_history, False
        self._factory, self._maximum = port_factory, max_application_turns
        self._initial = self._snapshot()
        self._used, self._stopped, self._port = 0, False, None
        self._lock = RLock()

    @property
    def _provider_id(self):
        return "chat_completions_local"

    def _snapshot(self):
        return (self._provider_id, self.model_ref, self.model, self.timeout_seconds,
                self._reports, self._maximum, self._history, self._scope, self._lexical,
                self._factory)

    def _provider(self):
        if self._port is None:
            if self._factory is not None:
                self._port = self._factory()
            else:
                from inference_service.chat_completions_provider import (
                    ChatCompletionsInferenceProvider,
                )
                from inference_service.local_chat_transport import LocalChatHttpTransport

                self._fence()
                port = {LOCAL_AGENT_REF: 11434, STUDIO_AGENT_REF: 1234}[self.model_ref]
                transport = LocalChatHttpTransport(
                    endpoint=f"http://127.0.0.1:{port}/v1/chat/completions",
                )
                self._port = ChatCompletionsInferenceProvider(
                    model=self.model, transport=transport, temperature=0, max_tokens=384,
                    evidence_mode="live", structured_tool_output=True,
                )
        if (getattr(self._port, "provider_id", None) != self._provider_id
                or getattr(self._port, "evidence_mode", None) != self.evidence_mode
                or not callable(getattr(self._port, "infer", None))):
            raise ValueError("invalid_local_conversation_port")
        return self._port

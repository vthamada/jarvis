"""Text-only personal CLI delegates. Only the Core may grant a report read."""
from __future__ import annotations

import json
import re
from threading import RLock

from apps.jarvis_api.native_conversation_profile import _BoundedConversationProfile
from apps.jarvis_console import antigravity_bridge, claude_bridge
from shared.model_inference import InferenceResult

BRIDGES = {"antigravity": antigravity_bridge, "claude": claude_bridge}


class BridgeProfile(_BoundedConversationProfile):
    """One explicitly approved, bounded campaign, not an application login."""

    def __init__(self, name, model, reports, *, authorized=False, subscription_confirmed=False,
                 maximum=6):
        from operational_service.adapters.local_report_reader import LocalReportReader

        if (authorized is not True or subscription_confirmed is not True or name not in BRIDGES
                or type(model) is not str or not re.fullmatch(r"[A-Za-z0-9][\w.-]{0,95}", model,
                                                              flags=re.ASCII)
                or type(maximum) is not int or not 1 <= maximum <= 6
                or type(reports) is not dict or not 1 <= len(reports) <= 2):
            raise ValueError("invalid_delegate")
        LocalReportReader(dict(reports))
        self.model, self.name = model, name
        self._bridge = BRIDGES[name]
        self._executable = self._bridge.discover()
        if self._executable is None:
            raise ValueError("unavailable_delegate")
        self._history, self._lexical, self._scope = True, False, "dialogue_tools"
        self._reports = tuple(sorted(reports.items()))
        self.timeout_seconds = 85.0
        self._lock, self._maximum, self._used, self._stopped = RLock(), maximum, 0, False
        self._factory = None
        self._port = _BridgePort(self)
        self._initial = self._snapshot()

    @property
    def _provider_id(self):
        return "personal_cli_" + self.name

    def _snapshot(self):
        return (self.name, self.model, self._reports, self._history, self._lexical, self._scope,
                self.timeout_seconds, self._maximum, self._bridge, self._executable, self._port,
                self._factory)

    def _provider(self):
        return self._port


def _unique(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("duplicate_field")
    return record


class _BridgePort:
    evidence_mode = "live"

    def __init__(self, profile):
        self.profile = profile
        self.provider_id = profile._provider_id

    def infer(self, request, *, cancellation=None):
        profile = self.profile
        profile._fence()
        base = dict(request_id=request.request_id, provider_id=self.provider_id,
                    model=request.model, evidence_mode=self.evidence_mode)
        if (self is not profile._port or request.model != profile.model
                or len(request.messages) != 1 or request.messages[0].role != "user"):
            raise ValueError("invalid_delegate_request")
        prompt = ("Return only the JSON proposed to JARVIS. Never execute actions or tools.\n"
                  + request.instructions + "\n" + request.messages[0].content)
        try:
            result = profile._bridge.run(
                executable=profile._executable, model=profile.model, prompt=prompt,
                authorized=True, subscription_confirmed=True,
                timeout_seconds=request.timeout_seconds, cancellation=cancellation)
        except profile._bridge.BridgeError as exc:
            status = ("cancelled" if exc.code.endswith("cancelled") else
                      "timed_out" if exc.code.endswith("timeout") else "failed")
            return InferenceResult(**base, status=status, error_code=exc.code)
        if (result["model"] != request.model or result["stop_reason"] != "end_turn"
                or len(result["text"]) > request.max_output_chars):
            return InferenceResult(**base, status="failed", error_code="unconfirmed_response")
        if not isinstance(json.loads(result["text"], object_pairs_hook=_unique), dict):
            raise ValueError("invalid_delegate_response")
        return InferenceResult(**base, status="completed", text=result["text"])

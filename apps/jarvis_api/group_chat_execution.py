"""One serialized group participant turn through the unchanged native Core.

The caller owns membership/revision/auth and one-Core single-flight fences. This
helper owns only native composition, the batch inference ceiling and cleanup.
No provider, model, endpoint, tool or permission can come from a peer message.
"""

from __future__ import annotations

import math
import time
import unicodedata
from dataclasses import replace
from datetime import UTC, datetime
from threading import Event, Lock
from types import MappingProxyType

from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.native_conversation_profile import NativeConversationProfile
from shared.contracts import InputContract
from shared.group_chat import group_identity_values, group_request_id
from shared.model_tool_loop import ToolAgentContext
from shared.types import ChannelType, InputType, RequestId, SessionId


def _refuse(code="group_chat_refused"):
    raise LocalWebRejected(code)


def _text(value, maximum, *, empty=False):
    if (type(value) is not str or len(value) > maximum
            or not empty and not value.strip()
            or any(unicodedata.category(char) in {"Cc", "Cf", "Cs", "Zl", "Zp"}
                   and char not in "\r\n\t" for char in value)):
        _refuse()
    value.encode("utf-8", errors="strict")
    return value


class ApplicationBudget:
    """One batch ceiling, in addition to the native host profile's own budget."""

    def __init__(self, maximum=12):
        if type(maximum) is not int or not 1 <= maximum <= 12:
            _refuse()
        self._maximum, self._used, self._lock = maximum, 0, Lock()

    @property
    def maximum(self):
        return self._maximum

    @property
    def used(self):
        with self._lock:
            return self._used

    def reserve(self):
        with self._lock:
            if self._used >= self._maximum:
                _refuse("group_chat_budget_exhausted")
            self._used += 1


def execute_group_turn(
    core, profile, *, run_id, group_id, agent, query, peer_context, cancellation,
    readback, remaining_seconds, application_budget,
):
    """Return (validated public DTO, actual Core response), never a fake reply.

    All tool continuations use the same counted port. Failure may have persisted
    a native turn; this helper never retries it and does not roll it back.
    """
    from orchestrator_service.model_dialogue import ModelDialogueConfig, _binding
    from orchestrator_service.service import OrchestratorService

    before, composed, completed = None, None, False
    original_dialogue = getattr(core, "model_dialogue", None)
    original_loop = getattr(core, "model_tool_loop", None)
    try:
        if (type(core) is not OrchestratorService or type(profile) is not NativeConversationProfile
                or type(application_budget) is not ApplicationBudget
                or not isinstance(cancellation, Event) or not callable(readback)
                or type(remaining_seconds) not in {int, float}
                or not math.isfinite(remaining_seconds) or not 0 < remaining_seconds <= 110
                or type(agent) not in {dict, MappingProxyType}
                or set(agent) != {"agent_id", "name", "role", "model_ref", "status", "revision"}
                or agent["model_ref"] != "default" or agent["status"] != "active"
                or type(agent["revision"]) is not int or not 0 <= agent["revision"] <= 2**63 - 1
                or original_dialogue is not None or original_loop is not None):
            _refuse()
        snapshot = dict(agent)
        _text(agent["name"], 80)
        _text(agent["role"], 2000)
        _text(query, 4000)
        _text(peer_context, 4000, empty=True)
        session, principal, user = group_identity_values(group_id, agent["agent_id"])
        request_id = group_request_id(run_id, agent["agent_id"])
        if cancellation.is_set():
            _refuse("group_chat_cancelled")
        if application_budget.used >= application_budget.maximum:
            _refuse("group_chat_budget_exhausted")
        deadline = time.monotonic() + remaining_seconds
        before = profile.application_turns_reserved
        profile_binding = profile._snapshot()
        config = profile.config_for(cancellation)
        if type(config) is not ModelDialogueConfig:
            _refuse()
        inner = config.port
        maximum = application_budget.maximum
        exceeded = False

        def guard():
            if cancellation.is_set():
                _refuse("group_chat_cancelled")
            left = deadline - time.monotonic()
            if left <= 0:
                _refuse("group_chat_timed_out")
            if dict(agent) != snapshot or application_budget.maximum != maximum:
                _refuse()
            if profile._snapshot() != profile_binding:
                _refuse()
            profile._fence()
            return left

        class CountedPort:
            provider_id = inner.provider_id
            evidence_mode = inner.evidence_mode

            def infer(self, request, *, cancellation=None):
                nonlocal exceeded
                left = guard()
                try:
                    application_budget.reserve()
                except LocalWebRejected:
                    exceeded = True
                    raise
                result = inner.infer(replace(request, timeout_seconds=min(
                    request.timeout_seconds, left,
                )), cancellation=cancellation)
                guard()
                return result

        port = CountedPort()
        timeout = min(config.timeout_seconds, guard())
        tools = (replace(config.report_tools, port=port, timeout_seconds=timeout)
                 if config.report_tools is not None else None)
        composed = replace(
            config, port=port, timeout_seconds=timeout, report_tools=tools,
            agent_context=ToolAgentContext(
                agent_id=agent["agent_id"], role=agent["role"],
                constraints="Profile display name: " + agent["name"],
                peer_context=peer_context,
            ),
        )
        configuration = _binding(composed)
        contract = InputContract(
            RequestId(request_id), SessionId(session), ChannelType.WEB, InputType.TEXT,
            query, datetime.now(UTC).isoformat(), user_id=user,
            surface_id="surface://local-analysis", surface_kind="web",
            surface_session_id=session, surface_capability_scope=[],
            operator_identity_ref=principal, canonical_user_ref=user,
            requested_autonomy_level="assist_only", max_autonomy_level="assist_only",
            metadata={"group_chat": {"group_id": group_id, "agent_id": agent["agent_id"],
                                     "run_id": run_id, "authority": "none"}},
        )
        core.model_dialogue = composed
        response = core.handle_input(contract)
        guard()
        if exceeded:
            _refuse("group_chat_budget_exhausted")
        if (core.model_dialogue is not composed or core.model_tool_loop is not original_loop
                or _binding(composed) != configuration):
            _refuse()
        result = readback(response, contract, mode=profile.interaction_scope)
        status = "dialogue_tools_status" if profile.interaction_scope == "dialogue_tools" else (
            "dialogue_status")
        if type(result) is not dict or result.get(status) != "completed":
            _refuse("group_chat_unavailable")
        guard()
        completed = True
        return result, response
    except LocalWebRejected:
        raise
    except Exception:
        _refuse("group_chat_unavailable")
    finally:
        if composed is not None:
            core.model_dialogue = original_dialogue
            core.model_tool_loop = original_loop
        if (before is not None and profile.application_turns_reserved > before and not completed):
            profile.stop()

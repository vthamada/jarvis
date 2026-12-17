"""Host-only dialogue composition with an optional existing read-only report loop."""

from __future__ import annotations

import hashlib
import json
import math
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, replace
from threading import Event
from typing import Callable

from orchestrator_service.model_tool_loop import ModelToolLoopConfig, _config_binding
from shared.contracts import InputType
from shared.model_inference import ModelInferencePort
from shared.model_tool_loop import ToolAgentContext, _agent_values


@dataclass(frozen=True)
class AdaptiveTurn:
    """An obligation, not an access grant. Bound to one exact host request."""

    request_digest: str
    required_reports: tuple[str, ...] = ()
    direct_required_reads: bool = False

    def __post_init__(self):
        if (type(self.request_digest) is not str or len(self.request_digest) != 64
                or type(self.direct_required_reads) is not bool
                or (self.direct_required_reads and not self.required_reports)
                or type(self.required_reports) is not tuple or len(self.required_reports) > 3
                or any(type(key) is not str or not 1 <= len(key) <= 64 or not key.isascii()
                       or not key.replace("-", "a").replace("_", "a").isalnum()
                       for key in self.required_reports)
                or len(set(self.required_reports)) != len(self.required_reports)):
            raise ValueError("invalid_adaptive_turn")


def _digest(contract):
    return hashlib.sha256(json.dumps(asdict(contract), sort_keys=True, allow_nan=False,
                                     ensure_ascii=True, default=str).encode("ascii")).hexdigest()


def with_adaptive_turn(config, contract, *, required_reports=(), direct_required_reads=False):
    """Host opt-in only. Neither metadata nor model output selects the policy."""
    return replace(config, adaptive_turn=AdaptiveTurn(
        _digest(contract), required_reports, direct_required_reads,
    ))


def with_peer_reply(config, contract):
    """The host selected one text-only review, never a switch in the message."""
    return replace(config, peer_reply_digest=_digest(contract))


def adaptive_turn_for(core, contract):
    config = core.model_dialogue
    turn = getattr(config, "adaptive_turn", None)
    if turn is None:
        return None
    if (not dialogue_scope_available(core) or turn.request_digest != _digest(contract)
            or not contract.user_id or contract.canonical_user_ref != contract.user_id
            or contract.surface_session_id != str(contract.session_id)
            or contract.input_type != InputType.TEXT or contract.mission_id is not None
            or contract.objective_status not in ("active", "ready")
            or contract.objective_ref is not None or contract.project_ref is not None
            or contract.next_action_ref is not None or contract.checkpoint_refs
            or contract.work_item_refs or contract.artifact_refs or contract.autonomy_policy_refs
            or contract.autonomy_confirmation_mode not in (None, "not_required")
            or contract.adapter_action_request is not None or contract.attachments
            or contract.action_confirmation_receipt_id is not None
            or contract.action_confirmation_origin_request_id is not None
            or contract.max_autonomy_level != "assist_only"
            or contract.requested_autonomy_level != "assist_only"):
        raise ValueError("adaptive_turn_scope_mismatch")
    return turn


@dataclass(frozen=True)
class ModelDialogueConfig:
    """Tool-free replies by default; optional reports retain their governed loop."""

    port: ModelInferencePort = field(repr=False)
    model: str
    expected_provider_id: str = "fixture"
    expected_evidence_mode: str = "fixture"
    timeout_seconds: float = 30.0
    include_canonical_history: bool = False
    cancellation: Event | None = field(default=None, repr=False)
    clock: Callable[[], float] = field(default=time.monotonic, repr=False)
    report_tools: ModelToolLoopConfig | None = field(default=None, repr=False)
    include_lexical_history: bool = False
    agent_context: ToolAgentContext | None = field(default=None, repr=False)
    adaptive_turn: AdaptiveTurn | None = field(default=None, repr=False)
    peer_reply_digest: str | None = field(default=None, repr=False)

    def __post_init__(self):
        if any(
            type(value) is not str or not 1 <= len(value) <= 160
            or any(not 33 <= ord(char) <= 126 for char in value)
            for value in (self.model, self.expected_provider_id)
        ) or (
            not callable(getattr(self.port, "infer", None))
            or type(self.expected_evidence_mode) is not str
            or self.expected_evidence_mode not in {"fixture", "injected_transport", "live"}
            or type(self.timeout_seconds) not in {float, int}
            or not math.isfinite(self.timeout_seconds)
            or not 0 < self.timeout_seconds <= 120
            or type(self.include_canonical_history) is not bool
            or type(self.include_lexical_history) is not bool
            or self.include_lexical_history and not self.include_canonical_history
            or self.cancellation is not None and not isinstance(self.cancellation, Event)
            or not callable(self.clock)
        ):
            raise ValueError("invalid_dialogue_configuration")
        try:
            _agent_values(self.agent_context)
        except (TypeError, ValueError):
            raise ValueError("invalid_dialogue_configuration") from None
        if self.peer_reply_digest is not None and (
            type(self.peer_reply_digest) is not str or len(self.peer_reply_digest) != 64
            or self.agent_context is None or not self.agent_context.peer_context.strip()
            or self.include_canonical_history or self.include_lexical_history
            or self.report_tools is not None or self.adaptive_turn is not None
        ):
            raise ValueError("invalid_peer_reply")
        if self.adaptive_turn is not None:
            if type(self.adaptive_turn) is not AdaptiveTurn or self.report_tools is None:
                raise ValueError("invalid_adaptive_turn")
            self.adaptive_turn.__post_init__()
        if self.report_tools is not None:
            if type(self.report_tools) is not ModelToolLoopConfig:
                raise ValueError("invalid_dialogue_configuration")
            try:
                self.report_tools.__post_init__()
            except Exception:
                raise ValueError("invalid_dialogue_configuration") from None
            tools = self.report_tools
            if (tools.port is not self.port or tools.model != self.model
                    or tools.expected_provider_id != self.expected_provider_id
                    or tools.expected_evidence_mode != self.expected_evidence_mode
                    or tools.timeout_seconds != self.timeout_seconds
                    or tools.include_canonical_history != self.include_canonical_history
                    or tools.include_lexical_history != self.include_lexical_history
                    or tools.cancellation is not self.cancellation or tools.clock is not self.clock
                    or tools.grounded_recall is not True):
                raise ValueError("invalid_dialogue_configuration")


def _binding(config):
    config.__post_init__()
    return (id(config.port), config.model, config.expected_provider_id,
            config.expected_evidence_mode, config.timeout_seconds,
            config.include_canonical_history, config.include_lexical_history,
            id(config.cancellation), id(config.clock), config.peer_reply_digest,
            asdict(config.adaptive_turn) if config.adaptive_turn is not None else None,
            (id(config.report_tools), _config_binding(config.report_tools))
            if config.report_tools is not None else None, _agent_values(config.agent_context))


@contextmanager
def scoped_dialogue_report_tools(core, contract, config):
    """Select the existing report loop without changing global Core slots.

    The caller keeps this scope active through native synthesis. A parent change
    invalidates the child before read, model continuation and final publication.
    Invalid or concurrently selected scopes never fall back to another loop.
    """
    from orchestrator_service.model_tool_loop import scoped_model_tool_loop

    selected = None
    try:
        if (type(config) is ModelDialogueConfig and core.model_dialogue is config
                and dialogue_scope_available(core) and config.report_tools is not None):
            binding = _binding(config)
            selected = config.report_tools
    except Exception:
        selected = None
    if selected is None:
        yield None
        return

    def parent_guard():
        return (core.model_dialogue is config and core.model_tool_loop is None
                and _binding(config) == binding)

    with scoped_model_tool_loop(core, contract, selected, agent_context=config.agent_context,
                                host_guard=parent_guard, user_recall_only=True):
        yield selected


def dialogue_scope_available(core):
    """Never replace an active or invalid scoped tool binding with dialogue."""
    from orchestrator_service.model_tool_loop import _SCOPED_LOOP

    config = getattr(core, "model_dialogue", None)
    if (type(config) is not ModelDialogueConfig
            or core.model_tool_loop is not None or _SCOPED_LOOP.get() is not None):
        return False
    try:
        config.__post_init__()
        return True
    except Exception:
        return False


def run_core_dialogue(core, config, contract, value, *, emit):
    """Core owns admission/history/publication; this composition owns no effects."""
    from synthesis_engine.generative_analysis import _SENSITIVE_INPUT

    from orchestrator_service.canonical_history import select_canonical_history
    from shared.model_dialogue import DialogueOutcome, run_dialogue
    from shared.model_tool_loop import ToolLoopContext

    def withheld(code="scope_denied"):
        return DialogueOutcome("withheld", error_code=code), None

    if type(config) is not ModelDialogueConfig:
        return withheld("invalid_configuration")
    try:
        if (not dialogue_scope_available(core)
                or not core.synthesis_engine.model_dialogue_eligible(value)
                or contract.adapter_action_request is not None
                or value.reviewed_knowledge is not None):
            return withheld()
        if _SENSITIVE_INPUT.search(contract.content):
            return DialogueOutcome("refused", error_code="input_sensitive"), None
        configuration = _binding(config)
        engine, governance = core.synthesis_engine, core.governance_service
        memory, repository = core.memory_service, core.memory_service.repository
        original = json.dumps([asdict(contract), asdict(value)], ensure_ascii=True,
                              allow_nan=False, sort_keys=True, default=str)
        deadline = time.monotonic() + config.timeout_seconds
        outcome, outcome_binding = None, None

        def eligible():
            return (core.model_dialogue is config and _binding(config) == configuration
                    and dialogue_scope_available(core)
                    and core.synthesis_engine is engine and core.governance_service is governance
                    and core.memory_service is memory and memory.repository is repository
                    and json.dumps([asdict(contract), asdict(value)], ensure_ascii=True,
                                   allow_nan=False, sort_keys=True, default=str) == original
                    and engine.model_dialogue_eligible(value))

        def publication_guard():
            try:
                if not eligible():
                    return "context_changed"
                if config.cancellation is not None and config.cancellation.is_set():
                    return "cancelled"
                if time.monotonic() >= deadline:
                    return "timed_out"
                if (outcome_binding is not None
                        and json.dumps(asdict(outcome), ensure_ascii=True,
                                       allow_nan=False, sort_keys=True) != outcome_binding):
                    return "context_changed"
                return None
            except Exception:
                return "context_changed"

        def interrupted():
            code = publication_guard()
            if code is not None:
                return DialogueOutcome(code if code in {"cancelled", "timed_out"} else "refused",
                                       error_code=code), None
            return None

        history = ()
        if config.include_canonical_history:
            if (type(contract.user_id) is not str or not contract.user_id.strip()
                    or contract.user_id != contract.canonical_user_ref):
                return withheld("history_scope_denied")
            stopped = interrupted()
            if stopped is not None:
                return stopped
            try:
                lexical = None
                if config.include_lexical_history:
                    from orchestrator_service.query_history import (
                        HISTORY_CANDIDATES,
                        select_query_history,
                    )
                    rows = repository.fetch_recent_turns(
                        str(contract.session_id), HISTORY_CANDIDATES,
                    )
                    lexical = select_query_history(
                        rows, subject_id=contract.user_id, session_id=str(contract.session_id),
                        query=contract.content, deadline=deadline,
                        monotonic_clock=time.monotonic,
                        cancelled=config.cancellation.is_set if config.cancellation else None,
                    )
                    history = lexical.history
                else:
                    rows = repository.fetch_recent_turns(str(contract.session_id), 6)
                    history = select_canonical_history(
                        rows, subject_id=contract.user_id, session_id=str(contract.session_id),
                        user_recall_only=config.report_tools is not None,
                    )
            except Exception:
                stopped = interrupted()
                if stopped is not None:
                    return stopped
                return DialogueOutcome("failed", error_code="history_unavailable"), None
            stopped = interrupted()
            if stopped is not None:
                return stopped
            metadata = {
                "selected_count": len(history), "authority": "none",
                "character_count": sum(len(t.query) + len(t.response) for t in history),
            }
            if config.report_tools is not None or config.include_lexical_history:
                metadata["history_projection"] = "user_recall_only"
            if lexical is not None:
                metadata.update(history_strategy="bounded_lexical_user_v1",
                                inspected_count=lexical.inspected_count,
                                lexical_match_count=lexical.lexical_match_count,
                                selector_status=lexical.selector_status)
            emit("model_dialogue_history_selected", metadata)
        stopped = interrupted()
        if stopped is not None:
            return stopped
        context = ToolLoopContext(str(contract.request_id), contract.content,
                                  hashlib.sha256(original.encode("ascii")).hexdigest(),
                                  history=history, agent_context=config.agent_context)
        outcome = run_dialogue(
            config.port, model=config.model, context=context, eligible=eligible, emit=emit,
            expected_provider_id=config.expected_provider_id,
            expected_evidence_mode=config.expected_evidence_mode,
            timeout_seconds=min(config.timeout_seconds, deadline - time.monotonic()),
            cancellation=config.cancellation, clock=config.clock,
        )
        stopped = interrupted()
        if stopped is not None:
            return stopped
        if outcome.status == "completed" and (
            _SENSITIVE_INPUT.search(outcome.reply)
            or any(type(part) is str and _SENSITIVE_INPUT.search(part)
                   for part in (outcome.recall_result.value, outcome.recall_result.quote))
        ):
            return DialogueOutcome("refused", error_code="output_sensitive"), None
        outcome_binding = json.dumps(asdict(outcome), ensure_ascii=True,
                                     allow_nan=False, sort_keys=True)
        return outcome, publication_guard
    except Exception:
        return DialogueOutcome("failed", error_code="dialogue_unavailable"), None

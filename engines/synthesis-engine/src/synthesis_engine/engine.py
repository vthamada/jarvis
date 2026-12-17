"""Synthesis engine for the final JARVIS response."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from threading import Event

from identity_engine.engine import IdentityProfile

from shared.contracts import (
    DeliberativePlanContract,
    ExperienceRecordContract,
    GovernanceDecisionContract,
    KnowledgeEvidenceGovernanceContract,
    LongHorizonGoalStrategyContract,
    MissionProgressReportContract,
    MissionStateContract,
    OpenLoopResumePlanContract,
    OperationResultContract,
    PostTaskReflectionContract,
    SpecialistContributionContract,
)
from shared.conversation_recall import render_recall
from shared.domain_registry import (
    WorkflowRuntimeGuidance,
    resolve_workflow_policy,
    route_linked_specialist_type,
    workflow_runtime_guidance,
)
from shared.mind_domain_specialist_contract import (
    build_mind_domain_specialist_runtime_policy,
)
from shared.model_dialogue import DialogueOutcome
from shared.model_tool_loop import ToolLoopOutcome
from shared.reviewed_knowledge import (
    GENERATIVE_ANALYSIS_MARKER,
    KnowledgeReviewBinding,
    ReviewedKnowledgeContext,
    context_fingerprint,
    render_reviewed_evidence,
    validate_context,
)
from shared.types import MissionId, PermissionDecision
from synthesis_engine.extractive_inference import ExtractiveContext, select_input_excerpts
from synthesis_engine.generative_analysis import GenerativeContext, _literal, analyze_input


@dataclass(frozen=True)
class SynthesisInput:
    """Inputs required to build the final response."""

    intent: str
    identity_profile: IdentityProfile
    response_style: str
    governance_decision: GovernanceDecisionContract
    recovered_context: list[str]
    active_minds: list[str]
    active_domains: list[str]
    knowledge_snippets: list[str]
    deliberative_plan: DeliberativePlanContract | None
    specialist_contributions: list[SpecialistContributionContract]
    operation_result: OperationResultContract | None
    knowledge_source_refs: list[str] = field(default_factory=list)
    knowledge_provenance_status: str | None = None
    knowledge_freshness_status: str | None = None
    knowledge_conflict_status: str | None = None
    knowledge_uncertainty_notes: list[str] = field(default_factory=list)
    knowledge_evidence_governance: KnowledgeEvidenceGovernanceContract | None = None
    identity_mode: str | None = None
    arbitration_summary: str | None = None
    session_continuity_brief: str | None = None
    session_continuity_mode: str | None = None
    session_anchor_goal: str | None = None
    context_compaction_status: str | None = None
    context_live_summary: str | None = None
    cross_session_recall_status: str | None = None
    cross_session_recall_summary: str | None = None
    reflection_influence_status: str | None = None
    reflection_influence_refs: list[str] = field(default_factory=list)
    reflection_influence_summary: str | None = None
    reviewed_learning_influence_status: str | None = None
    reviewed_learning_influence_refs: list[str] = field(default_factory=list)
    reviewed_learning_influence_summary: str | None = None
    reviewed_learning_influence_reason: str | None = None
    guided_memory_specialists: list[str] = field(default_factory=list)
    semantic_memory_focus: list[str] = field(default_factory=list)
    semantic_memory_anchor_refs: list[str] = field(default_factory=list)
    semantic_memory_evidence_refs: list[str] = field(default_factory=list)
    semantic_memory_use_reason: str | None = None
    semantic_memory_non_use_reason: str | None = None
    procedural_memory_hint: str | None = None
    procedural_artifact_status: str | None = None
    procedural_artifact_ref: str | None = None
    procedural_artifact_summary: str | None = None
    project_ref: str | None = None
    objective_ref: str | None = None
    work_item_refs: list[str] = field(default_factory=list)
    checkpoint_refs: list[str] = field(default_factory=list)
    artifact_refs: list[str] = field(default_factory=list)
    objective_status: str | None = None
    next_action_ref: str | None = None
    surface_id: str | None = None
    surface_kind: str | None = None
    surface_session_id: str | None = None
    surface_capability_scope: list[str] = field(default_factory=list)
    operator_identity_ref: str | None = None
    canonical_user_ref: str | None = None
    surface_continuity_status: str | None = None
    extractive_context: ExtractiveContext | None = field(default=None, repr=False)
    reviewed_knowledge: ReviewedKnowledgeContext | None = field(default=None, repr=False)
    reviewed_knowledge_binding: KnowledgeReviewBinding | None = field(default=None, repr=False)
    reviewed_knowledge_query: str | None = field(default=None, repr=False)
    model_tool_loop_outcome: ToolLoopOutcome | None = field(default=None, repr=False)
    model_tool_loop_guard: Callable[[], str | None] | None = field(default=None, repr=False)
    model_dialogue_outcome: DialogueOutcome | None = field(default=None, repr=False)
    model_dialogue_guard: Callable[[], str | None] | None = field(default=None, repr=False)
    adaptive_readonly: bool = False


@dataclass(frozen=True)
class MissionProgressReportInput:
    """Canonical read-only inputs for a human mission progress report."""

    mission_id: str
    mission_state: MissionStateContract | None
    strategy: LongHorizonGoalStrategyContract | None
    latest_experience: ExperienceRecordContract | None
    latest_reflection: PostTaskReflectionContract | None
    generated_at: str
    memory_influence_refs: list[str] = field(default_factory=list)
    memory_influence_reasons: list[str] = field(default_factory=list)
    evidence_refs: list[str] = field(default_factory=list)
    pending_decisions: list[str] = field(default_factory=list)
    operator_usefulness_status: str = "insufficient_signal"


@dataclass(frozen=True)
class SynthesisResult:
    """Structured synthesis output plus lightweight validation metadata."""

    response_text: str
    output_validation_status: str
    output_validation_errors: list[str]
    output_validation_retry_applied: bool
    workflow_output_status: str
    workflow_output_errors: list[str]
    adaptive_intervention_workflow_priority_summary: str | None
    adaptive_intervention_preserved_checkpoint: str | None
    adaptive_intervention_preserved_gate: str | None
    extractive_status: str = "disabled"
    extractive_error_code: str | None = None
    extractive_evidence_mode: str | None = None
    extractive_excerpt_count: int = 0
    reviewed_source_status: str = "not_requested"
    reviewed_source_error_code: str | None = None
    reviewed_source_quote_characters: int = 0
    generative_status: str = "disabled"
    generative_error_code: str | None = None
    generative_evidence_mode: str | None = None
    generative_analysis_characters: int = 0
    model_tool_loop_status: str = "disabled"
    model_tool_loop_error_code: str | None = None
    model_tool_loop_evidence_mode: str | None = None
    model_tool_loop_observation_count: int = 0
    model_tool_loop_analysis_characters: int = 0
    model_tool_loop_recall_characters: int = 0
    model_dialogue_status: str = "disabled"
    model_dialogue_error_code: str | None = None
    model_dialogue_evidence_mode: str | None = None
    model_dialogue_reply_characters: int = 0
    model_dialogue_recall_characters: int = 0


class SynthesisEngine:
    """Compose the final textual synthesis of the current flow."""

    name = "synthesis-engine"

    def __init__(
        self, *, inference_port=None, inference_model: str | None = None,
        inference_provider_id: str = "fixture", inference_evidence_mode: str = "fixture",
        generative_port=None, generative_model: str | None = None,
        generative_provider_id: str = "fixture", generative_evidence_mode: str = "fixture",
        generative_timeout_seconds: float = 30.0, generative_cancellation: Event | None = None,
        generative_clock=time.monotonic,
    ) -> None:
        if (inference_port is None) != (inference_model is None):
            raise ValueError("extractive_configuration_incomplete")
        self._inference_port = inference_port
        self._inference_model = inference_model
        self._inference_provider_id = inference_provider_id
        self._inference_evidence_mode = inference_evidence_mode
        if ((generative_port is None) != (generative_model is None)
                or (generative_port is not None and inference_port is not None)):
            raise ValueError("generative_configuration_incomplete")
        if (type(generative_timeout_seconds) not in {int, float}
                or not math.isfinite(generative_timeout_seconds)
                or not 0 < generative_timeout_seconds <= 120
                or not callable(generative_clock)
                or (generative_cancellation is not None
                    and not isinstance(generative_cancellation, Event))):
            raise ValueError("generative_configuration_invalid")
        self._generative_port = generative_port
        self._generative_model = generative_model
        self._generative_provider_id = generative_provider_id
        self._generative_evidence_mode = generative_evidence_mode
        self._generative_timeout = generative_timeout_seconds
        self._generative_cancellation = generative_cancellation
        self._generative_clock = generative_clock

    @staticmethod
    def _resolved_workflow_guidance(
        plan: DeliberativePlanContract,
    ) -> WorkflowRuntimeGuidance:
        policy = plan.workflow_policy_decision or resolve_workflow_policy(
            route_name=plan.primary_route,
            workflow_profile=plan.route_workflow_profile,
        )
        if policy.application_status != "applied":
            return workflow_runtime_guidance(None)
        return WorkflowRuntimeGuidance(
            planning_focus=policy.planning_focus,
            success_focus=policy.success_focus,
            semantic_memory_role=policy.semantic_memory_role,
            procedural_memory_role=policy.procedural_memory_role,
            response_focus=policy.response_focus,
            adaptive_intervention_priority=tuple(
                policy.adaptive_intervention_priority
            ),
        )

    @staticmethod
    def compose_open_loop_resume(plan: OpenLoopResumePlanContract) -> str:
        """Compose the governed human-facing close of an explicit resume."""

        work_item = plan.selected_work_item_ref or "nenhum work item estruturado"
        return (
            f"Loop retomado: {plan.loop_summary}. "
            f"Proxima acao: {plan.next_action_summary}. "
            f"Work item selecionado: {work_item}. "
            "A retomada nao executou ferramentas nem agendou trabalho."
        )

    def compose(self, synthesis_input: SynthesisInput) -> str:
        return self.compose_result(synthesis_input).response_text

    def compose_mission_progress_report(
        self,
        report_input: MissionProgressReportInput,
    ) -> MissionProgressReportContract:
        """Compose a bounded human report from canonical read-only state."""

        state = report_input.mission_state
        strategy = report_input.strategy
        experience = report_input.latest_experience
        reflection = report_input.latest_reflection
        mission_goal = self._progress_value(
            getattr(state, "mission_goal", None),
            default="mission state unavailable",
        )
        mission_status = self._enum_text(
            getattr(state, "mission_status", None),
            default="missing",
        )
        objective_status = self._progress_value(
            getattr(state, "objective_status", None),
            default="missing",
        )
        work_item_refs = self._unique_progress_values(
            list(getattr(state, "work_item_refs", []))
        )
        active_work_items = self._unique_progress_values(
            list(getattr(state, "active_work_items", []))
        )
        artifact_refs = self._unique_progress_values(
            [
                *list(getattr(state, "artifact_refs", [])),
                *list(getattr(state, "active_artifact_refs", [])),
            ]
        )
        open_checkpoint_refs = self._unique_progress_values(
            list(getattr(state, "open_checkpoint_refs", []))
        )
        milestone_refs = self._unique_progress_values(
            list(getattr(strategy, "milestone_refs", []))
        )
        risk_refs = self._unique_progress_values(
            [
                *list(getattr(state, "open_loops", [])),
                *list(getattr(strategy, "risk_refs", [])),
            ]
        )
        memory_influence_refs = self._unique_progress_values(
            report_input.memory_influence_refs
        )
        latest_experience_id = getattr(experience, "experience_id", None)
        latest_reflection_id = getattr(reflection, "reflection_id", None)
        learning_refs = self._unique_progress_values(
            [latest_experience_id, latest_reflection_id]
        )
        evidence_refs = self._unique_progress_values(
            [
                *report_input.evidence_refs,
                *list(getattr(strategy, "evidence_refs", [])),
                *list(getattr(experience, "evidence_refs", [])),
                *list(getattr(reflection, "evidence_refs", [])),
            ]
        )
        pending_decisions = self._unique_progress_values(
            report_input.pending_decisions
        )
        next_action_ref = getattr(state, "next_action_ref", None) or getattr(
            strategy,
            "next_action_ref",
            None,
        )
        report_status = self._mission_progress_status(
            state=state,
            mission_status=mission_status,
            objective_status=objective_status,
            pending_decisions=pending_decisions,
            open_checkpoint_refs=open_checkpoint_refs,
        )
        progress_summary = (
            f"status={report_status}; objective={objective_status}; "
            f"active_work_items={len(active_work_items)}/{len(work_item_refs)}; "
            f"artifacts={len(artifact_refs)}; "
            f"open_checkpoints={len(open_checkpoint_refs)}; "
            f"pending_decisions={len(pending_decisions)}; "
            f"next_action={self._progress_value(next_action_ref)}"
        )
        report_text = "\n".join(
            [
                f"Missao: {mission_goal}",
                (
                    f"Status: {report_status} (objetivo={objective_status}; "
                    f"missao={mission_status})."
                ),
                (
                    f"Progresso: {len(active_work_items)}/{len(work_item_refs)} "
                    f"work items ativos; {len(artifact_refs)} artefatos; "
                    f"{len(open_checkpoint_refs)} checkpoints abertos."
                ),
                f"Pendencias: {self._progress_list(pending_decisions)}.",
                f"Riscos: {self._progress_list(risk_refs)}.",
                (
                    "Memoria influente: "
                    f"{self._progress_list(memory_influence_refs)}."
                ),
                (
                    "Aprendizado: "
                    f"experience={self._progress_value(latest_experience_id)}; "
                    f"reflection={self._progress_value(latest_reflection_id)} "
                    f"({self._progress_value(getattr(reflection, 'reflection_status', None))})."
                ),
                (
                    "Estrategia: "
                    f"{self._progress_value(getattr(strategy, 'strategy_summary', None))}."
                ),
                f"Proxima acao: {self._progress_value(next_action_ref)}.",
            ]
        )
        report_key = self._progress_signal_value(
            f"{report_input.mission_id}-{report_input.generated_at}"
        )
        return MissionProgressReportContract(
            report_id=f"mission-progress-report://{report_key}",
            mission_id=MissionId(report_input.mission_id),
            report_status=report_status,
            progress_summary=progress_summary,
            report_text=report_text,
            mission_goal=mission_goal,
            mission_status=mission_status,
            objective_status=objective_status,
            generated_at=report_input.generated_at,
            work_item_refs=work_item_refs,
            active_work_items=active_work_items,
            artifact_refs=artifact_refs,
            open_checkpoint_refs=open_checkpoint_refs,
            milestone_refs=milestone_refs,
            risk_refs=risk_refs,
            memory_influence_refs=memory_influence_refs,
            learning_refs=learning_refs,
            evidence_refs=evidence_refs,
            pending_decisions=pending_decisions,
            latest_experience_id=(
                str(latest_experience_id) if latest_experience_id else None
            ),
            latest_experience_outcome=(
                str(getattr(experience, "outcome_status", None))
                if getattr(experience, "outcome_status", None)
                else None
            ),
            latest_reflection_id=(
                str(latest_reflection_id) if latest_reflection_id else None
            ),
            latest_reflection_status=(
                str(getattr(reflection, "reflection_status", None))
                if getattr(reflection, "reflection_status", None)
                else None
            ),
            operator_usefulness_status=report_input.operator_usefulness_status,
            next_action_ref=str(next_action_ref) if next_action_ref else None,
            memory_write_mode="read_only",
            autonomous_execution_allowed=False,
        )

    @staticmethod
    def _mission_progress_status(
        *,
        state: MissionStateContract | None,
        mission_status: str,
        objective_status: str,
        pending_decisions: list[str],
        open_checkpoint_refs: list[str],
    ) -> str:
        if state is None:
            return "unavailable"
        if objective_status == "blocked" or mission_status == "blocked":
            return "blocked"
        if pending_decisions or open_checkpoint_refs:
            return "needs_operator_decision"
        if objective_status == "completed" or mission_status == "completed":
            return "completed"
        return "in_progress"

    @staticmethod
    def _enum_text(value: object, *, default: str) -> str:
        resolved = getattr(value, "value", value)
        return SynthesisEngine._progress_value(resolved, default=default)

    @staticmethod
    def _progress_value(value: object, *, default: str = "none") -> str:
        if value in {None, ""}:
            return default
        return " ".join(str(value).replace("\r", " ").replace("\n", " ").split())[:500]

    @staticmethod
    def _unique_progress_values(values: list[object]) -> list[str]:
        unique: list[str] = []
        for value in values:
            if value in {None, ""}:
                continue
            text = SynthesisEngine._progress_value(value)
            if text not in unique:
                unique.append(text)
        return unique

    @staticmethod
    def _progress_list(values: list[str]) -> str:
        return ", ".join(values) if values else "none"

    @staticmethod
    def _progress_signal_value(value: str) -> str:
        return (
            value.strip().lower().replace(" ", "-").replace("/", "-").replace(":", "-")
        )

    def compose_result(self, synthesis_input: SynthesisInput) -> SynthesisResult:
        """Keep native synthesis sovereign; optionally append verified input excerpts."""
        native = self._annotate_reviewed_source(
            self._compose_native_result(synthesis_input), synthesis_input,
        )
        if getattr(synthesis_input, "model_dialogue_outcome", None) is not None:
            return self._compose_model_dialogue(native, synthesis_input)
        # Older input projections do not carry this opt-in extension.
        if getattr(synthesis_input, "model_tool_loop_outcome", None) is not None:
            return self._compose_tool_loop(native, synthesis_input)
        if self._generative_port is not None:
            return self._compose_generative(native, synthesis_input)
        if self._inference_port is None:
            return native
        plan = synthesis_input.deliberative_plan
        if (synthesis_input.extractive_context is None
                or synthesis_input.governance_decision.decision != PermissionDecision.ALLOW
                or native.output_validation_status != "coherent"
                or native.workflow_output_errors
                or native.workflow_output_status not in {"coherent", "not_applicable"}
                or synthesis_input.operation_result is not None
                or synthesis_input.intent != "analysis"
                or plan is None or plan.requires_human_validation
                or plan.adapter_action_request is not None
                or plan.autonomy_human_confirmation_required
                or plan.autonomy_confirmation_mode not in {"not_required", "bounded_autonomy"}
                or plan.capability_decision_authorization_status == "clarification_required"
                or plan.primary_route == "clarification"
                or synthesis_input.objective_status not in {None, "active", "ready"}
                or plan.objective_status not in {None, "active", "ready"}
                or plan.request_confirmation_mode not in {"not_required", "bounded_autonomy"}):
            return replace(
                native, extractive_status="withheld", extractive_error_code="scope_denied",
            )
        outcome = select_input_excerpts(
            self._inference_port, model=self._inference_model,
            context=synthesis_input.extractive_context,
            expected_provider_id=self._inference_provider_id,
            expected_evidence_mode=self._inference_evidence_mode,
        )
        return replace(
            native,
            response_text=(native.response_text + "\n\n" + outcome.render()
                           if outcome.status == "accepted" else native.response_text),
            extractive_status=outcome.status, extractive_error_code=outcome.error_code,
            extractive_evidence_mode=outcome.evidence_mode,
            extractive_excerpt_count=len(outcome.excerpts),
        )

    @staticmethod
    def _generative_eligible(native, value):
        return SynthesisEngine._model_text_eligible(native, value, {"analysis"})

    @staticmethod
    def _model_text_eligible(native, value, intents):
        plan = value.deliberative_plan
        return (
            value.extractive_context is not None
            and value.governance_decision.decision == PermissionDecision.ALLOW
            and value.intent in intents
            and native.output_validation_status == "coherent"
            and not native.output_validation_errors
            and not native.workflow_output_errors
            and native.workflow_output_status in {"coherent", "not_applicable"}
            and value.operation_result is None
            and not value.specialist_contributions
            and plan is not None
            and plan.capability_decision_selected_mode == "core_guidance_only"
            # core_reasoning is the native cognition selection, not a tool or
            # effect adapter. Preserve it rather than rewriting the Core plan.
            and set(plan.capability_decision_selected_capabilities) <= {"core_reasoning"}
            and not plan.requires_human_validation
            and plan.adapter_action_request is None
            and not plan.autonomy_human_confirmation_required
            and plan.autonomy_confirmation_mode == "not_required"
            and plan.request_confirmation_mode in {"not_required", "bounded_autonomy"}
            and plan.capability_decision_authorization_status != "clarification_required"
            and plan.primary_route != "clarification"
            and value.objective_status in {None, "active", "ready"}
            and plan.objective_status in {None, "active", "ready"}
        )

    def model_tool_loop_eligible(self, value: SynthesisInput) -> bool:
        """Pure native preflight; no model or tool is invoked by this check."""
        if self._inference_port is not None or self._generative_port is not None:
            return False
        native = self._annotate_reviewed_source(self._compose_native_result(value), value)
        if getattr(value, "adaptive_readonly", False) is True:
            return (value.reviewed_knowledge is None
                    and self._model_text_eligible(native, value, {"general_assistance"}))
        return self._generative_eligible(native, value)

    def model_dialogue_eligible(self, value: SynthesisInput) -> bool:
        """Conversation never reclassifies execution, analysis or clarification."""
        if self._inference_port is not None or self._generative_port is not None:
            return False
        native = self._annotate_reviewed_source(self._compose_native_result(value), value)
        return (value.reviewed_knowledge is None
                and self._model_text_eligible(native, value, {"general_assistance"}))

    def _compose_model_dialogue(self, native, value):
        """Publish only a bounded untrusted annex, with USER attribution rechecked."""
        outcome = value.model_dialogue_outcome

        def reject(code, status="refused"):
            return replace(native, model_dialogue_status=status, model_dialogue_error_code=code)

        if (type(outcome) is not DialogueOutcome or type(outcome.status) is not str
                or outcome.status not in {
                    "completed", "withheld", "refused", "failed", "cancelled", "timed_out",
                }):
            return reject("invalid_outcome")
        if outcome.status != "completed":
            return reject(outcome.error_code, outcome.status)

        def publication_refusal():
            try:
                code = (value.model_dialogue_guard() if callable(value.model_dialogue_guard)
                        else "publication_guard_missing")
            except Exception:
                code = "context_changed"
            if code is None:
                return None
            if code not in {
                "cancelled", "timed_out", "context_changed", "publication_guard_missing",
            }:
                code = "context_changed"
            return reject(code, code if code in {"cancelled", "timed_out"} else "refused")

        refused = publication_refusal()
        if refused is not None:
            return refused
        if (value.model_tool_loop_outcome is not None or not self.model_dialogue_eligible(value)):
            return reject("scope_denied", "withheld")
        try:
            if (outcome.error_code is not None or type(outcome.reply) is not str
                    or not 1 <= len(outcome.reply) <= 4000 or not outcome.reply.strip()
                    or "\x00" in outcome.reply or type(outcome.evidence_mode) is not str
                    or outcome.evidence_mode not in {"fixture", "injected_transport", "live"}
                    or outcome.recall_context is None
                    or outcome.recall_context.query != value.extractive_context.content):
                return reject("invalid_outcome")
            recalled = render_recall(outcome.recall_result, outcome.recall_context)
            rendered = (GENERATIVE_ANALYSIS_MARKER + "Dialogue reply: " + _literal(outcome.reply)
                        + "\nConversation recall: " + _literal(recalled)
                        + "\nScope: conversation_only; no tools or external actions.")
            refused = publication_refusal()
            if refused is not None:
                return refused
            if render_recall(outcome.recall_result, outcome.recall_context) != recalled:
                return reject("invalid_conversation_recall")
            return replace(native, response_text=native.response_text + "\n\n" + rendered,
                           model_dialogue_status="completed",
                           model_dialogue_evidence_mode=outcome.evidence_mode,
                           model_dialogue_reply_characters=len(outcome.reply),
                           model_dialogue_recall_characters=len(recalled))
        except Exception:
            return reject("invalid_outcome")

    def _compose_tool_loop(self, native, value):
        """Only native synthesis publishes a validated, explicitly untrusted annex."""
        outcome = value.model_tool_loop_outcome

        def reject(code, status="refused"):
            return replace(native, model_tool_loop_status=status, model_tool_loop_error_code=code)

        if type(outcome) is not ToolLoopOutcome:
            return reject("invalid_outcome")
        partial = (
            getattr(value, "adaptive_readonly", False) is True
            and outcome.status == "partial" and outcome.error_code == "report_gap"
        )
        if not partial and outcome.status not in {
            "completed", "withheld", "refused", "failed", "cancelled", "timed_out",
        }:
            return reject("invalid_outcome")
        if not partial and outcome.status != "completed":
            return reject(outcome.error_code, outcome.status)

        def publication_refusal():
            try:
                code = (value.model_tool_loop_guard() if callable(value.model_tool_loop_guard)
                        else "publication_guard_missing")
            except Exception:
                code = "context_changed"
            if code is None:
                return None
            if code not in {
                "cancelled", "timed_out", "context_changed", "publication_guard_missing",
            }:
                code = "context_changed"
            return reject(code, code if code in {"cancelled", "timed_out"} else "refused")

        refused = publication_refusal()
        if refused is not None:
            return refused
        if not self.model_tool_loop_eligible(value):
            return reject("scope_denied", "withheld")
        try:
            recall_context = getattr(outcome, "recall_context", None)
            recall_result = getattr(outcome, "recall_result", None)
            if (recall_context is None) != (recall_result is None):
                return reject("invalid_conversation_recall")
            recalled = None
            if recall_context is not None:
                # Attribution is revalidated at the sovereign publication boundary.
                # It proves a USER span occurred, not relevance, truth or permission.
                try:
                    recalled = render_recall(recall_result, recall_context)
                except Exception:
                    return reject("invalid_conversation_recall")
                if not 1 <= len(recalled) <= 8192:
                    return reject("invalid_conversation_recall")
            observations = {item.call_id: item for item in outcome.observations}
            if (not 1 <= len(observations) <= 3
                    or len(observations) != len(outcome.observations)
                    or type(outcome.analysis) is not str
                    or not outcome.analysis.strip() or len(outcome.analysis) > 4000
                    or not 1 <= len(outcome.citations) <= 4
                    or outcome.evidence_mode not in {"fixture", "injected_transport", "live"}
                    or any(c.call_id not in observations or not c.quote.strip()
                           or len(c.quote) > 512 or c.quote not in observations[c.call_id].text
                           for c in outcome.citations)):
                return reject("invalid_outcome")
            # The existing marker also strips this annex from Planning recall.
            # JSON-literal escaping prevents model prose becoming active links,
            # HTML or other rendered commands. It does not prove semantic truth.
            rendered = GENERATIVE_ANALYSIS_MARKER + "Analysis: " + _literal(outcome.analysis)
            for citation in outcome.citations:
                rendered += "\nSelected report: " + _literal(
                    observations[citation.call_id].resource_id,
                )
                rendered += "\nObserved quote: " + _literal(citation.quote)
            if recalled is not None:
                rendered += "\nConversation recall: " + _literal(recalled)
            refused = publication_refusal()
            if refused is not None:
                return refused
            if (getattr(outcome, "recall_context", None) is not recall_context
                    or getattr(outcome, "recall_result", None) is not recall_result):
                return reject("invalid_conversation_recall")
            if recalled is not None:
                try:
                    if render_recall(recall_result, recall_context) != recalled:
                        return reject("invalid_conversation_recall")
                except Exception:
                    return reject("invalid_conversation_recall")
            return replace(
                native, response_text=native.response_text + "\n\n" + rendered,
                model_tool_loop_status=outcome.status,
                model_tool_loop_error_code=outcome.error_code,
                model_tool_loop_evidence_mode=outcome.evidence_mode,
                model_tool_loop_observation_count=len(observations),
                model_tool_loop_analysis_characters=len(outcome.analysis),
                model_tool_loop_recall_characters=len(recalled) if recalled is not None else 0,
            )
        except Exception:
            return reject("invalid_outcome")

    def _compose_generative(self, native, value):
        """One untrusted analysis attempt; no routing, authority or memory side channel."""
        def reject(code, status="rejected"):
            return replace(native, generative_status=status, generative_error_code=code)

        if not self._generative_eligible(native, value):
            return reject("scope_denied", "withheld")
        try:
            last_clock = None

            def bounded_clock():
                nonlocal last_clock
                now = self._generative_clock()
                if (type(now) not in {int, float} or not math.isfinite(now)
                        or (last_clock is not None and now < last_clock)):
                    raise ValueError("invalid_clock")
                last_clock = now
                return now

            started = bounded_clock()
            if type(started) not in {int, float} or not math.isfinite(started):
                return reject("invalid_clock")
            source = None
            if value.reviewed_knowledge is not None:
                if native.reviewed_source_status != "quoted_for_review":
                    return reject("reviewed_source_invalid", "withheld")
                source = validate_context(
                    value.reviewed_knowledge, binding=value.reviewed_knowledge_binding,
                    query=value.reviewed_knowledge_query, as_of=datetime.now(UTC).isoformat(),
                )
            source_fingerprint = context_fingerprint(source) if source is not None else None
            current = value.extractive_context
            input_snapshot = (current.request_id, current.content)
            context = GenerativeContext(
                current.request_id, current.content,
                source_ref=source.source.source_ref if source else None,
                quote=source.quote if source else None,
            )
            prepared = bounded_clock()
            if (type(prepared) not in {int, float} or not math.isfinite(prepared)
                    or prepared < started):
                return reject("invalid_clock")
            remaining = self._generative_timeout - (prepared - started)
            if remaining <= 0:
                return reject("timed_out")
            outcome = analyze_input(
                self._generative_port, model=self._generative_model, context=context,
                timeout_seconds=remaining,
                cancellation=self._generative_cancellation, clock=bounded_clock,
                expected_provider_id=self._generative_provider_id,
                expected_evidence_mode=self._generative_evidence_mode,
            )
            if outcome.status != "accepted":
                return reject(outcome.error_code)
            # A cooperative provider cannot change the eligible turn or source
            # while its proposal is being validated. Rejected text is never kept.
            if (not self._generative_eligible(native, value)
                    or (value.extractive_context.request_id, value.extractive_context.content)
                    != input_snapshot):
                return reject("context_changed")
            if source is not None:
                rechecked = validate_context(
                    value.reviewed_knowledge, binding=value.reviewed_knowledge_binding,
                    query=value.reviewed_knowledge_query, as_of=datetime.now(UTC).isoformat(),
                )
                if context_fingerprint(rechecked) != source_fingerprint:
                    return reject("context_changed")
            if (self._generative_cancellation is not None
                    and self._generative_cancellation.is_set()):
                return reject("cancelled")
            finished = bounded_clock()
            if (type(finished) not in {int, float} or not math.isfinite(finished)
                    or finished < prepared):
                return reject("invalid_clock")
            if finished - started >= self._generative_timeout:
                return reject("timed_out")
            if (self._generative_cancellation is not None
                    and self._generative_cancellation.is_set()):
                return reject("cancelled")
            # Final callbacks are cooperative extension points as well. Check
            # the bindings after them, not merely before the final clock read.
            if (not self._generative_eligible(native, value)
                    or (value.extractive_context.request_id, value.extractive_context.content)
                    != input_snapshot):
                return reject("context_changed")
            if source is None:
                if value.reviewed_knowledge is not None:
                    return reject("context_changed")
            else:
                rechecked = validate_context(
                    value.reviewed_knowledge, binding=value.reviewed_knowledge_binding,
                    query=value.reviewed_knowledge_query, as_of=datetime.now(UTC).isoformat(),
                )
                if context_fingerprint(rechecked) != source_fingerprint:
                    return reject("context_changed")
            return replace(
                native, response_text=native.response_text + "\n\n" + outcome.render(),
                generative_status="accepted", generative_evidence_mode=outcome.evidence_mode,
                generative_analysis_characters=outcome.analysis_character_count,
            )
        except Exception:
            return reject("inference_unavailable")

    @staticmethod
    def _annotate_reviewed_source(native, synthesis_input):
        """Append only exact untrusted data, never an answer/authority from the source.

        A deferred native response stays deferred. The literal excerpt is for
        local review, not execution or factual grounding; BLOCK withholds it.
        """
        context = getattr(synthesis_input, "reviewed_knowledge", None)
        if context is None:
            return native
        plan = synthesis_input.deliberative_plan
        assessment = synthesis_input.knowledge_evidence_governance
        # A governed deferral deliberately does not emit completed workflow
        # clauses. A literal review annotation must not invent those clauses or
        # repair their status. Other workflow failures still withhold the data.
        deferred_missing_clauses = (
            synthesis_input.governance_decision.decision
            == PermissionDecision.DEFER_FOR_VALIDATION
            and native.workflow_output_status == "partial"
            and bool(native.workflow_output_errors)
            and all(error in {
                "missing_clause:workflow_profile", "missing_clause:workflow_checkpoint",
                "missing_clause:workflow_response_focus",
                "missing_clause:workflow_gate", "missing_clause:workflow_deliverable",
                "missing_clause:workflow_telemetry_focus",
            } for error in native.workflow_output_errors)
        )
        if (synthesis_input.intent != "analysis" or plan is None
                or synthesis_input.governance_decision.decision not in {
                    PermissionDecision.ALLOW, PermissionDecision.DEFER_FOR_VALIDATION,
                }
                or native.output_validation_status != "coherent"
                or native.output_validation_errors
                or (native.workflow_output_errors and not deferred_missing_clauses)
                or (native.workflow_output_status not in {"coherent", "not_applicable"}
                    and not deferred_missing_clauses)
                or synthesis_input.operation_result is not None
                or plan.adapter_action_request is not None
                or synthesis_input.reviewed_knowledge_binding is None
                or synthesis_input.reviewed_knowledge_query is None
                or assessment is None or assessment.request_decision_mutation_allowed
                or assessment.automatic_promotion_allowed or assessment.core_mutation_allowed
                or assessment.use_mode not in {
                    "qualified_grounding", "bounded_grounding", "do_not_assert_as_verified",
                    "historical_context_only",
                }):
            return replace(native, reviewed_source_status="withheld",
                           reviewed_source_error_code="scope_denied")
        try:
            snapshot = validate_context(
                context, binding=synthesis_input.reviewed_knowledge_binding,
                query=synthesis_input.reviewed_knowledge_query,
                as_of=datetime.now(UTC).isoformat(),
            )
            if snapshot.source.source_ref not in assessment.source_refs:
                raise ValueError()
            rendered = render_reviewed_evidence(snapshot)
            validate_context(snapshot, as_of=datetime.now(UTC).isoformat())
            return replace(
                native, response_text=native.response_text + "\n\n" + rendered,
                reviewed_source_status="quoted_for_review",
                reviewed_source_quote_characters=len(snapshot.quote),
            )
        except Exception:
            return replace(native, reviewed_source_status="refused",
                           reviewed_source_error_code="invalid_reviewed_knowledge")

    def _compose_native_result(self, synthesis_input: SynthesisInput) -> SynthesisResult:
        """Create a response that reflects identity, context, and outcome."""

        response_text = self._compose_raw_response(synthesis_input)
        response_text = self._append_workflow_lifecycle_provenance(
            response_text,
            synthesis_input=synthesis_input,
        )
        validation_errors = self._validate_output(response_text)
        (
            adaptive_intervention_summary,
            adaptive_intervention_checkpoint,
            adaptive_intervention_gate,
        ) = self._adaptive_intervention_workflow_priority_details(synthesis_input)
        workflow_output_status, workflow_output_errors = self._assess_workflow_output(
            response_text,
            synthesis_input=synthesis_input,
        )
        if not validation_errors:
            return SynthesisResult(
                response_text=response_text,
                output_validation_status="coherent",
                output_validation_errors=[],
                output_validation_retry_applied=False,
                workflow_output_status=workflow_output_status,
                workflow_output_errors=workflow_output_errors,
                adaptive_intervention_workflow_priority_summary=(
                    adaptive_intervention_summary
                ),
                adaptive_intervention_preserved_checkpoint=(
                    adaptive_intervention_checkpoint
                ),
                adaptive_intervention_preserved_gate=adaptive_intervention_gate,
            )

        repaired_response = self._repair_output(
            response_text,
            synthesis_input=synthesis_input,
            errors=validation_errors,
        )
        repaired_errors = self._validate_output(repaired_response)
        repaired_workflow_status, repaired_workflow_errors = self._assess_workflow_output(
            repaired_response,
            synthesis_input=synthesis_input,
        )
        repaired_status = "repaired" if not repaired_errors else "invalid"
        return SynthesisResult(
            response_text=repaired_response,
            output_validation_status=repaired_status,
            output_validation_errors=(
                list(validation_errors)
                if repaired_status == "repaired"
                else list(repaired_errors)
            ),
            output_validation_retry_applied=True,
            workflow_output_status=repaired_workflow_status,
            workflow_output_errors=repaired_workflow_errors,
            adaptive_intervention_workflow_priority_summary=adaptive_intervention_summary,
            adaptive_intervention_preserved_checkpoint=adaptive_intervention_checkpoint,
            adaptive_intervention_preserved_gate=adaptive_intervention_gate,
        )

    def _compose_raw_response(self, synthesis_input: SynthesisInput) -> str:
        """Create the raw response before output validation/recovery."""

        if synthesis_input.governance_decision.decision in {
            PermissionDecision.BLOCK,
            PermissionDecision.DEFER_FOR_VALIDATION,
        }:
            return self._compose_governed_response(synthesis_input)

        plan = synthesis_input.deliberative_plan
        if not plan:
            return (
                "Leitura do objetivo: manter a orientacao executiva dentro do "
                "escopo controlado do v1."
            )

        parts: list[str] = []
        continuity_line = self._continuity_line(synthesis_input)
        if continuity_line:
            parts.append(f"Continuidade ativa: {continuity_line}.")
        parts.extend(
            [
                f"Leitura do objetivo: {plan.goal}.",
                f"Julgamento: {self._judgment_line(synthesis_input)}.",
                f"Recomendacao: {self._recommendation_line(synthesis_input)}.",
            ]
        )
        adaptive_intervention_line = self._adaptive_intervention_workflow_priority_line(
            synthesis_input
        )
        if adaptive_intervention_line:
            parts.append(f"Intervencao adaptativa: {adaptive_intervention_line}.")
        artifact_line = self._procedural_artifact_line(synthesis_input)
        if artifact_line:
            parts.append(f"Artefato procedural: {artifact_line}.")
        objective_line = self._objective_state_line(synthesis_input)
        if objective_line:
            parts.append(f"Estado do objetivo: {objective_line}.")
        long_horizon_line = self._long_horizon_goal_strategy_line(synthesis_input)
        if long_horizon_line:
            parts.append(f"Estrategia de horizonte longo: {long_horizon_line}.")
        semantic_memory_line = self._semantic_memory_evidence_line(synthesis_input)
        if semantic_memory_line:
            parts.append(f"Memoria semantica: {semantic_memory_line}.")
        memory_policy_line = self._memory_influence_policy_line(synthesis_input)
        if memory_policy_line:
            parts.append(f"Politica causal de memoria: {memory_policy_line}.")
        reflection_line = self._reflection_influence_line(synthesis_input)
        if reflection_line:
            parts.append(f"Reflexao aplicada: {reflection_line}.")
        reviewed_learning_line = self._reviewed_learning_influence_line(
            synthesis_input
        )
        if reviewed_learning_line:
            parts.append(f"Aprendizado revisado: {reviewed_learning_line}.")
        knowledge_evidence_line = self._knowledge_evidence_line(synthesis_input)
        if knowledge_evidence_line:
            parts.append(f"Conhecimento: {knowledge_evidence_line}.")
        limitation = self._limitation_line(synthesis_input)
        if limitation:
            parts.append(f"Limite atual: {limitation}.")
        operational_result = self._operational_line(synthesis_input)
        if operational_result:
            parts.append(f"Resultado operacional: {operational_result}.")
        return " ".join(parts)

    @staticmethod
    def _validate_output(response_text: str) -> list[str]:
        errors: list[str] = []
        if not response_text.strip():
            errors.append("empty_response")
        if "Leitura do objetivo:" not in response_text:
            errors.append("missing_clause:goal_read")
        if "Julgamento:" not in response_text:
            errors.append("missing_clause:judgment")
        if "Recomendacao:" not in response_text:
            errors.append("missing_clause:recommendation")
        return errors

    def _repair_output(
        self,
        response_text: str,
        *,
        synthesis_input: SynthesisInput,
        errors: list[str],
    ) -> str:
        plan = synthesis_input.deliberative_plan
        goal_line = self._goal_line(synthesis_input)
        if plan is not None:
            recommendation = (
                f"{self._recommendation_line(synthesis_input)}; manter framing governado "
                "enquanto o output e recomposto"
            )
        else:
            recommendation = (
                "manter framing governado e recompor a resposta a partir do ultimo "
                "plano coerente"
            )
        judgment = (
            "o output inicial nao preservou o contrato minimo de resposta e foi "
            "recomposto em modo seguro"
        )
        if response_text.strip():
            judgment = f"{judgment}; falhas detectadas: {', '.join(errors)}"
        repaired = (
            f"Leitura do objetivo: {goal_line}. "
            f"Julgamento: {judgment}. "
            f"Recomendacao: {recommendation}"
        )
        adaptive_intervention_line = self._adaptive_intervention_workflow_priority_line(
            synthesis_input
        )
        if adaptive_intervention_line:
            repaired = (
                f"{repaired}. Intervencao adaptativa: {adaptive_intervention_line}"
            )
        limitation = self._limitation_line(synthesis_input)
        if limitation:
            repaired = f"{repaired}. Limite atual: {limitation}"
        return self._append_workflow_lifecycle_provenance(
            repaired,
            synthesis_input=synthesis_input,
        )

    @staticmethod
    def _append_workflow_lifecycle_provenance(
        response_text: str,
        *,
        synthesis_input: SynthesisInput,
    ) -> str:
        plan = synthesis_input.deliberative_plan
        lifecycle = plan.workflow_lifecycle_transition if plan is not None else None
        if lifecycle is None:
            return response_text
        active_version_clause = f"versao ativa: {lifecycle.active_version_ref}"
        if active_version_clause in response_text:
            return response_text
        return (
            f"{response_text}; versao ativa: {lifecycle.active_version_ref}; "
            f"transicao de workflow: {lifecycle.transition_id}"
        )

    def _assess_workflow_output(
        self,
        response_text: str,
        *,
        synthesis_input: SynthesisInput,
    ) -> tuple[str, list[str]]:
        plan = synthesis_input.deliberative_plan
        if plan is None or not plan.route_workflow_profile:
            return ("not_applicable", [])
        if (
            plan.workflow_policy_decision is not None
            and plan.workflow_policy_decision.application_status != "applied"
        ):
            return ("not_applicable", [])
        errors = self._validate_workflow_output(
            response_text,
            synthesis_input=synthesis_input,
        )
        if not errors:
            return ("coherent", [])
        if any(error.startswith("mismatched_clause:") for error in errors):
            return ("misaligned", errors)
        return ("partial", errors)

    def _validate_workflow_output(
        self,
        response_text: str,
        *,
        synthesis_input: SynthesisInput,
    ) -> list[str]:
        plan = synthesis_input.deliberative_plan
        if plan is None or not plan.route_workflow_profile:
            return []
        guidance = self._resolved_workflow_guidance(plan)
        errors: list[str] = []
        workflow_label = self._present_contract_label(plan.route_workflow_profile)
        if workflow_label:
            errors.extend(
                self._validate_expected_clause(
                    response_text,
                    clause_name="workflow_profile",
                    clause_prefix="workflow ativo:",
                    expected_value=workflow_label,
                )
            )
        lifecycle = plan.workflow_lifecycle_transition
        if lifecycle is not None:
            errors.extend(
                self._validate_expected_clause(
                    response_text,
                    clause_name="workflow_active_version",
                    clause_prefix="versao ativa:",
                    expected_value=lifecycle.active_version_ref,
                )
            )
        response_focus = self._present_contract_label(guidance.response_focus)
        if response_focus:
            errors.extend(
                self._validate_expected_clause(
                    response_text,
                    clause_name="workflow_response_focus",
                    clause_prefix="foco final:",
                    expected_value=response_focus,
                )
            )
        workflow_checkpoint = self._present_contract_label(
            plan.route_workflow_checkpoints[0] if plan.route_workflow_checkpoints else None
        )
        if workflow_checkpoint:
            errors.extend(
                self._validate_expected_clause(
                    response_text,
                    clause_name="workflow_checkpoint",
                    clause_prefix="checkpoint ativo:",
                    expected_value=workflow_checkpoint,
                )
            )
        workflow_decision = self._present_contract_label(
            plan.route_workflow_decision_points[0]
            if plan.route_workflow_decision_points
            else None
        )
        if workflow_decision:
            errors.extend(
                self._validate_expected_clause(
                    response_text,
                    clause_name="workflow_gate",
                    clause_prefix="gate governado:",
                    expected_value=workflow_decision,
                )
            )
        adaptive_intervention_line = self._adaptive_intervention_workflow_priority_line(
            synthesis_input
        )
        if adaptive_intervention_line:
            errors.extend(
                self._validate_expected_clause(
                    response_text,
                    clause_name="adaptive_intervention_workflow_priority",
                    clause_prefix="Intervencao adaptativa:",
                    expected_value=adaptive_intervention_line,
                )
            )
        expected_deliverable = self._present_contract_label(
            plan.route_expected_deliverables[0] if plan.route_expected_deliverables else None
        )
        if expected_deliverable:
            errors.extend(
                self._validate_expected_clause(
                    response_text,
                    clause_name="workflow_deliverable",
                    clause_prefix="entrega esperada:",
                    expected_value=expected_deliverable,
                )
            )
        telemetry_focus = self._present_contract_label(
            plan.route_telemetry_focus[0] if plan.route_telemetry_focus else None
        )
        if telemetry_focus:
            errors.extend(
                self._validate_expected_clause(
                    response_text,
                    clause_name="workflow_telemetry_focus",
                    clause_prefix="foco de leitura:",
                    expected_value=telemetry_focus,
                )
            )
        return errors

    @staticmethod
    def _validate_expected_clause(
        response_text: str,
        *,
        clause_name: str,
        clause_prefix: str,
        expected_value: str,
    ) -> list[str]:
        expected_clause = f"{clause_prefix} {expected_value}"
        if expected_clause in response_text:
            return []
        if clause_prefix in response_text:
            return [f"mismatched_clause:{clause_name}"]
        return [f"missing_clause:{clause_name}"]

    @staticmethod
    def _procedural_artifact_line(synthesis_input: SynthesisInput) -> str | None:
        plan = synthesis_input.deliberative_plan
        status = (
            synthesis_input.procedural_artifact_status
            or (plan.procedural_artifact_status if plan is not None else None)
        )
        artifact_ref = (
            synthesis_input.procedural_artifact_ref
            or (plan.procedural_artifact_ref if plan is not None else None)
        )
        if status in {None, "not_applicable"} or not artifact_ref:
            return None
        summary = (
            synthesis_input.procedural_artifact_summary
            or (plan.procedural_artifact_summary if plan is not None else None)
            or "procedimento guiado consolidado"
        )
        return f"{status} ({artifact_ref}) | {summary}"

    @classmethod
    def _objective_state_line(cls, synthesis_input: SynthesisInput) -> str | None:
        has_objective_state = any(
            [
                synthesis_input.project_ref,
                synthesis_input.objective_ref,
                synthesis_input.work_item_refs,
                synthesis_input.checkpoint_refs,
                synthesis_input.artifact_refs,
                synthesis_input.objective_status,
                synthesis_input.next_action_ref,
            ]
        )
        if not has_objective_state:
            return None

        status = cls._safe_operational_value(
            synthesis_input.objective_status or "active"
        )
        objective_ref = cls._safe_operational_value(synthesis_input.objective_ref)
        next_action_ref = cls._safe_operational_value(synthesis_input.next_action_ref)
        work_item_ref = cls._first_safe_ref(synthesis_input.work_item_refs)
        checkpoint_ref = cls._first_safe_ref(synthesis_input.checkpoint_refs)
        artifact_ref = cls._first_safe_ref(synthesis_input.artifact_refs) or (
            cls._safe_operational_value(synthesis_input.procedural_artifact_ref)
        )
        decision_pending = cls._objective_decision_pending_clause(status)

        parts = [f"status {status}"]
        if objective_ref:
            parts.insert(0, f"objetivo {objective_ref}")
        if next_action_ref:
            parts.append(f"proxima acao {next_action_ref}")
        if decision_pending:
            parts.append(decision_pending)
        if artifact_ref:
            parts.append(f"artefato relevante {artifact_ref}")
        if work_item_ref:
            parts.append(f"work item ativo {work_item_ref}")
        if checkpoint_ref:
            parts.append(f"checkpoint aberto {checkpoint_ref}")
        return "; ".join(parts)

    @staticmethod
    def _objective_decision_pending_clause(status: str | None) -> str | None:
        if status == "requires_operator_decision":
            return "decisao pendente validar direcao do operador"
        if status == "paused":
            return "decisao pendente retomar ou redefinir proxima acao"
        if status == "blocked":
            return "decisao pendente remover bloqueio antes de prosseguir"
        return None

    @classmethod
    def _long_horizon_goal_strategy_line(
        cls,
        synthesis_input: SynthesisInput,
    ) -> str | None:
        has_long_horizon_state = any(
            [
                synthesis_input.objective_ref,
                synthesis_input.work_item_refs,
                synthesis_input.checkpoint_refs,
                synthesis_input.artifact_refs,
                synthesis_input.next_action_ref,
            ]
        )
        if not has_long_horizon_state:
            return None

        next_action_ref = cls._safe_operational_value(synthesis_input.next_action_ref)
        work_item_ref = cls._first_safe_ref(synthesis_input.work_item_refs)
        checkpoint_ref = cls._first_safe_ref(synthesis_input.checkpoint_refs)
        artifact_ref = cls._first_safe_ref(synthesis_input.artifact_refs)
        objective_ref = cls._safe_operational_value(synthesis_input.objective_ref)
        parts = ["modo read_only_no_scheduler"]
        if objective_ref:
            parts.append(f"ancora objetivo {objective_ref}")
        if work_item_ref:
            parts.append(f"marco {work_item_ref}")
        if checkpoint_ref:
            parts.append(f"evidencia {checkpoint_ref}")
        if artifact_ref:
            parts.append(f"artefato {artifact_ref}")
        if next_action_ref:
            parts.append(f"proxima acao auditavel {next_action_ref}")
        else:
            parts.append("proxima acao pendente de decisao humana")
        parts.append("sem scheduler autonomo")
        return "; ".join(parts)

    @classmethod
    def _reflection_influence_line(
        cls,
        synthesis_input: SynthesisInput,
    ) -> str | None:
        status = synthesis_input.reflection_influence_status
        if status != "applied":
            return None
        if not cls._memory_policy_allows_refs(
            synthesis_input,
            synthesis_input.reflection_influence_refs,
        ):
            return None
        summary = cls._safe_operational_value(
            synthesis_input.reflection_influence_summary
        )
        ref = cls._first_safe_ref(synthesis_input.reflection_influence_refs)
        parts = [f"status {status}"]
        if ref:
            parts.append(f"ref {ref}")
        if summary:
            parts.append(summary)
        parts.append("sem promocao automatica")
        return "; ".join(parts)

    @classmethod
    def _reviewed_learning_influence_line(
        cls,
        synthesis_input: SynthesisInput,
    ) -> str | None:
        status = synthesis_input.reviewed_learning_influence_status
        if status != "applied":
            return None
        if not cls._memory_policy_allows_refs(
            synthesis_input,
            synthesis_input.reviewed_learning_influence_refs,
        ):
            return None
        summary = cls._safe_operational_value(
            synthesis_input.reviewed_learning_influence_summary
        )
        ref = cls._first_safe_ref(synthesis_input.reviewed_learning_influence_refs)
        reason = cls._safe_operational_value(
            synthesis_input.reviewed_learning_influence_reason
        )
        parts = [f"status {status}"]
        if ref:
            parts.append(f"ref {ref}")
        if summary:
            parts.append(summary)
        if reason:
            parts.append(f"motivo {reason}")
        parts.append("sem promocao automatica")
        return "; ".join(parts)

    @classmethod
    def _semantic_memory_evidence_line(
        cls,
        synthesis_input: SynthesisInput,
    ) -> str | None:
        plan = synthesis_input.deliberative_plan
        if plan is None:
            return None
        anchor_ref = cls._first_safe_ref(
            synthesis_input.semantic_memory_anchor_refs
            or plan.semantic_memory_anchor_refs
        )
        evidence_ref = cls._first_safe_ref(
            synthesis_input.semantic_memory_evidence_refs
            or plan.semantic_memory_evidence_refs
        )
        use_reason = cls._safe_operational_value(
            synthesis_input.semantic_memory_use_reason
            or plan.semantic_memory_use_reason
        )
        non_use_reason = cls._safe_operational_value(
            synthesis_input.semantic_memory_non_use_reason
            or plan.semantic_memory_non_use_reason
        )
        if not any([anchor_ref, evidence_ref, use_reason, non_use_reason]):
            return None
        status = "used" if use_reason else "not_used"
        parts = [f"status {status}"]
        if anchor_ref:
            parts.append(f"anchor {anchor_ref}")
        if evidence_ref:
            parts.append(f"evidence {evidence_ref}")
        if use_reason:
            parts.append(f"motivo {use_reason}")
        if non_use_reason:
            parts.append(f"motivo_nao_uso {non_use_reason}")
        parts.append("auditavel")
        return "; ".join(parts)

    @classmethod
    def _memory_influence_policy_line(
        cls,
        synthesis_input: SynthesisInput,
    ) -> str | None:
        plan = synthesis_input.deliberative_plan
        decision = plan.memory_influence_policy_decision if plan else None
        if decision is None or decision.decision_status == "not_applicable":
            return None
        selected = cls._first_safe_ref(decision.selected_refs)
        ignored = cls._first_safe_ref(decision.ignored_refs)
        priority = cls._safe_operational_value(
            ">".join(decision.priority_order)
        )
        non_use = cls._safe_operational_value(decision.non_use_reasons)
        parts = [f"status {decision.decision_status}"]
        if priority:
            parts.append(f"prioridade {priority}")
        if selected:
            parts.append(f"usado {selected}")
            freshness = cls._safe_operational_value(
                decision.freshness_statuses.get(selected)
            )
            relevance = decision.relevance_scores.get(selected)
            if freshness:
                parts.append(f"freshness {freshness}")
            if relevance is not None:
                parts.append(f"relevancia {relevance:.2f}")
            version_ref = cls._safe_operational_value(
                decision.version_refs.get(selected)
            )
            review_ref = cls._safe_operational_value(
                decision.review_decision_refs.get(selected)
            )
            if version_ref:
                parts.append(f"versao {version_ref}")
            if review_ref:
                parts.append(f"revisao_humana {review_ref}")
        reviewed_playbook = next(
            (
                ref
                for ref in decision.selected_refs
                if decision.signal_kinds.get(ref) == "procedural"
                and ref in decision.version_refs
                and ref in decision.review_decision_refs
            ),
            None,
        )
        if reviewed_playbook:
            safe_playbook = cls._safe_operational_value(reviewed_playbook)
            safe_version = cls._safe_operational_value(
                decision.version_refs[reviewed_playbook]
            )
            safe_review = cls._safe_operational_value(
                decision.review_decision_refs[reviewed_playbook]
            )
            if safe_playbook:
                parts.append(f"playbook_usado {safe_playbook}")
            if safe_version:
                parts.append(f"playbook_versao {safe_version}")
            if safe_review:
                parts.append(f"playbook_revisao_humana {safe_review}")
        if ignored:
            parts.append(f"ignorado {ignored}")
            ignored_version = cls._safe_operational_value(
                decision.version_refs.get(ignored)
            )
            ignored_review = cls._safe_operational_value(
                decision.review_decision_refs.get(ignored)
            )
            if ignored_version:
                parts.append(f"versao_ignorada {ignored_version}")
            if ignored_review:
                parts.append(f"revisao_ignorada {ignored_review}")
        ignored_reviewed_playbook = next(
            (
                ref
                for ref in decision.ignored_refs
                if decision.signal_kinds.get(ref) == "procedural"
                and ref in decision.version_refs
                and ref in decision.review_decision_refs
            ),
            None,
        )
        if ignored_reviewed_playbook:
            safe_ignored_playbook = cls._safe_operational_value(
                ignored_reviewed_playbook
            )
            safe_ignored_version = cls._safe_operational_value(
                decision.version_refs.get(ignored_reviewed_playbook)
            )
            safe_ignored_review = cls._safe_operational_value(
                decision.review_decision_refs.get(ignored_reviewed_playbook)
            )
            if safe_ignored_playbook:
                parts.append(f"playbook_ignorado {safe_ignored_playbook}")
            if safe_ignored_version:
                parts.append(
                    f"playbook_versao_ignorada {safe_ignored_version}"
                )
            if safe_ignored_review:
                parts.append(
                    "playbook_revisao_humana_ignorada "
                    f"{safe_ignored_review}"
                )
            ignored_reason = cls._safe_operational_value(
                decision.non_use_reasons.get(ignored_reviewed_playbook)
            )
            if ignored_reason:
                parts.append(f"playbook_motivo_nao_uso {ignored_reason}")
        if non_use:
            parts.append(f"motivo_nao_uso {non_use}")
        parts.extend(["read_only", "no_execution", "no_tool_dispatch"])
        return "; ".join(parts)

    @staticmethod
    def _memory_policy_allows_refs(
        synthesis_input: SynthesisInput,
        refs: list[str],
    ) -> bool:
        plan = synthesis_input.deliberative_plan
        decision = plan.memory_influence_policy_decision if plan else None
        if decision is None:
            return True
        return bool(set(refs).intersection(decision.selected_refs))

    @classmethod
    def _first_safe_ref(cls, values: list[str]) -> str | None:
        for value in values:
            safe = cls._safe_operational_value(value)
            if safe:
                return safe
        return None

    @staticmethod
    def _safe_operational_value(value: object | None) -> str | None:
        if value is None:
            return None
        sanitized = "".join(
            character if ord(character) >= 32 and ord(character) != 127 else " "
            for character in str(value)
        ).strip()
        if not sanitized:
            return None
        return sanitized[:160]

    def _compose_governed_response(self, synthesis_input: SynthesisInput) -> str:
        goal_line = self._goal_line(synthesis_input)
        plan = synthesis_input.deliberative_plan
        if plan and plan.continuity_action == "reformular" and plan.open_loops:
            judgment = (
                "o pedido atual tensiona a missao ativa e a governanca exige conter "
                "o desvio antes de reformular o objetivo"
            )
            recommendation = synthesis_input.governance_decision.justification
        elif plan and plan.continuity_recovery_mode == "contained_recovery":
            judgment = (
                "a continuidade recuperada partiu de checkpoint contido e precisa "
                "de revisao explicita antes de qualquer retomada"
            )
            recommendation = synthesis_input.governance_decision.justification
        elif plan and plan.continuity_recovery_mode == "governed_review":
            judgment = (
                "o checkpoint recuperado ainda aguarda validacao e a retomada "
                "permanece em modo governado"
            )
            recommendation = synthesis_input.governance_decision.justification
        elif plan and plan.continuity_action == "retomar" and plan.continuity_target_goal:
            judgment = (
                "a retomada explicita de continuidade relacionada exige validacao "
                "antes de disputar direcao com a missao ativa"
            )
            recommendation = (
                "explicitar por que a missao relacionada "
                f"'{plan.continuity_target_goal}' deve ser retomada agora"
            )
        else:
            judgment = (
                "a governanca atual exige conter a acao para preservar coerencia e "
                "seguranca"
            )
            recommendation = synthesis_input.governance_decision.justification
        if plan and plan.metacognitive_guidance_applied and plan.metacognitive_guidance_summary:
            judgment = (
                f"{judgment}; ancora metacognitiva: "
                f"{plan.metacognitive_guidance_summary}"
            )
        if (
            plan
            and plan.metacognitive_containment_recommendation
            and synthesis_input.governance_decision.decision
            in {
                PermissionDecision.BLOCK,
                PermissionDecision.DEFER_FOR_VALIDATION,
            }
        ):
            recommendation = (
                f"{recommendation}; contencao recomendada: "
                f"{plan.metacognitive_containment_recommendation}"
            )
        continuity_line = self._continuity_line(synthesis_input)
        response = (
            f"{f'Continuidade ativa: {continuity_line}. ' if continuity_line else ''}"
            f"Leitura do objetivo: {goal_line}. "
            f"Julgamento: {judgment}. "
            f"Recomendacao: {recommendation}"
        )
        adaptive_intervention_line = self._adaptive_intervention_workflow_priority_line(
            synthesis_input
        )
        if adaptive_intervention_line:
            response = (
                f"{response}. Intervencao adaptativa: {adaptive_intervention_line}"
            )
        objective_line = self._objective_state_line(synthesis_input)
        if objective_line:
            response = f"{response}. Estado do objetivo: {objective_line}"
        memory_policy_line = self._memory_influence_policy_line(synthesis_input)
        if memory_policy_line:
            response = (
                f"{response}. Politica causal de memoria: {memory_policy_line}"
            )
        knowledge_evidence_line = self._knowledge_evidence_line(synthesis_input)
        if knowledge_evidence_line:
            response = f"{response}. Conhecimento: {knowledge_evidence_line}"
        limitation = self._limitation_line(synthesis_input)
        if limitation:
            response = f"{response}. Limite atual: {limitation}"
        return response

    def _knowledge_evidence_line(
        self,
        synthesis_input: SynthesisInput,
    ) -> str | None:
        assessment = synthesis_input.knowledge_evidence_governance
        if not assessment and not synthesis_input.knowledge_source_refs:
            return None
        provenance = (
            assessment.provenance_status
            if assessment
            else synthesis_input.knowledge_provenance_status or "missing"
        )
        freshness = (
            assessment.freshness_status
            if assessment
            else synthesis_input.knowledge_freshness_status or "unknown"
        )
        conflict = (
            assessment.conflict_status
            if assessment
            else synthesis_input.knowledge_conflict_status or "unknown"
        )
        use_mode = assessment.use_mode if assessment else "unassessed"
        source_ref = self._first_safe_ref(synthesis_input.knowledge_source_refs)
        uncertainty = self._first_safe_ref(
            assessment.uncertainty_notes
            if assessment
            else synthesis_input.knowledge_uncertainty_notes
        )
        parts = [
            f"proveniencia={provenance}",
            f"freshness={freshness}",
            f"conflito={conflict}",
            f"uso={use_mode}",
        ]
        if source_ref:
            parts.append(f"fonte={source_ref}")
        if uncertainty:
            parts.append(f"incerteza={uncertainty}")
        if assessment and assessment.human_review_required:
            parts.append("revisao_humana=requerida")
        return "; ".join(parts)

    @staticmethod
    def _goal_line(synthesis_input: SynthesisInput) -> str:
        if synthesis_input.deliberative_plan:
            return synthesis_input.deliberative_plan.goal
        return synthesis_input.identity_profile.mission_statement

    def _continuity_line(self, synthesis_input: SynthesisInput) -> str | None:
        plan = synthesis_input.deliberative_plan
        brief = synthesis_input.session_continuity_brief
        mode = synthesis_input.session_continuity_mode or (plan.continuity_action if plan else None)
        policy_clause = self._mind_domain_specialist_policy_clause(
            plan,
            clause_type="continuity",
        )
        if brief:
            return f"{brief}; {policy_clause}" if policy_clause else brief
        if not plan or not mode:
            return None
        anchor_goal = synthesis_input.session_anchor_goal or plan.goal
        loop_focus = plan.open_loops[0] if plan.open_loops else None
        if mode == "retomar" and plan.continuity_target_goal:
            line = (
                f"sessao retoma continuidade relacionada em '{plan.continuity_target_goal}'"
            )
            return f"{line}; {policy_clause}" if policy_clause else line
        if mode == "encerrar":
            if loop_focus:
                line = (
                    f"sessao entra em fechamento controlado de '{anchor_goal}', "
                    f"encerrando '{loop_focus}'"
                )
                return f"{line}; {policy_clause}" if policy_clause else line
            line = f"sessao entra em fechamento controlado de '{anchor_goal}'"
            return f"{line}; {policy_clause}" if policy_clause else line
        if mode == "reformular":
            line = f"sessao reformula o objetivo ativo '{anchor_goal}' de forma governada"
            return f"{line}; {policy_clause}" if policy_clause else line
        if mode == "continuar":
            if loop_focus:
                line = (
                    f"sessao segue ancorada em '{anchor_goal}', com continuidade ativa em "
                    f"'{loop_focus}'"
                )
                return f"{line}; {policy_clause}" if policy_clause else line
            line = f"sessao segue ancorada em '{anchor_goal}'"
            return f"{line}; {policy_clause}" if policy_clause else line
        return None

    def _judgment_line(self, synthesis_input: SynthesisInput) -> str:
        plan = synthesis_input.deliberative_plan
        arbitration = synthesis_input.arbitration_summary or plan.specialist_resolution_summary
        cross_session_clause = self._cross_session_recall_clause(synthesis_input)
        metacognitive_clause = (
            f"; ancora metacognitiva: {plan.metacognitive_guidance_summary}"
            if plan.metacognitive_guidance_applied and plan.metacognitive_guidance_summary
            else ""
        )
        strategy_shift_clause = (
            f"; mudanca de estrategia mid-flow: {plan.cognitive_strategy_shift_summary}"
            if plan.cognitive_strategy_shift_applied
            and plan.cognitive_strategy_shift_summary
            else ""
        )
        if plan.continuity_action == "reformular":
            return (
                "o pedido atual tensiona a missao ativa e precisa de reformulacao "
                "governavel antes de qualquer desvio"
                f"{metacognitive_clause}"
                f"{strategy_shift_clause}"
                f"{f'; {cross_session_clause}' if cross_session_clause else ''}"
            )
        if plan.continuity_action == "encerrar" and plan.open_loops:
            return (
                "o pedido atual permite fechar o loop principal da missao: "
                f"{plan.open_loops[0]}"
                f"{metacognitive_clause}"
                f"{strategy_shift_clause}"
                f"{f'; {cross_session_clause}' if cross_session_clause else ''}"
            )
        if plan.continuity_action == "retomar" and plan.continuity_target_goal:
            return (
                "o pedido atual pede retomada explicita de continuidade relacionada em "
                f"{plan.continuity_target_goal}"
                f"{metacognitive_clause}"
                f"{strategy_shift_clause}"
                f"{f'; {cross_session_clause}' if cross_session_clause else ''}"
            )
        guidance = self._resolved_workflow_guidance(plan)
        semantic_focus = ", ".join(synthesis_input.semantic_memory_focus[:2])
        route_objective = plan.route_consumer_objective
        route_profile = self._present_contract_label(plan.route_consumer_profile)
        workflow_profile = self._present_contract_label(plan.route_workflow_profile)
        chain_clause = self._mind_domain_specialist_clause(plan)
        semantic_role = self._present_contract_label(guidance.semantic_memory_role)
        semantic_source = self._present_contract_label(plan.semantic_memory_source)
        semantic_lifecycle = self._present_contract_label(plan.semantic_memory_lifecycle)
        cognitive_anchor = self._cognitive_anchor_clause(plan)
        metacognitive_guidance = plan.metacognitive_guidance_summary
        if plan.continuity_action == "continuar" and plan.open_loops:
            base = arbitration or plan.rationale.split(";", maxsplit=1)[0]
            if cognitive_anchor:
                base = f"{base}; {cognitive_anchor}"
            if plan.metacognitive_guidance_applied and metacognitive_guidance:
                base = f"{base}; ancora metacognitiva: {metacognitive_guidance}"
            if (
                plan.cognitive_strategy_shift_applied
                and plan.cognitive_strategy_shift_summary
            ):
                base = (
                    f"{base}; mudanca de estrategia mid-flow: "
                    f"{plan.cognitive_strategy_shift_summary}"
                )
            if plan.dominant_tension:
                base = f"{base}; tensao dominante: {plan.dominant_tension}"
            if plan.arbitration_source == "mind_registry_recomposition":
                base = (
                    f"{base}; recomposicao cognitiva manteve o alinhamento com o "
                    "dominio primario"
                )
            if semantic_focus and route_objective:
                memory_clause = ""
                if semantic_source:
                    memory_clause = f"; fonte semantica: {semantic_source}"
                if semantic_lifecycle:
                    memory_clause = f"{memory_clause}; lifecycle semantico: {semantic_lifecycle}"
                if cross_session_clause:
                    memory_clause = f"{memory_clause}; {cross_session_clause}"
                return (
                    f"{base}; a missao ativa segue ancorada em {plan.open_loops[0]}; "
                    f"rota {route_profile or 'ativa'} orienta {route_objective}; "
                    f"memoria guiada reforca {semantic_role} em {semantic_focus}; "
                    f"framing final deve permanecer coerente com {semantic_role}"
                    f"{f'; {chain_clause}' if chain_clause else ''}"
                    f"{memory_clause}"
                )
            if semantic_focus:
                memory_clause = ""
                if semantic_source:
                    memory_clause = f"; fonte semantica: {semantic_source}"
                if cross_session_clause:
                    memory_clause = f"{memory_clause}; {cross_session_clause}"
                return (
                    f"{base}; a missao ativa segue ancorada em {plan.open_loops[0]}; "
                    f"memoria guiada reforca {semantic_role} em {semantic_focus}; "
                    f"framing final deve permanecer coerente com {semantic_role}"
                    f"{f'; {chain_clause}' if chain_clause else ''}"
                    f"{memory_clause}"
                )
            if route_objective:
                workflow_clause = (
                    f"; workflow ativo: {workflow_profile}" if workflow_profile else ""
                )
                if chain_clause:
                    workflow_clause = f"{workflow_clause}; {chain_clause}"
                if cross_session_clause:
                    workflow_clause = f"{workflow_clause}; {cross_session_clause}"
                return (
                    f"{base}; a missao ativa segue ancorada em {plan.open_loops[0]}; "
                    f"rota {route_profile or 'ativa'} orienta {route_objective}"
                    f"{workflow_clause}"
                )
            suffix = f"; {cross_session_clause}" if cross_session_clause else ""
            return f"{base}; a missao ativa segue ancorada em {plan.open_loops[0]}{suffix}"
        if arbitration:
            base = arbitration
            if cognitive_anchor:
                base = f"{base}; {cognitive_anchor}"
            if plan.metacognitive_guidance_applied and metacognitive_guidance:
                base = f"{base}; ancora metacognitiva: {metacognitive_guidance}"
            if (
                plan.cognitive_strategy_shift_applied
                and plan.cognitive_strategy_shift_summary
            ):
                base = (
                    f"{base}; mudanca de estrategia mid-flow: "
                    f"{plan.cognitive_strategy_shift_summary}"
                )
            if plan.dominant_tension:
                base = f"{base}; tensao dominante: {plan.dominant_tension}"
            if plan.arbitration_source == "mind_registry_recomposition":
                base = (
                    f"{base}; recomposicao cognitiva manteve o alinhamento com o "
                    "dominio primario"
                )
            if semantic_focus and route_objective:
                workflow_clause = (
                    f"; workflow ativo: {workflow_profile}" if workflow_profile else ""
                )
                memory_clause = ""
                if semantic_source:
                    memory_clause = f"; fonte semantica: {semantic_source}"
                if semantic_lifecycle:
                    memory_clause = f"{memory_clause}; lifecycle semantico: {semantic_lifecycle}"
                if cross_session_clause:
                    memory_clause = f"{memory_clause}; {cross_session_clause}"
                return (
                    f"{base}; rota {route_profile or 'ativa'} orienta {route_objective}; "
                    f"memoria guiada reforca {semantic_role} em {semantic_focus}; "
                    f"framing final deve permanecer coerente com {semantic_role}"
                    f"{memory_clause}"
                    f"{f'; {chain_clause}' if chain_clause else ''}"
                    f"{workflow_clause}"
                )
            if semantic_focus:
                memory_clause = (
                    f"; fonte semantica: {semantic_source}" if semantic_source else ""
                )
                if cross_session_clause:
                    memory_clause = f"{memory_clause}; {cross_session_clause}"
                return (
                    f"{base}; memoria guiada reforca {semantic_role} em {semantic_focus}; "
                    f"framing final deve permanecer coerente com {semantic_role}"
                    f"{f'; {chain_clause}' if chain_clause else ''}"
                    f"{memory_clause}"
                )
            if route_objective:
                workflow_clause = (
                    f"; workflow ativo: {workflow_profile}" if workflow_profile else ""
                )
                if chain_clause:
                    workflow_clause = f"{workflow_clause}; {chain_clause}"
                if cross_session_clause:
                    workflow_clause = f"{workflow_clause}; {cross_session_clause}"
                return (
                    f"{base}; rota {route_profile or 'ativa'} orienta {route_objective}"
                    f"{workflow_clause}"
                )
            if cross_session_clause:
                return f"{base}; {cross_session_clause}"
            return base
        base = plan.rationale.split(";", maxsplit=1)[0]
        if cognitive_anchor:
            base = f"{base}; {cognitive_anchor}"
        if plan.metacognitive_guidance_applied and metacognitive_guidance:
            base = f"{base}; ancora metacognitiva: {metacognitive_guidance}"
        if plan.cognitive_strategy_shift_applied and plan.cognitive_strategy_shift_summary:
            base = (
                f"{base}; mudanca de estrategia mid-flow: "
                f"{plan.cognitive_strategy_shift_summary}"
            )
        if plan.dominant_tension:
            base = f"{base}; tensao dominante: {plan.dominant_tension}"
        if plan.arbitration_source == "mind_registry_recomposition":
            base = (
                f"{base}; recomposicao cognitiva manteve o alinhamento com o dominio "
                "primario"
            )
        if cross_session_clause:
            base = f"{base}; {cross_session_clause}"
        return base

    def _recommendation_line(self, synthesis_input: SynthesisInput) -> str:
        plan = synthesis_input.deliberative_plan
        success = (
            plan.success_criteria[0]
            if plan.success_criteria
            else "manter resposta coerente e reversivel"
        )
        loop_focus = plan.open_loops[0] if plan.open_loops else None
        if plan.continuity_action == "reformular":
            if loop_focus:
                next_action = f"explicitar como o novo pedido afeta {loop_focus}"
            else:
                next_action = "explicitar se o novo pedido substitui ou adia a missao ativa"
        elif plan.continuity_action == "encerrar" and loop_focus:
            next_action = f"fechar {loop_focus} com criterio explicito"
        elif plan.continuity_action == "retomar" and plan.continuity_target_goal:
            next_action = (
                "explicitar por que a missao relacionada "
                f"'{plan.continuity_target_goal}' deve ser retomada agora"
            )
        elif plan.continuity_action == "continuar" and loop_focus:
            next_action = f"retomar {loop_focus} antes de abrir novo escopo"
        elif plan.smallest_safe_next_action:
            next_action = plan.smallest_safe_next_action
        elif plan.steps:
            next_action = plan.steps[0]
        else:
            next_action = "preservar uma proxima acao segura"
        guidance = self._resolved_workflow_guidance(plan)
        deliverable_hint = (
            plan.route_expected_deliverables[0] if plan.route_expected_deliverables else None
        )
        telemetry_hint = (
            plan.route_telemetry_focus[0] if plan.route_telemetry_focus else None
        )
        procedural_role = self._present_contract_label(guidance.procedural_memory_role)
        response_focus = self._present_contract_label(guidance.response_focus)
        primary_domain_driver = self._present_contract_label(plan.primary_domain_driver)
        procedural_source = self._present_contract_label(plan.procedural_memory_source)
        procedural_lifecycle = self._present_contract_label(plan.procedural_memory_lifecycle)
        if synthesis_input.procedural_memory_hint:
            recommendation = (
                f"{next_action}; apoio procedural orienta {procedural_role}: "
                f"{synthesis_input.procedural_memory_hint}; "
                "proxima acao deve preservar esse fio; "
                f"criterio de sucesso: {success}"
            )
        else:
            recommendation = f"{next_action}; criterio de sucesso: {success}"
        semantic_effect_clause = self._semantic_effect_clause(plan)
        if semantic_effect_clause:
            recommendation = f"{recommendation}; {semantic_effect_clause}"
        procedural_effect_clause = self._procedural_effect_clause(plan)
        if procedural_effect_clause:
            recommendation = f"{recommendation}; {procedural_effect_clause}"
        if deliverable_hint:
            recommendation = (
                f"{recommendation}; entrega esperada: "
                f"{self._present_contract_label(deliverable_hint)}"
            )
        if telemetry_hint:
            recommendation = (
                f"{recommendation}; foco de leitura: "
                f"{self._present_contract_label(telemetry_hint)}"
            )
        workflow_hint = self._present_contract_label(plan.route_workflow_profile)
        if workflow_hint:
            recommendation = f"{recommendation}; workflow ativo: {workflow_hint}"
        if primary_domain_driver:
            recommendation = (
                f"{recommendation}; dominio primario: {primary_domain_driver}"
            )
        if response_focus:
            recommendation = f"{recommendation}; foco final: {response_focus}"
        if plan.dominant_tension:
            recommendation = (
                f"{recommendation}; tensao dominante: {plan.dominant_tension}"
            )
        if plan.mind_disagreement_status and plan.mind_disagreement_status != "not_applicable":
            recommendation = (
                f"{recommendation}; discordancia cognitiva: "
                f"{self._present_contract_label(plan.mind_disagreement_status)}"
            )
        if plan.mind_validation_checkpoints:
            recommendation = (
                f"{recommendation}; checkpoint cognitivo: "
                f"{self._present_contract_label(plan.mind_validation_checkpoints[0])}"
            )
        if (
            plan.cognitive_strategy_shift_applied
            and plan.cognitive_strategy_shift_summary
        ):
            recommendation = (
                f"{recommendation}; mudanca de estrategia mid-flow: "
                f"{plan.cognitive_strategy_shift_summary}"
            )
        if (
            plan.cognitive_strategy_shift_applied
            and plan.cognitive_strategy_shift_trigger
        ):
            recommendation = (
                f"{recommendation}; gatilho de estrategia: "
                f"{self._present_contract_label(plan.cognitive_strategy_shift_trigger)}"
            )
        if plan.arbitration_source == "mind_registry_recomposition":
            recommendation = (
                f"{recommendation}; recomposicao cognitiva: preservar o dominio "
                "primario antes de ampliar o escopo"
            )
        workflow_checkpoint = self._present_contract_label(
            plan.route_workflow_checkpoints[0]
            if plan.route_workflow_checkpoints
            else None
        )
        if workflow_checkpoint:
            recommendation = (
                f"{recommendation}; checkpoint ativo: {workflow_checkpoint}"
            )
        workflow_decision = self._present_contract_label(
            plan.route_workflow_decision_points[0]
            if plan.route_workflow_decision_points
            else None
        )
        if workflow_decision:
            recommendation = f"{recommendation}; gate governado: {workflow_decision}"
        if procedural_source:
            recommendation = (
                f"{recommendation}; fonte procedural: {procedural_source}"
            )
        if procedural_lifecycle:
            recommendation = (
                f"{recommendation}; lifecycle procedural: {procedural_lifecycle}"
            )
        compaction_clause = self._context_compaction_clause(synthesis_input)
        if compaction_clause:
            recommendation = f"{recommendation}; {compaction_clause}"
        if plan.memory_review_status and plan.memory_review_status != "not_needed":
            recommendation = (
                f"{recommendation}; revisao de memoria: "
                f"{self._present_contract_label(plan.memory_review_status)}"
            )
        if plan.metacognitive_guidance_applied and plan.metacognitive_effects:
            recommendation = (
                f"{recommendation}; efeitos metacognitivos: "
                f"{', '.join(plan.metacognitive_effects)}"
            )
        if (
            plan.cognitive_strategy_shift_applied
            and plan.cognitive_strategy_shift_effects
        ):
            recommendation = (
                f"{recommendation}; efeitos da estrategia: "
                f"{', '.join(plan.cognitive_strategy_shift_effects)}"
            )
        if plan.metacognitive_containment_recommendation:
            recommendation = (
                f"{recommendation}; contencao preferencial: "
                f"{plan.metacognitive_containment_recommendation}"
            )
        policy_clause = self._mind_domain_specialist_policy_clause(
            plan,
            clause_type="recommendation",
        )
        if policy_clause:
            recommendation = f"{recommendation}; {policy_clause}"
        return recommendation

    def _semantic_effect_clause(self, plan: DeliberativePlanContract) -> str | None:
        effects = list(plan.semantic_memory_effects or [])
        if not effects:
            return None
        clauses: list[str] = []
        if "priority" in effects:
            clauses.append("memoria semantica prioriza o framing antes do fechamento")
        if "depth" in effects:
            clauses.append("memoria semantica pede profundidade adicional na leitura final")
        if "recommendation" in effects:
            clauses.append("memoria semantica orienta a direcao recomendada")
        return "; ".join(clauses) if clauses else None

    def _procedural_effect_clause(self, plan: DeliberativePlanContract) -> str | None:
        effects = list(plan.procedural_memory_effects or [])
        if not effects:
            return None
        clauses: list[str] = []
        if "priority" in effects:
            clauses.append("memoria procedural prioriza a ordem da proxima acao")
        if "depth" in effects:
            clauses.append("memoria procedural exige validacao adicional antes do fechamento")
        if "recommendation" in effects:
            clauses.append("memoria procedural ancora a recomendacao final")
        return "; ".join(clauses) if clauses else None

    def _adaptive_intervention_workflow_priority_line(
        self,
        synthesis_input: SynthesisInput,
    ) -> str | None:
        summary, _, _ = self._adaptive_intervention_workflow_priority_details(
            synthesis_input
        )
        return summary

    def _adaptive_intervention_workflow_priority_details(
        self,
        synthesis_input: SynthesisInput,
    ) -> tuple[str | None, str | None, str | None]:
        plan = synthesis_input.deliberative_plan
        if (
            plan is None
            or plan.adaptive_intervention_status in {None, "not_applicable"}
            or not plan.adaptive_intervention_selected_action
        ):
            return (None, None, None)
        guidance = self._resolved_workflow_guidance(plan)
        workflow_label = self._present_contract_label(plan.route_workflow_profile)
        action_label = self._present_contract_label(
            plan.adaptive_intervention_selected_action
        )
        if workflow_label is None or action_label is None:
            return (None, None, None)
        preserved_checkpoint = self._present_contract_label(
            plan.route_workflow_checkpoints[0]
            if plan.route_workflow_checkpoints
            else None
        )
        preserved_gate = self._present_contract_label(
            plan.route_workflow_decision_points[0]
            if plan.route_workflow_decision_points
            else None
        )
        focus_map = {
            "clarification_checkpoint": "clareza operacional antes da resposta final",
            "safe_containment": "o caminho governado antes de qualquer retomada",
            "memory_review_checkpoint": self._present_contract_label(
                guidance.procedural_memory_role
            )
            or "continuidade segura da proxima acao",
            "specialist_reevaluation": self._present_contract_label(
                guidance.response_focus
            )
            or "o foco final do workflow ativo",
        }
        protected_focus = focus_map.get(
            plan.adaptive_intervention_selected_action,
            self._present_contract_label(guidance.response_focus)
            or "o foco final do workflow ativo",
        )
        preservation_clause = ""
        if preserved_checkpoint and preserved_gate:
            preservation_clause = (
                f", preservando checkpoint {preserved_checkpoint} "
                f"e gate {preserved_gate}"
            )
        elif preserved_checkpoint:
            preservation_clause = (
                f", preservando checkpoint {preserved_checkpoint}"
            )
        elif preserved_gate:
            preservation_clause = f", preservando gate {preserved_gate}"
        return (
            f"workflow {workflow_label} priorizou {action_label} "
            f"para proteger {protected_focus}{preservation_clause}",
            preserved_checkpoint,
            preserved_gate,
        )

    def _limitation_line(self, synthesis_input: SynthesisInput) -> str | None:
        plan = synthesis_input.deliberative_plan
        limits: list[str] = []
        if plan is None:
            if synthesis_input.governance_decision.conditions:
                return synthesis_input.governance_decision.conditions[0]
            return None
        if plan.continuity_action == "reformular" and plan.open_loops:
            limits.append(
                "a missao ativa ainda tem loop aberto e nao pode ser desviada em silencio"
            )
        if plan.continuity_recovery_mode == "contained_recovery":
            limits.append("o checkpoint anterior ficou contido e exige revisao manual")
        if plan.continuity_recovery_mode == "governed_review":
            limits.append("o checkpoint recuperado ainda aguarda validacao explicita")
        if plan.continuity_action == "retomar" and plan.open_loops:
            limits.append(
                "a retomada relacionada precisa justificar por que supera os loops ativos"
            )
        if synthesis_input.governance_decision.conditions:
            limits.append(synthesis_input.governance_decision.conditions[0])
        if plan.requires_human_validation:
            limits.append("o plano ainda pede validacao humana antes de ampliar escopo")
        if plan.memory_review_status == "review_recommended":
            limits.append("a memoria guiada entrou em faixa de revisao recomendada")
        if plan.mind_disagreement_status == "deep_review_required":
            limits.append("a tensao dominante ainda pede revisao cognitiva mais profunda")
        elif plan.mind_disagreement_status == "validation_required":
            limits.append(
                "a resposta ainda precisa validar como a discordancia "
                "entre mentes foi resolvida"
            )
        if plan.cognitive_strategy_shift_applied:
            limits.append(
                "o impasse mid-flow ainda precisa ser resolvido antes do fechamento final"
            )
        material_risks = [risk for risk in plan.risks if "sem risco material" not in risk.lower()]
        if material_risks:
            limits.append(material_risks[0])
        policy_limit = self._mind_domain_specialist_policy_clause(
            plan,
            clause_type="limitation",
        )
        if policy_limit:
            limits.append(policy_limit)
        return limits[0] if limits else None

    @staticmethod
    def _present_contract_label(value: str | None) -> str | None:
        if not value:
            return None
        return value.replace("_", " ")

    @classmethod
    def _cognitive_anchor_clause(cls, plan: DeliberativePlanContract) -> str | None:
        primary_mind = cls._present_contract_label(plan.primary_mind)
        primary_domain_driver = cls._present_contract_label(plan.primary_domain_driver)
        primary_route = cls._present_contract_label(plan.primary_route)
        if primary_mind and primary_domain_driver and primary_route:
            return (
                f"{primary_mind} ancora o dominio primario {primary_domain_driver} "
                f"via rota {primary_route}"
            )
        if primary_mind and primary_domain_driver:
            return f"{primary_mind} ancora o dominio primario {primary_domain_driver}"
        if primary_domain_driver:
            return f"dominio primario {primary_domain_driver} ancora a resposta"
        if primary_mind:
            return f"{primary_mind} ancora a resposta"
        return None

    @classmethod
    def _mind_domain_specialist_clause(cls, plan: DeliberativePlanContract) -> str | None:
        contract_status = cls._present_contract_label(
            plan.mind_domain_specialist_contract_status
        )
        contract_chain = cls._present_contract_label(
            plan.mind_domain_specialist_contract_chain
        )
        contract_summary = plan.mind_domain_specialist_contract_summary
        override_mode = cls._present_contract_label(
            plan.mind_domain_specialist_override_mode
        )
        fallback_mode = cls._present_contract_label(
            plan.mind_domain_specialist_fallback_mode
        )
        if contract_summary and contract_chain:
            clause = (
                f"contrato mind domain specialist: {contract_status or 'active'}; "
                f"{contract_summary}; cadeia {contract_chain}"
            )
            if override_mode:
                clause = f"{clause}; override bounded: {override_mode}"
            if fallback_mode:
                clause = f"{clause}; fallback governado: {fallback_mode}"
            return clause
        if not plan.primary_mind or not plan.primary_domain_driver or not plan.primary_route:
            return None
        if not plan.specialist_hints:
            return None
        specialist_label = cls._present_contract_label(plan.specialist_hints[0])
        if specialist_label is None:
            return None
        return (
            "cadeia evidence-first: "
            f"{cls._present_contract_label(plan.primary_mind)} -> "
            f"{cls._present_contract_label(plan.primary_domain_driver)} -> "
            f"{cls._present_contract_label(plan.primary_route)} -> {specialist_label}"
        )

    @classmethod
    def _mind_domain_specialist_policy_clause(
        cls,
        plan: DeliberativePlanContract | None,
        *,
        clause_type: str,
    ) -> str | None:
        if plan is None:
            return None
        policy = build_mind_domain_specialist_runtime_policy(
            contract_status=plan.mind_domain_specialist_contract_status,
            active_specialist=plan.mind_domain_specialist_active_specialist,
            planned_specialists=list(plan.specialist_hints),
            authoritative_specialist_hint=(
                route_linked_specialist_type(plan.primary_route)
                if plan.primary_route
                else None
            ),
            override_mode=plan.mind_domain_specialist_override_mode,
            fallback_mode=plan.mind_domain_specialist_fallback_mode,
        )
        specialist = cls._present_contract_label(policy.authoritative_specialist)
        fallback = cls._present_contract_label(policy.fallback_note)
        if clause_type == "continuity":
            if policy.continuity_mode == "preserve_authoritative_chain" and specialist:
                return (
                    f"continuidade preserva cadeia autoritativa ate {specialist}"
                )
            if (
                policy.continuity_mode == "preserve_override_without_reopening_chain"
                and specialist
            ):
                return (
                    f"continuidade preserva override bounded em {specialist} "
                    "sem reabrir a cadeia soberana"
                )
            if policy.continuity_mode == "continue_without_specialist_handoff":
                return (
                    "continuidade permanece contida no nucleo sem novo handoff "
                    f"especializado{f' ({fallback})' if fallback else ''}"
                )
            if policy.continuity_mode == "contain_partial_chain" and specialist:
                return (
                    f"continuidade contem a cadeia parcial ate {specialist}"
                )
            return None
        if clause_type == "recommendation":
            if policy.consumer_mode == "authoritative_specialist" and specialist:
                return f"consumo final deve permanecer ancorado em {specialist}"
            if policy.consumer_mode == "bounded_override_specialist" and specialist:
                return (
                    f"framing final deve respeitar override bounded em {specialist}"
                )
            if policy.consumer_mode == "core_only_fallback":
                return (
                    "fechar pelo nucleo sem reacender handoff especializado"
                    f"{f' ({fallback})' if fallback else ''}"
                )
            if policy.consumer_mode == "degraded_specialist" and specialist:
                return (
                    f"manter especialista bounded {specialist} sob mediacao do nucleo"
                )
            return None
        if clause_type == "limitation":
            if policy.consumer_mode == "core_only_fallback":
                return (
                    "a ultima milha permaneceu em fallback governado no nucleo"
                    f"{f' ({fallback})' if fallback else ''}"
                )
            if policy.consumer_mode == "degraded_specialist":
                return "a cadeia mente dominio especialista segue parcial na ultima milha"
            return None
        return None

    @staticmethod
    def _cross_session_recall_clause(
        synthesis_input: SynthesisInput,
    ) -> str | None:
        if synthesis_input.cross_session_recall_status != "active":
            return None
        if synthesis_input.cross_session_recall_summary:
            return f"recall cross-session: {synthesis_input.cross_session_recall_summary}"
        return "recall cross-session ativo"

    @staticmethod
    def _context_compaction_clause(
        synthesis_input: SynthesisInput,
    ) -> str | None:
        if synthesis_input.context_compaction_status not in {
            "compressed_live_context",
            "seeded_live_context",
        }:
            return None
        return "contexto vivo compactado sem reabrir historico bruto"

    @staticmethod
    def _operational_line(synthesis_input: SynthesisInput) -> str | None:
        operation_result = synthesis_input.operation_result
        if not operation_result:
            return None
        if operation_result.outputs:
            return operation_result.outputs[0]
        return "saida operacional produzida sem resumo adicional"

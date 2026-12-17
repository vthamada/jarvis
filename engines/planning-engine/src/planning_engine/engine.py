"""Planning engine for operational task plans."""

from __future__ import annotations

from dataclasses import dataclass, replace
from hashlib import sha256

from shared.contract_validation import validate_contract_instance
from shared.contracts import (
    AdapterActionRequestContract,
    DeliberativePlanContract,
    MemoryInfluencePolicyDecisionContract,
    MemoryInfluenceSignalContract,
    OpenLoopResumePlanContract,
    ReviewedProceduralPlaybookContract,
    SemanticMemoryCandidateContract,
    SpecialistContributionContract,
    WorkflowLifecycleTransitionContract,
)
from shared.domain_registry import resolve_workflow_policy, workflow_runtime_guidance
from shared.memory_influence_policy import evaluate_memory_influence_policy
from shared.memory_registry import guided_memory_decision, memory_maintenance_decision
from shared.mind_domain_specialist_contract import (
    build_mind_domain_specialist_contract,
)
from shared.schemas import DELIBERATIVE_PLAN_SCHEMA
from shared.specialist_registry import (
    GOVERNANCE_REVIEW_SPECIALIST,
    OPERATIONAL_PLANNING_SPECIALIST,
    STRUCTURED_ANALYSIS_SPECIALIST,
)
from shared.state import SYSTEM_IDENTITY
from shared.types import MissionId

MISSION_SHIFT_KEYWORDS = (
    "new",
    "novo",
    "nova",
    "outro",
    "outra",
    "different",
    "instead",
    "mudar",
    "mudanca",
    "trocar",
    "switch",
)

MISSION_CLOSE_KEYWORDS = (
    "finish",
    "close",
    "encerrar",
    "concluir",
    "fechar",
)

IGNORED_TOKENS = {
    "a",
    "ao",
    "as",
    "com",
    "como",
    "da",
    "das",
    "de",
    "do",
    "dos",
    "e",
    "em",
    "for",
    "na",
    "nas",
    "no",
    "nos",
    "o",
    "os",
    "para",
    "plan",
    "planejar",
    "please",
    "por",
    "the",
    "uma",
    "um",
}

DEEP_COGNITIVE_WORKFLOWS = {
    "structured_analysis_workflow",
    "decision_risk_workflow",
    "governance_boundary_workflow",
    "strategic_direction_workflow",
}


@dataclass(frozen=True)
class PlanningContext:
    """Inputs that influence the task plan produced for an operation."""

    intent: str
    query: str
    recovered_context: list[str]
    active_domains: list[str]
    active_minds: list[str]
    knowledge_snippets: list[str]
    risk_markers: list[str]
    requires_clarification: bool
    preferred_response_mode: str
    mission_id: str | None = None
    request_timestamp: str | None = None
    canonical_domains: list[str] | None = None
    primary_canonical_domain: str | None = None
    primary_route: str | None = None
    route_consumer_profile: str | None = None
    route_consumer_objective: str | None = None
    route_expected_deliverables: list[str] | None = None
    route_telemetry_focus: list[str] | None = None
    route_workflow_profile: str | None = None
    route_workflow_steps: list[str] | None = None
    route_workflow_checkpoints: list[str] | None = None
    route_workflow_decision_points: list[str] | None = None
    workflow_lifecycle_transition: WorkflowLifecycleTransitionContract | None = None
    workflow_lifecycle_resolution_status: str = "static_baseline"
    workflow_lifecycle_resolution_reasons: list[str] | None = None
    cognitive_rationale: str = ""
    tensions: list[str] | None = None
    specialist_hints: list[str] | None = None
    dominant_goal: str | None = None
    secondary_goals: list[str] | None = None
    ambiguity_reason: str | None = None
    identity_mode: str | None = None
    primary_mind: str | None = None
    primary_mind_family: str | None = None
    primary_domain_driver: str | None = None
    arbitration_source: str | None = None
    supporting_minds: list[str] | None = None
    suppressed_minds: list[str] | None = None
    dominant_tension: str | None = None
    arbitration_summary: str | None = None
    identity_continuity_brief: str | None = None
    open_loops: list[str] | None = None
    mission_semantic_brief: str | None = None
    mission_focus: list[str] | None = None
    semantic_memory_candidates: list[SemanticMemoryCandidateContract] | None = None
    reviewed_procedural_playbooks: list[
        ReviewedProceduralPlaybookContract
    ] | None = None
    last_decision_frame: str | None = None
    mission_goal: str | None = None
    mission_recommendation: str | None = None
    related_mission_id: str | None = None
    related_mission_goal: str | None = None
    related_continuity_reason: str | None = None
    related_continuity_priority: float | None = None
    related_continuity_confidence: float | None = None
    related_open_loops: list[str] | None = None
    continuity_recommendation: str | None = None
    continuity_ranking_summary: str | None = None
    continuity_replay_status: str | None = None
    continuity_recovery_mode: str | None = None
    continuity_resume_point: str | None = None
    continuity_requires_manual_resume: bool = False
    user_scope_status: str | None = None
    user_domain_focus: list[str] | None = None
    user_last_recommended_task_type: str | None = None
    user_continuity_preference: str | None = None
    context_compaction_status: str | None = None
    context_compaction_summary: str | None = None
    context_live_summary: str | None = None
    cross_session_recall_status: str | None = None
    cross_session_recall_summary: str | None = None
    reflection_influence_status: str | None = None
    reflection_influence_refs: list[str] | None = None
    reflection_influence_summary: str | None = None
    reflection_influence_workflow_profile: str | None = None
    reflection_influence_evidence_refs: list[str] | None = None
    reflection_influence_review_status: str | None = None
    reviewed_learning_influence_status: str | None = None
    reviewed_learning_influence_refs: list[str] | None = None
    reviewed_learning_influence_summary: str | None = None
    reviewed_learning_influence_reason: str | None = None
    reviewed_learning_influence_evidence_refs: list[str] | None = None
    reviewed_learning_influence_review_status: str | None = None
    memory_maintenance_status: str | None = None
    memory_maintenance_reason: str | None = None
    memory_maintenance_fallback_mode: str | None = None
    memory_priority_status: str | None = None
    memory_priority_domains: list[str] | None = None
    memory_priority_specialists: list[str] | None = None
    memory_priority_sources: list[str] | None = None
    memory_priority_summary: str | None = None
    memory_corpus_status: str | None = None
    memory_retention_pressure: str | None = None
    procedural_artifact_status: str | None = None
    procedural_artifact_ref: str | None = None
    procedural_artifact_version: int | None = None
    procedural_artifact_summary: str | None = None
    project_ref: str | None = None
    objective_ref: str | None = None
    work_item_refs: list[str] | None = None
    checkpoint_refs: list[str] | None = None
    artifact_refs: list[str] | None = None
    objective_status: str | None = None
    next_action_ref: str | None = None
    surface_id: str | None = None
    surface_kind: str | None = None
    surface_session_id: str | None = None
    surface_capability_scope: list[str] | None = None
    operator_identity_ref: str | None = None
    canonical_user_ref: str | None = None
    surface_continuity_status: str | None = None
    adapter_action_request: AdapterActionRequestContract | None = None
    conversation_only: bool = False


@dataclass(frozen=True)
class MetacognitiveGuidance:
    """Bounded metacognitive effects propagated into the runtime plan."""

    applied: bool
    summary: str | None
    effects: list[str]
    containment_recommendation: str | None


@dataclass(frozen=True)
class CognitiveStrategyShift:
    """Mid-flow strategy adjustment triggered by a governed plan impasse."""

    applied: bool
    summary: str | None
    trigger: str | None
    effects: list[str]
    next_action: str | None = None


@dataclass(frozen=True)
class AdaptiveIntervention:
    """Governed intervention applied when runtime signals indicate containment or review."""

    applied: bool
    status: str
    reason: str | None
    trigger: str | None
    selected_action: str | None
    expected_effect: str | None
    effects: list[str]
    next_action: str | None = None
    requires_human_validation: bool = False


@dataclass(frozen=True)
class CapabilityDecision:
    """Sovereign capability and handoff decision for the current request."""

    status: str
    objective: str | None
    reason: str | None
    selected_mode: str | None
    authorization_status: str | None
    fallback_mode: str | None
    tool_class: str | None
    handoff_mode: str | None
    eligible_capabilities: list[str]
    selected_capabilities: list[str]


@dataclass(frozen=True)
class RequestIdentityPolicy:
    """Sovereign per-request identity and mission policy carried through the runtime."""

    status: str
    active_mission: str
    executive_posture: str
    authority_level: str
    risk_profile: str
    reversibility_mode: str
    confirmation_mode: str
    summary: str
    policy_refs: list[str]


class PlanningEngine:
    """Build concise operational plans from intent, context, and knowledge."""

    name = "planning-engine"

    def plan_open_loop_resume(
        self,
        *,
        mission_id: str,
        open_loop_ref: str,
        loop_summary: str,
        selected_work_item_ref: str | None,
        evidence_refs: list[str],
        generated_at: str,
    ) -> OpenLoopResumePlanContract:
        """Derive one bounded next action without dispatching or scheduling work."""

        digest = sha256(f"{open_loop_ref}\x00{loop_summary}".encode()).hexdigest()[:16]
        next_action_ref = f"next-action://{mission_id}/open-loop/{digest}"
        bounded_summary = " ".join(loop_summary.split())[:240]
        next_action_summary = f"Retomar o loop: {bounded_summary}"
        if selected_work_item_ref:
            next_action_summary += f"; continuar pelo work item {selected_work_item_ref}"
        return OpenLoopResumePlanContract(
            mission_id=MissionId(mission_id),
            open_loop_ref=open_loop_ref,
            loop_summary=bounded_summary,
            next_action_ref=next_action_ref,
            next_action_summary=next_action_summary,
            selected_work_item_ref=selected_work_item_ref,
            evidence_refs=list(dict.fromkeys(evidence_refs))[:20],
            generated_at=generated_at,
        )

    @staticmethod
    def _present_contract_label(value: str | None) -> str | None:
        if not value:
            return None
        return value.replace("_", " ")

    def readonly_envelope(self, context: PlanningContext, *,
                          group_report: bool = False) -> DeliberativePlanContract:
        """Carry policy to native consumers without prescribing a strategy or workflow."""
        if (context.mission_id is not None or context.adapter_action_request is not None
                or context.risk_markers or context.requires_clarification
                or type(group_report) is not bool
                or context.intent != ("analysis" if group_report else "general_assistance")):
            raise ValueError("invalid_readonly_scope")
        # No procedural memory steers this turn. USER recall is fetched separately
        # from the bounded canonical projection, never used as authority.
        memory = evaluate_memory_influence_policy(
            decision_id=f"memory-influence-decision://readonly/{context.request_timestamp}",
            signals=(), route=None, workflow_profile=None, domain=None,
            generated_at=context.request_timestamp or "runtime",
        )
        goal = "Respond within the host-selected read-only scope."
        capability = CapabilityDecision(
            status="resolved", objective=goal, reason="No operation or delegate permitted.",
            selected_mode="core_guidance_only", authorization_status="pre_authorized",
            fallback_mode=None, tool_class=None, handoff_mode="none",
            eligible_capabilities=["core_reasoning"], selected_capabilities=["core_reasoning"],
        )
        policy = self._request_identity_policy(
            context, mission_goal=goal, recommended_task_type="produce_analysis_brief",
            requires_human_validation=False, capability_decision=capability,
            adaptive_intervention=AdaptiveIntervention(False, "not_applied", None, None,
                                                       None, None, []),
        )
        plan = DeliberativePlanContract(
            plan_summary=goal, goal=goal, steps=["Respond under the read-only policy."],
            active_domains=context.active_domains or ["assistencia_pessoal_e_operacional"],
            active_minds=context.active_minds, constraints=["No writes or delegation."],
            risks=[], recommended_task_type="produce_analysis_brief",
            requires_human_validation=False, rationale="Per-effect governance at dispatch.",
            success_criteria=["Only verified evidence may support report claims."],
            memory_influence_policy_decision=memory,
            objective_status=context.objective_status,
            capability_decision_status=capability.status,
            capability_decision_selected_mode=capability.selected_mode,
            capability_decision_selected_capabilities=capability.selected_capabilities,
            capability_decision_eligible_capabilities=capability.eligible_capabilities,
            capability_decision_authorization_status=capability.authorization_status,
            capability_decision_handoff_mode=capability.handoff_mode,
            request_identity_status=policy.status, request_active_mission=policy.active_mission,
            request_executive_posture=policy.executive_posture,
            request_authority_level=policy.authority_level,
            request_risk_profile=policy.risk_profile,
            request_reversibility_mode=policy.reversibility_mode,
            request_confirmation_mode=policy.confirmation_mode,
            request_identity_summary=policy.summary,
            request_identity_policy_refs=policy.policy_refs,
        )
        return self._validate_plan_contract(plan, context=context)

    def build_task_plan(self, context: PlanningContext) -> DeliberativePlanContract:
        """Create a structured plan that is safe to pass into the operational layer."""

        if (type(context.conversation_only) is not bool
                or context.conversation_only and (
                    context.intent != "general_assistance" or context.requires_clarification
                    or context.risk_markers or context.adapter_action_request is not None
                    or context.preferred_response_mode != "direct_guidance"
                    or context.mission_id is not None)):
            raise ValueError("invalid_conversation_planning_scope")
        workflow_policy_decision = resolve_workflow_policy(
            route_name=context.primary_route,
            workflow_profile=context.route_workflow_profile,
        )
        if workflow_policy_decision.application_status != "applied":
            context = replace(
                context,
                route_workflow_profile=None,
                route_workflow_steps=[],
                route_workflow_checkpoints=[],
                route_workflow_decision_points=[],
            )
        tensions = list(context.tensions or [])
        specialist_hints = list(context.specialist_hints or [])
        dominant_goal = context.dominant_goal or context.query
        mission_goal = context.mission_goal or dominant_goal
        goal_conflict = self._mission_goal_conflict(context, mission_goal)
        dominant_tension = self._resolve_dominant_tension(context, goal_conflict)
        continuity_action = self._continuity_action(
            context,
            mission_goal=mission_goal,
            goal_conflict=goal_conflict,
        )
        continuity_reason = self._continuity_reason(
            context,
            mission_goal=mission_goal,
            continuity_action=continuity_action,
            goal_conflict=goal_conflict,
        )
        open_loops = self._seed_open_loops(
            context,
            mission_goal=mission_goal,
            dominant_goal=dominant_goal,
            continuity_action=continuity_action,
        )
        continuity_source = self._continuity_source(context, open_loops=open_loops)
        steps = self._build_steps(
            context,
            continuity_action=continuity_action,
            mission_goal=mission_goal,
            goal_conflict=goal_conflict,
            open_loops=open_loops,
        )
        smallest_safe_next_action = self._smallest_safe_next_action(
            context,
            steps,
            continuity_action=continuity_action,
            open_loops=open_loops,
            goal_conflict=goal_conflict,
            dominant_tension=dominant_tension,
        )
        constraints = self._build_constraints(
            context,
            continuity_action=continuity_action,
            open_loops=open_loops,
            goal_conflict=goal_conflict,
        )
        if context.conversation_only:
            constraints.append("conversation_only: no tools, handoffs or external actions")
        risks = self._build_risks(
            context,
            continuity_action=continuity_action,
            goal_conflict=goal_conflict,
        )
        success_criteria = self._build_success_criteria(
            context,
            continuity_action=continuity_action,
            open_loops=open_loops,
            dominant_tension=dominant_tension,
        )
        mind_disagreement_status = self._mind_disagreement_status(
            context,
            dominant_tension=dominant_tension,
        )
        mind_validation_checkpoints = self._mind_validation_checkpoints(
            context,
            dominant_tension=dominant_tension,
            disagreement_status=mind_disagreement_status,
        )
        steps, constraints, success_criteria = self._apply_mind_validation_guidance(
            steps=steps,
            constraints=constraints,
            success_criteria=success_criteria,
            context=context,
            mind_validation_checkpoints=mind_validation_checkpoints,
            disagreement_status=mind_disagreement_status,
            dominant_tension=dominant_tension,
        )
        metacognitive_guidance = self._build_metacognitive_guidance(
            context,
            dominant_tension=dominant_tension,
            continuity_action=continuity_action,
            goal_conflict=goal_conflict,
            success_criteria=success_criteria,
            smallest_safe_next_action=smallest_safe_next_action,
        )
        memory_decision = self._guided_memory_decision(
            context,
            continuity_source=continuity_source,
        )
        semantic_memory_anchor_refs = self._semantic_memory_anchor_refs(context)
        semantic_memory_evidence_refs = self._semantic_memory_evidence_refs(
            context,
            anchor_refs=semantic_memory_anchor_refs,
        )
        semantic_memory_use_reason = self._semantic_memory_use_reason(
            context,
            memory_decision=memory_decision,
        )
        semantic_memory_non_use_reason = self._semantic_memory_non_use_reason(
            context,
            memory_decision=memory_decision,
        )
        memory_influence_signals = self._memory_influence_signals(
            context,
            memory_decision=memory_decision,
            semantic_anchor_refs=semantic_memory_anchor_refs,
            semantic_evidence_refs=semantic_memory_evidence_refs,
        )
        memory_influence_policy_decision = evaluate_memory_influence_policy(
            decision_id=(
                f"memory-influence-decision://{context.mission_id or 'request'}/"
                f"{context.route_workflow_profile or 'unscoped'}/"
                f"{context.request_timestamp or 'runtime'}"
            ),
            signals=memory_influence_signals,
            route=context.primary_route,
            workflow_profile=context.route_workflow_profile,
            domain=context.primary_domain_driver or context.primary_canonical_domain,
            generated_at=context.request_timestamp or "runtime",
            max_reviewed_procedural=1,
        )
        semantic_memory_source = memory_decision.semantic_source
        if context.semantic_memory_candidates is not None:
            semantic_signals = [
                signal
                for signal in memory_influence_signals
                if signal.source_kind == "semantic"
            ]
            selected_semantic_refs = {
                signal.signal_ref
                for signal in semantic_signals
                if signal.signal_ref
                in memory_influence_policy_decision.selected_refs
            }
            semantic_memory_anchor_refs = sorted(selected_semantic_refs)
            semantic_memory_evidence_refs = list(
                dict.fromkeys(
                    evidence_ref
                    for signal in semantic_signals
                    if signal.signal_ref in selected_semantic_refs
                    for evidence_ref in signal.evidence_refs
                )
            )
            semantic_memory_use_reason = " | ".join(
                memory_influence_policy_decision.use_reasons[ref]
                for ref in semantic_memory_anchor_refs
                if ref in memory_influence_policy_decision.use_reasons
            ) or None
            ignored_semantic_reasons = [
                f"{signal.signal_ref}:{memory_influence_policy_decision.non_use_reasons[signal.signal_ref]}"
                for signal in semantic_signals
                if signal.signal_ref
                in memory_influence_policy_decision.non_use_reasons
            ]
            semantic_memory_non_use_reason = (
                " | ".join(ignored_semantic_reasons)
                if ignored_semantic_reasons
                else None
                if semantic_memory_anchor_refs
                else "no_semantic_memory_candidate"
            )
            selected_candidate = next(
                (
                    candidate
                    for candidate in context.semantic_memory_candidates
                    if candidate.anchor_ref in selected_semantic_refs
                ),
                None,
            )
            semantic_memory_source = (
                selected_candidate.source_kind if selected_candidate else None
            )
        reflection_influence_status = context.reflection_influence_status
        if (
            reflection_influence_status == "applied"
            and not self._policy_selects_kind(
                memory_influence_policy_decision,
                memory_influence_signals,
                "reflection",
            )
        ):
            reflection_influence_status = "suppressed_by_memory_influence_policy"
        reviewed_learning_influence_status = (
            context.reviewed_learning_influence_status
        )
        if (
            reviewed_learning_influence_status == "applied"
            and not self._policy_selects_kind(
                memory_influence_policy_decision,
                memory_influence_signals,
                "reviewed_learning",
            )
        ):
            reviewed_learning_influence_status = (
                "suppressed_by_memory_influence_policy"
            )
        if (
            context.semantic_memory_candidates is None
            and memory_decision.semantic_source
            and not self._policy_selects_kind(
                memory_influence_policy_decision,
                memory_influence_signals,
                "semantic",
            )
        ):
            semantic_memory_use_reason = None
            semantic_signal = next(
                (
                    signal
                    for signal in memory_influence_signals
                    if signal.source_kind == "semantic"
                ),
                None,
            )
            semantic_memory_non_use_reason = (
                memory_influence_policy_decision.non_use_reasons.get(
                    semantic_signal.signal_ref
                )
                if semantic_signal is not None
                else "semantic_signal_not_eligible"
            )
        steps, constraints, success_criteria = self._apply_memory_causality_guidance(
            steps=steps,
            constraints=constraints,
            success_criteria=success_criteria,
            context=context,
            memory_decision=memory_decision,
            memory_influence_policy_decision=memory_influence_policy_decision,
            memory_influence_signals=memory_influence_signals,
        )
        steps, constraints, success_criteria = (
            self._apply_reviewed_procedural_playbook_guidance(
                steps=steps,
                constraints=constraints,
                success_criteria=success_criteria,
                context=context,
                memory_influence_policy_decision=memory_influence_policy_decision,
            )
        )
        steps, constraints, success_criteria = self._apply_reflection_influence(
            steps=steps,
            constraints=constraints,
            success_criteria=success_criteria,
            context=context,
            memory_influence_policy_decision=memory_influence_policy_decision,
            memory_influence_signals=memory_influence_signals,
        )
        steps, constraints, success_criteria = self._apply_reviewed_learning_influence(
            steps=steps,
            constraints=constraints,
            success_criteria=success_criteria,
            context=context,
            memory_influence_policy_decision=memory_influence_policy_decision,
            memory_influence_signals=memory_influence_signals,
        )
        memory_maintenance = self._memory_maintenance_decision(
            context,
            memory_decision=memory_decision,
        )
        steps, constraints, success_criteria = self._apply_memory_maintenance_guidance(
            steps=steps,
            constraints=constraints,
            success_criteria=success_criteria,
            memory_maintenance=memory_maintenance,
        )
        smallest_safe_next_action = self._apply_guided_memory_to_next_action(
            smallest_safe_next_action,
            context=context,
            memory_decision=memory_decision,
            memory_influence_policy_decision=memory_influence_policy_decision,
            memory_influence_signals=memory_influence_signals,
        )
        smallest_safe_next_action = self._apply_memory_maintenance_to_next_action(
            smallest_safe_next_action,
            memory_maintenance=memory_maintenance,
        )
        adaptive_intervention = self._adaptive_intervention(
            context,
            continuity_action=continuity_action,
            goal_conflict=goal_conflict,
            dominant_tension=dominant_tension,
            mind_disagreement_status=mind_disagreement_status,
            mind_validation_checkpoints=mind_validation_checkpoints,
            memory_decision=memory_decision,
        )
        (
            steps,
            constraints,
            success_criteria,
            smallest_safe_next_action,
            intervention_requires_human_validation,
        ) = self._apply_adaptive_intervention(
            steps=steps,
            constraints=constraints,
            success_criteria=success_criteria,
            smallest_safe_next_action=smallest_safe_next_action,
            adaptive_intervention=adaptive_intervention,
        )
        success_criteria = self._apply_workflow_lifecycle_success_criteria(
            success_criteria,
            context=context,
        )
        recommended_task_type = self._recommended_task_type(
            context,
            continuity_action=continuity_action,
        )
        requires_human_validation = self._requires_human_validation(
            context,
            risks=risks,
            continuity_action=continuity_action,
            open_loops=open_loops,
        )
        requires_human_validation = (
            requires_human_validation or intervention_requires_human_validation
        )
        capability_decision = self._capability_decision(
            context,
            goal=dominant_goal,
            recommended_task_type=recommended_task_type,
            requires_human_validation=requires_human_validation,
            adaptive_intervention=adaptive_intervention,
            specialist_hints=specialist_hints,
        )
        request_identity_policy = self._request_identity_policy(
            context,
            mission_goal=mission_goal,
            recommended_task_type=recommended_task_type,
            requires_human_validation=requires_human_validation,
            capability_decision=capability_decision,
            adaptive_intervention=adaptive_intervention,
        )
        mind_domain_specialist_contract = self._mind_domain_specialist_contract(
            primary_mind=context.primary_mind,
            primary_domain_driver=context.primary_domain_driver,
            primary_route=context.primary_route,
            specialist_hints=specialist_hints,
            arbitration_source=context.arbitration_source,
            capability_handoff_mode=capability_decision.handoff_mode,
        )
        plan_summary = self._build_summary(
            context,
            dominant_goal=dominant_goal,
            mission_goal=mission_goal,
            dominant_tension=dominant_tension,
            smallest_safe_next_action=smallest_safe_next_action,
            metacognitive_guidance=metacognitive_guidance,
            memory_decision=memory_decision,
            memory_maintenance=memory_maintenance,
            continuity_action=continuity_action,
            continuity_reason=continuity_reason,
            continuity_source=continuity_source,
            semantic_memory_anchor_refs=semantic_memory_anchor_refs,
            semantic_memory_evidence_refs=semantic_memory_evidence_refs,
            semantic_memory_use_reason=semantic_memory_use_reason,
            semantic_memory_non_use_reason=semantic_memory_non_use_reason,
        )
        if adaptive_intervention.applied:
            plan_summary = (
                f"{plan_summary}; adaptive_intervention="
                f"{adaptive_intervention.selected_action or 'none'}; "
                f"adaptive_intervention_trigger={adaptive_intervention.trigger or 'none'}; "
                "adaptive_intervention_effect="
                f"{adaptive_intervention.expected_effect or 'none'}"
            )
        if capability_decision.selected_mode:
            plan_summary = (
                f"{plan_summary}; capability_mode={capability_decision.selected_mode}; "
                "capability_authorization="
                f"{capability_decision.authorization_status or 'none'}"
            )
        if reflection_influence_status:
            plan_summary = (
                f"{plan_summary}; reflection_influence="
                f"{reflection_influence_status}"
            )
        if reviewed_learning_influence_status:
            plan_summary = (
                f"{plan_summary}; reviewed_learning_influence="
                f"{reviewed_learning_influence_status}"
            )
        plan_summary = (
            f"{plan_summary}; memory_influence_policy="
            f"{memory_influence_policy_decision.decision_status}; "
            "memory_influence_selected="
            f"{','.join(memory_influence_policy_decision.selected_refs) or 'none'}; "
            "memory_influence_ignored="
            f"{','.join(memory_influence_policy_decision.ignored_refs) or 'none'}"
        )
        plan_summary = (
            f"{plan_summary}; request_identity={request_identity_policy.status}; "
            f"request_authority={request_identity_policy.authority_level}; "
            f"request_confirmation={request_identity_policy.confirmation_mode}"
        )
        plan_summary = (
            f"{plan_summary}; workflow_policy="
            f"{workflow_policy_decision.application_status}; "
            f"workflow_policy_ref={workflow_policy_decision.policy_ref}; "
            f"workflow_policy_version={workflow_policy_decision.policy_version}"
        )
        if mind_domain_specialist_contract.summary:
            plan_summary = (
                f"{plan_summary}; mind_domain_specialist="
                f"{mind_domain_specialist_contract.status}; "
                f"mind_domain_specialist_fallback="
                f"{mind_domain_specialist_contract.fallback_mode or 'none'}"
            )
        rationale = self._build_rationale(
            context,
            risks=risks,
            dominant_goal=dominant_goal,
            mission_goal=mission_goal,
            dominant_tension=dominant_tension,
            metacognitive_guidance=metacognitive_guidance,
            memory_decision=memory_decision,
            memory_maintenance=memory_maintenance,
            continuity_action=continuity_action,
            goal_conflict=goal_conflict,
            continuity_reason=continuity_reason,
            semantic_memory_anchor_refs=semantic_memory_anchor_refs,
            semantic_memory_evidence_refs=semantic_memory_evidence_refs,
            semantic_memory_use_reason=semantic_memory_use_reason,
            semantic_memory_non_use_reason=semantic_memory_non_use_reason,
        )
        rationale = (
            f"{rationale}; adaptive_intervention_status={adaptive_intervention.status}; "
            f"adaptive_intervention_reason={adaptive_intervention.reason or 'none'}; "
            f"adaptive_intervention_trigger={adaptive_intervention.trigger or 'none'}; "
            "adaptive_intervention_expected_effect="
            f"{adaptive_intervention.expected_effect or 'none'}"
        )
        rationale = (
            f"{rationale}; capability_mode={capability_decision.selected_mode or 'none'}; "
            "capability_authorization="
            f"{capability_decision.authorization_status or 'none'}; "
            "capability_tool_class="
            f"{capability_decision.tool_class or 'none'}; "
            "capability_handoff_mode="
            f"{capability_decision.handoff_mode or 'none'}"
        )
        rationale = (
            f"{rationale}; reflection_influence_status="
            f"{reflection_influence_status or 'not_evaluated'}; "
            "reflection_influence_refs="
            f"{','.join(context.reflection_influence_refs or []) or 'none'}"
        )
        rationale = (
            f"{rationale}; reviewed_learning_influence_status="
            f"{reviewed_learning_influence_status or 'not_evaluated'}; "
            "reviewed_learning_influence_refs="
            f"{','.join(context.reviewed_learning_influence_refs or []) or 'none'}; "
            "reviewed_learning_influence_reason="
            f"{context.reviewed_learning_influence_reason or 'none'}"
        )
        rationale = (
            f"{rationale}; memory_influence_policy_status="
            f"{memory_influence_policy_decision.decision_status}; "
            "memory_influence_use_reasons="
            f"{memory_influence_policy_decision.use_reasons}; "
            "memory_influence_non_use_reasons="
            f"{memory_influence_policy_decision.non_use_reasons}"
        )
        rationale = (
            f"{rationale}; request_identity_status={request_identity_policy.status}; "
            f"request_authority={request_identity_policy.authority_level}; "
            f"request_risk={request_identity_policy.risk_profile}; "
            f"request_reversibility={request_identity_policy.reversibility_mode}; "
            f"request_confirmation={request_identity_policy.confirmation_mode}"
        )
        rationale = (
            f"{rationale}; workflow_policy_resolution="
            f"{workflow_policy_decision.resolution_status}; "
            f"workflow_policy_application="
            f"{workflow_policy_decision.application_status}; "
            f"workflow_policy_effects="
            f"{','.join(workflow_policy_decision.effects) or 'none'}; "
            f"workflow_policy_non_use="
            f"{workflow_policy_decision.non_use_reason or 'none'}"
        )
        rationale = (
            f"{rationale}; mind_domain_specialist_status="
            f"{mind_domain_specialist_contract.status}; "
            "mind_domain_specialist_chain="
            f"{mind_domain_specialist_contract.chain or 'none'}; "
            "mind_domain_specialist_override_mode="
            f"{mind_domain_specialist_contract.override_mode or 'none'}; "
            "mind_domain_specialist_fallback_mode="
            f"{mind_domain_specialist_contract.fallback_mode or 'none'}"
        )
        plan = DeliberativePlanContract(
            plan_summary=plan_summary,
            goal=dominant_goal,
            steps=steps,
            active_domains=context.active_domains or ["assistencia_pessoal_e_operacional"],
            active_minds=context.active_minds,
            constraints=constraints,
            canonical_domains=list(context.canonical_domains or []),
            primary_canonical_domain=context.primary_canonical_domain,
            primary_mind=context.primary_mind,
            primary_mind_family=context.primary_mind_family,
            primary_domain_driver=context.primary_domain_driver,
            arbitration_source=context.arbitration_source,
            primary_route=context.primary_route,
            mind_domain_specialist_contract_status=(
                mind_domain_specialist_contract.status
            ),
            mind_domain_specialist_contract_summary=(
                mind_domain_specialist_contract.summary
            ),
            mind_domain_specialist_contract_chain=(
                mind_domain_specialist_contract.chain
            ),
            mind_domain_specialist_active_specialist=(
                mind_domain_specialist_contract.active_specialist
            ),
            mind_domain_specialist_override_mode=(
                mind_domain_specialist_contract.override_mode
            ),
            mind_domain_specialist_fallback_mode=(
                mind_domain_specialist_contract.fallback_mode
            ),
            route_consumer_profile=context.route_consumer_profile,
            route_consumer_objective=context.route_consumer_objective,
            route_expected_deliverables=list(context.route_expected_deliverables or []),
            route_telemetry_focus=list(context.route_telemetry_focus or []),
            route_workflow_profile=context.route_workflow_profile,
            route_workflow_steps=list(context.route_workflow_steps or []),
            route_workflow_checkpoints=list(context.route_workflow_checkpoints or []),
            route_workflow_decision_points=list(
                context.route_workflow_decision_points or []
            ),
            workflow_lifecycle_transition=context.workflow_lifecycle_transition,
            workflow_lifecycle_resolution_status=(
                context.workflow_lifecycle_resolution_status
            ),
            workflow_lifecycle_resolution_reasons=list(
                context.workflow_lifecycle_resolution_reasons or []
            ),
            workflow_policy_decision=workflow_policy_decision,
            risks=risks,
            recommended_task_type=recommended_task_type,
            adapter_action_request=context.adapter_action_request,
            autonomy_action_kind=(
                context.adapter_action_request.action_kind
                if context.adapter_action_request is not None
                else None
            ),
            requires_human_validation=requires_human_validation,
            rationale=rationale,
            tensions_considered=tensions[:3],
            specialist_hints=specialist_hints[:3],
            success_criteria=success_criteria,
            specialist_resolution_summary=None,
            dominant_tension=dominant_tension,
            smallest_safe_next_action=smallest_safe_next_action,
            metacognitive_guidance_applied=metacognitive_guidance.applied,
            metacognitive_guidance_summary=metacognitive_guidance.summary,
            metacognitive_effects=metacognitive_guidance.effects,
            metacognitive_containment_recommendation=(
                metacognitive_guidance.containment_recommendation
            ),
            semantic_memory_source=semantic_memory_source,
            procedural_memory_source=(
                memory_decision.procedural_source
                if self._policy_selects_ref(
                    memory_influence_policy_decision,
                    self._procedural_memory_policy_ref(
                        context,
                        source=memory_decision.procedural_source,
                    ),
                )
                else None
            ),
            semantic_memory_effects=(
                list(memory_decision.semantic_effects)
                if self._policy_selects_kind(
                    memory_influence_policy_decision,
                    memory_influence_signals,
                    "semantic",
                )
                else []
            ),
            procedural_memory_effects=(
                list(memory_decision.procedural_effects)
                if self._policy_selects_ref(
                    memory_influence_policy_decision,
                    self._procedural_memory_policy_ref(
                        context,
                        source=memory_decision.procedural_source,
                    ),
                )
                else []
            ),
            semantic_memory_lifecycle=memory_decision.semantic_lifecycle,
            procedural_memory_lifecycle=memory_decision.procedural_lifecycle,
            semantic_memory_state=memory_decision.semantic_memory_state,
            procedural_memory_state=memory_decision.procedural_memory_state,
            semantic_memory_anchor_refs=semantic_memory_anchor_refs,
            semantic_memory_evidence_refs=semantic_memory_evidence_refs,
            semantic_memory_use_reason=semantic_memory_use_reason,
            semantic_memory_non_use_reason=semantic_memory_non_use_reason,
            memory_influence_policy_decision=memory_influence_policy_decision,
            memory_lifecycle_status=memory_decision.lifecycle_status,
            memory_review_status=memory_decision.review_status,
            memory_maintenance_status=memory_maintenance.status,
            memory_maintenance_reason=memory_maintenance.reason,
            memory_maintenance_fallback_mode=memory_maintenance.fallback_mode,
            context_compaction_status=context.context_compaction_status,
            cross_session_recall_status=context.cross_session_recall_status,
            memory_consolidation_status=memory_decision.consolidation_status,
            memory_fixation_status=memory_decision.fixation_status,
            memory_archive_status=memory_decision.archive_status,
            reflection_influence_status=reflection_influence_status,
            reflection_influence_refs=list(context.reflection_influence_refs or []),
            reflection_influence_summary=context.reflection_influence_summary,
            reflection_influence_workflow_profile=(
                context.reflection_influence_workflow_profile
            ),
            reviewed_learning_influence_status=reviewed_learning_influence_status,
            reviewed_learning_influence_refs=list(
                context.reviewed_learning_influence_refs or []
            ),
            reviewed_learning_influence_summary=(
                context.reviewed_learning_influence_summary
            ),
            reviewed_learning_influence_reason=(
                context.reviewed_learning_influence_reason
            ),
            procedural_artifact_status=context.procedural_artifact_status,
            procedural_artifact_ref=context.procedural_artifact_ref,
            procedural_artifact_version=context.procedural_artifact_version,
            procedural_artifact_summary=context.procedural_artifact_summary,
            project_ref=context.project_ref,
            objective_ref=context.objective_ref,
            work_item_refs=list(context.work_item_refs or []),
            checkpoint_refs=list(context.checkpoint_refs or []),
            artifact_refs=list(context.artifact_refs or []),
            objective_status=context.objective_status,
            next_action_ref=context.next_action_ref,
            mind_disagreement_status=mind_disagreement_status,
            mind_validation_checkpoints=mind_validation_checkpoints,
            capability_decision_status=capability_decision.status,
            capability_decision_objective=capability_decision.objective,
            capability_decision_reason=capability_decision.reason,
            capability_decision_selected_mode=capability_decision.selected_mode,
            capability_decision_authorization_status=(
                capability_decision.authorization_status
            ),
            capability_decision_fallback_mode=capability_decision.fallback_mode,
            capability_decision_tool_class=capability_decision.tool_class,
            capability_decision_handoff_mode=capability_decision.handoff_mode,
            capability_decision_eligible_capabilities=list(
                capability_decision.eligible_capabilities
            ),
            capability_decision_selected_capabilities=list(
                capability_decision.selected_capabilities
            ),
            request_identity_status=request_identity_policy.status,
            request_active_mission=request_identity_policy.active_mission,
            request_executive_posture=request_identity_policy.executive_posture,
            request_authority_level=request_identity_policy.authority_level,
            request_risk_profile=request_identity_policy.risk_profile,
            request_reversibility_mode=request_identity_policy.reversibility_mode,
            request_confirmation_mode=request_identity_policy.confirmation_mode,
            request_identity_summary=request_identity_policy.summary,
            request_identity_policy_refs=list(request_identity_policy.policy_refs),
            adaptive_intervention_status=adaptive_intervention.status,
            adaptive_intervention_reason=adaptive_intervention.reason,
            adaptive_intervention_trigger=adaptive_intervention.trigger,
            adaptive_intervention_selected_action=adaptive_intervention.selected_action,
            adaptive_intervention_expected_effect=adaptive_intervention.expected_effect,
            adaptive_intervention_effects=list(adaptive_intervention.effects),
            continuity_action=continuity_action,
            continuity_reason=continuity_reason,
            open_loops=open_loops,
            continuity_source=continuity_source,
            continuity_target_mission_id=(
                context.related_mission_id if continuity_source == "related_mission" else None
            ),
            continuity_target_goal=(
                context.related_mission_goal
                if continuity_source == "related_mission"
                else mission_goal
            ),
            continuity_replay_status=context.continuity_replay_status,
            continuity_recovery_mode=context.continuity_recovery_mode,
            continuity_resume_point=context.continuity_resume_point,
        )
        return self._validate_plan_contract(plan, context=context)

    def refine_task_plan(
        self,
        plan: DeliberativePlanContract,
        *,
        specialist_summary: str,
        specialist_contributions: list[SpecialistContributionContract],
    ) -> DeliberativePlanContract:
        """Refine a plan with subordinated specialist contributions."""

        if not specialist_contributions:
            return plan

        refined_steps = list(plan.steps)
        refined_constraints = list(plan.constraints)
        refined_risks = list(plan.risks)
        success_criteria = list(plan.success_criteria)
        requires_human_validation = plan.requires_human_validation
        open_loop_hints = list(plan.open_loops)

        for contribution in specialist_contributions:
            extra_step = self._specialist_step(contribution.specialist_type)
            if extra_step and extra_step not in refined_steps:
                refined_steps.append(extra_step)
            for finding in contribution.findings:
                if finding.startswith("constraint:"):
                    constraint = finding.removeprefix("constraint:").strip()
                    if constraint and constraint not in refined_constraints:
                        refined_constraints.append(constraint)
                elif finding.startswith("risk:"):
                    risk = finding.removeprefix("risk:").strip()
                    if risk and risk not in refined_risks:
                        refined_risks.append(risk)
                elif finding.startswith("open_loop:"):
                    loop = finding.removeprefix("open_loop:").strip()
                    if loop and loop not in open_loop_hints:
                        open_loop_hints.append(loop)
                elif finding.startswith("success:"):
                    criterion = finding.removeprefix("success:").strip()
                    if criterion and criterion not in success_criteria:
                        success_criteria.append(criterion)
            if contribution.specialist_type == GOVERNANCE_REVIEW_SPECIALIST:
                requires_human_validation = True

        if open_loop_hints:
            loop_constraint = (
                f"manter loops abertos sob controle: {', '.join(open_loop_hints[:2])}"
            )
            if loop_constraint not in refined_constraints:
                refined_constraints.append(loop_constraint)

        strategy_shift = self._mid_flow_cognitive_strategy_shift(
            plan=plan,
            specialist_summary=specialist_summary,
            specialist_contributions=specialist_contributions,
            open_loop_hints=open_loop_hints,
        )
        if strategy_shift.applied:
            shift_step = (
                "executar mudanca de estrategia cognitiva mid-flow: "
                f"{strategy_shift.summary}"
            )
            if shift_step not in refined_steps:
                refined_steps.insert(0, shift_step)
            shift_constraint = (
                "nao concluir a sintese final sem fechar a mudanca de estrategia "
                "cognitiva mid-flow"
            )
            if shift_constraint not in refined_constraints:
                refined_constraints.append(shift_constraint)
            shift_criterion = (
                "saida final deve explicitar como a mudanca de estrategia "
                "cognitiva resolveu o impasse ativo"
            )
            if shift_criterion not in success_criteria:
                success_criteria.append(shift_criterion)

        adaptive_intervention = self._adaptive_intervention_from_specialist_review(
            plan=plan,
            specialist_summary=specialist_summary,
            specialist_contributions=specialist_contributions,
            open_loop_hints=open_loop_hints,
        )
        (
            refined_steps,
            refined_constraints,
            success_criteria,
            refined_next_action,
            adaptive_requires_human_validation,
        ) = self._apply_adaptive_intervention(
            steps=refined_steps,
            constraints=refined_constraints,
            success_criteria=success_criteria,
            smallest_safe_next_action=(
                strategy_shift.next_action or plan.smallest_safe_next_action
            ),
            adaptive_intervention=adaptive_intervention,
        )
        requires_human_validation = (
            requires_human_validation or adaptive_requires_human_validation
        )
        capability_decision = self._capability_decision_from_plan(
            plan=plan,
            recommended_task_type=plan.recommended_task_type,
            requires_human_validation=requires_human_validation,
            adaptive_intervention=adaptive_intervention,
            specialist_hints=(
                list(plan.specialist_hints)
                if plan.specialist_hints
                else [item.specialist_type for item in specialist_contributions]
            ),
        )
        mind_domain_specialist_contract = self._mind_domain_specialist_contract(
            primary_mind=plan.primary_mind,
            primary_domain_driver=plan.primary_domain_driver,
            primary_route=plan.primary_route,
            specialist_hints=(
                [item.specialist_type for item in specialist_contributions]
                if specialist_contributions
                else (
                    list(plan.specialist_hints)
                    if plan.specialist_hints
                    else [item.specialist_type for item in specialist_contributions]
                )
            ),
            arbitration_source=plan.arbitration_source,
            capability_handoff_mode=capability_decision.handoff_mode,
        )

        resolution_summary = self._specialist_resolution_summary(
            specialist_contributions,
            specialist_summary,
        )
        if plan.workflow_lifecycle_transition is not None:
            refined_success_criteria: list[str] = []
            for criterion in [
                *plan.workflow_lifecycle_transition.active_success_criteria,
                *success_criteria,
            ]:
                normalized = criterion.strip()
                if normalized and normalized not in refined_success_criteria:
                    refined_success_criteria.append(normalized)
        else:
            refined_success_criteria = success_criteria[:8]
        return replace(
            plan,
            steps=refined_steps[:6],
            constraints=refined_constraints[:9],
            risks=refined_risks,
            requires_human_validation=requires_human_validation,
            success_criteria=refined_success_criteria,
            specialist_resolution_summary=resolution_summary,
            open_loops=open_loop_hints[:3],
            smallest_safe_next_action=refined_next_action,
            mind_domain_specialist_contract_status=(
                mind_domain_specialist_contract.status
            ),
            mind_domain_specialist_contract_summary=(
                mind_domain_specialist_contract.summary
            ),
            mind_domain_specialist_contract_chain=(
                mind_domain_specialist_contract.chain
            ),
            mind_domain_specialist_active_specialist=(
                mind_domain_specialist_contract.active_specialist
            ),
            mind_domain_specialist_override_mode=(
                mind_domain_specialist_contract.override_mode
            ),
            mind_domain_specialist_fallback_mode=(
                mind_domain_specialist_contract.fallback_mode
            ),
            capability_decision_status=capability_decision.status,
            capability_decision_objective=capability_decision.objective,
            capability_decision_reason=capability_decision.reason,
            capability_decision_selected_mode=capability_decision.selected_mode,
            capability_decision_authorization_status=(
                capability_decision.authorization_status
            ),
            capability_decision_fallback_mode=capability_decision.fallback_mode,
            capability_decision_tool_class=capability_decision.tool_class,
            capability_decision_handoff_mode=capability_decision.handoff_mode,
            capability_decision_eligible_capabilities=list(
                capability_decision.eligible_capabilities
            ),
            capability_decision_selected_capabilities=list(
                capability_decision.selected_capabilities
            ),
            adaptive_intervention_status=adaptive_intervention.status,
            adaptive_intervention_reason=adaptive_intervention.reason,
            adaptive_intervention_trigger=adaptive_intervention.trigger,
            adaptive_intervention_selected_action=adaptive_intervention.selected_action,
            adaptive_intervention_expected_effect=adaptive_intervention.expected_effect,
            adaptive_intervention_effects=list(adaptive_intervention.effects),
            cognitive_strategy_shift_applied=strategy_shift.applied,
            cognitive_strategy_shift_summary=strategy_shift.summary,
            cognitive_strategy_shift_trigger=strategy_shift.trigger,
            cognitive_strategy_shift_effects=list(strategy_shift.effects),
            rationale=(
                    f"{plan.rationale}; resolucao_especialistas={resolution_summary}; "
                    "mind_domain_specialist_status="
                    f"{mind_domain_specialist_contract.status}; "
                    "mind_domain_specialist_override_mode="
                    f"{mind_domain_specialist_contract.override_mode or 'none'}; "
                    "mind_domain_specialist_fallback_mode="
                    f"{mind_domain_specialist_contract.fallback_mode or 'none'}; "
                    f"adaptive_intervention_status={adaptive_intervention.status}; "
                    f"adaptive_intervention_reason={adaptive_intervention.reason or 'none'}; "
                    f"capability_mode={capability_decision.selected_mode or 'none'}; "
                    "capability_authorization="
                    f"{capability_decision.authorization_status or 'none'}"
                if not strategy_shift.applied or not strategy_shift.summary
                else (
                    f"{plan.rationale}; resolucao_especialistas={resolution_summary}; "
                    "mind_domain_specialist_status="
                    f"{mind_domain_specialist_contract.status}; "
                    "mind_domain_specialist_override_mode="
                    f"{mind_domain_specialist_contract.override_mode or 'none'}; "
                    "mind_domain_specialist_fallback_mode="
                    f"{mind_domain_specialist_contract.fallback_mode or 'none'}; "
                    f"adaptive_intervention_status={adaptive_intervention.status}; "
                    f"adaptive_intervention_reason={adaptive_intervention.reason or 'none'}; "
                    f"capability_mode={capability_decision.selected_mode or 'none'}; "
                    "capability_authorization="
                    f"{capability_decision.authorization_status or 'none'}; "
                    f"mudanca_estrategia_mid_flow={strategy_shift.trigger}:"
                    f"{strategy_shift.summary}"
                )
            ),
        )

    def _mid_flow_cognitive_strategy_shift(
        self,
        *,
        plan: DeliberativePlanContract,
        specialist_summary: str,
        specialist_contributions: list[SpecialistContributionContract],
        open_loop_hints: list[str],
    ) -> CognitiveStrategyShift:
        if not specialist_contributions or not plan.route_workflow_profile:
            return CognitiveStrategyShift(False, None, None, [])

        unresolved_risks = 0
        unresolved_constraints = 0
        unresolved_open_loops = len(open_loop_hints)
        for contribution in specialist_contributions:
            for finding in contribution.findings:
                if finding.startswith("risk:"):
                    unresolved_risks += 1
                elif finding.startswith("constraint:"):
                    unresolved_constraints += 1
                elif finding.startswith("open_loop:"):
                    unresolved_open_loops += 1

        disagreement_status = plan.mind_disagreement_status or "not_applicable"
        if disagreement_status not in {"validation_required", "deep_review_required"}:
            return CognitiveStrategyShift(False, None, None, [])
        if (unresolved_risks + unresolved_constraints + unresolved_open_loops) == 0:
            return CognitiveStrategyShift(False, None, None, [])

        workflow_checkpoint = self._present_contract_label(
            plan.route_workflow_checkpoints[0] if plan.route_workflow_checkpoints else None
        )
        workflow_decision = self._present_contract_label(
            plan.route_workflow_decision_points[0]
            if plan.route_workflow_decision_points
            else None
        )
        open_loop = open_loop_hints[0] if open_loop_hints else None

        trigger = (
            "deep_review_impasse"
            if disagreement_status == "deep_review_required"
            else "guided_validation_impasse"
        )
        summary_parts = [
            "revisao especializada manteve tensao aberta sob workflow governado"
        ]
        if workflow_checkpoint:
            summary_parts.append(f"checkpoint ativo {workflow_checkpoint}")
        if workflow_decision:
            summary_parts.append(f"gate {workflow_decision}")
        if open_loop:
            summary_parts.append(f"loop {open_loop}")
        if specialist_summary:
            summary_parts.append(
                f"sintese especializada: {specialist_summary.split(';', maxsplit=1)[0]}"
            )
        summary = "; ".join(summary_parts)
        next_action = (
            f"revisar {workflow_checkpoint} antes da sintese final"
            if workflow_checkpoint
            else (
                f"resolver {open_loop} antes da sintese final"
                if open_loop
                else "revalidar o framing cognitivo antes da sintese final"
            )
        )
        return CognitiveStrategyShift(
            applied=True,
            summary=summary,
            trigger=trigger,
            effects=[
                "steps",
                "constraints",
                "success_criteria",
                "smallest_safe_next_action",
            ],
            next_action=next_action,
        )

    def _validate_plan_contract(
        self,
        plan: DeliberativePlanContract,
        *,
        context: PlanningContext,
    ) -> DeliberativePlanContract:
        validation = validate_contract_instance(
            plan,
            schema=DELIBERATIVE_PLAN_SCHEMA,
        )
        if validation.status == "coherent":
            return replace(
                plan,
                contract_validation_status="coherent",
                contract_validation_errors=[],
                contract_validation_retry_applied=False,
            )

        repaired_plan = self._repair_plan_contract(
            plan,
            context=context,
            errors=validation.errors,
        )
        repaired_validation = validate_contract_instance(
            repaired_plan,
            schema=DELIBERATIVE_PLAN_SCHEMA,
        )
        repaired_status = (
            "repaired" if repaired_validation.status == "coherent" else "invalid"
        )
        return replace(
            repaired_plan,
            contract_validation_status=repaired_status,
            contract_validation_errors=(
                list(validation.errors)
                if repaired_status == "repaired"
                else list(repaired_validation.errors)
            ),
            contract_validation_retry_applied=True,
        )

    def _capability_decision(
        self,
        context: PlanningContext,
        *,
        goal: str,
        recommended_task_type: str,
        requires_human_validation: bool,
        adaptive_intervention: AdaptiveIntervention,
        specialist_hints: list[str],
    ) -> CapabilityDecision:
        workflow_profile = context.route_workflow_profile or "default_workflow"
        objective = context.route_consumer_objective or goal
        eligible_capabilities = ["core_reasoning"]
        if context.knowledge_snippets or context.active_domains:
            eligible_capabilities.append("knowledge_retrieval")

        specialist_handoff_eligible = bool(specialist_hints) and not context.conversation_only
        if specialist_handoff_eligible:
            eligible_capabilities.append("specialist_handoff")

        local_operation_eligible = (
            not context.conversation_only
            and context.preferred_response_mode == "plan_and_operate"
            and recommended_task_type == "draft_plan"
        )
        if local_operation_eligible:
            eligible_capabilities.append("local_safe_operation")

        external_adapter_eligible = (
            not context.conversation_only and context.adapter_action_request is not None
        )
        if external_adapter_eligible:
            eligible_capabilities.append("supervised_external_adapter")

        if adaptive_intervention.selected_action == "clarification_checkpoint":
            return CapabilityDecision(
                status="contained",
                objective=objective,
                reason=(
                    f"workflow {workflow_profile} exige clarificacao soberana antes de "
                    "qualquer handoff ou operacao local"
                ),
                selected_mode="clarification_only",
                authorization_status="clarification_required",
                fallback_mode="clarifying_guidance",
                tool_class=None,
                handoff_mode="none",
                eligible_capabilities=eligible_capabilities,
                selected_capabilities=["core_reasoning"],
            )

        if adaptive_intervention.selected_action == "safe_containment":
            return CapabilityDecision(
                status="contained",
                objective=objective,
                reason=(
                    f"workflow {workflow_profile} preserva contencao governada ate "
                    "confirmacao explicita da direcao segura"
                ),
                selected_mode="contained_guidance",
                authorization_status="human_validation_required",
                fallback_mode="safe_containment_response",
                tool_class=None,
                handoff_mode="none",
                eligible_capabilities=eligible_capabilities,
                selected_capabilities=["core_reasoning"],
            )

        selected_capabilities = ["core_reasoning"]
        handoff_mode = "none"
        tool_class = None
        fallback_mode = "core_guidance_only"

        if specialist_handoff_eligible:
            selected_capabilities.append("specialist_handoff")
            handoff_mode = "through_core_only"
            fallback_mode = "core_guidance_without_handoff"

        if requires_human_validation:
            return CapabilityDecision(
                status="resolved",
                objective=objective,
                reason=(
                    f"workflow {workflow_profile} exige validacao humana; "
                    "capacidades ficam contidas em guidance soberano"
                ),
                selected_mode=(
                    "core_with_specialist_handoff"
                    if specialist_handoff_eligible
                    else "core_guidance_only"
                ),
                authorization_status="human_validation_required",
                fallback_mode="analysis_only",
                tool_class=None,
                handoff_mode=handoff_mode,
                eligible_capabilities=eligible_capabilities,
                selected_capabilities=selected_capabilities,
            )

        if external_adapter_eligible:
            selected_capabilities.append("supervised_external_adapter")
            return CapabilityDecision(
                status="resolved",
                objective=objective,
                reason=(
                    f"workflow {workflow_profile} recebeu pedido tipado de adapter; "
                    "qualquer autorizacao permanece sujeita a registry e governanca"
                ),
                selected_mode="core_with_supervised_external_operation",
                authorization_status="governance_review_required",
                fallback_mode="core_guidance_without_adapter_grant",
                tool_class="supervised_external_adapter",
                handoff_mode=handoff_mode,
                eligible_capabilities=eligible_capabilities,
                selected_capabilities=selected_capabilities,
            )

        if local_operation_eligible:
            selected_capabilities.append("local_safe_operation")
            return CapabilityDecision(
                status="resolved",
                objective=objective,
                reason=(
                    f"workflow {workflow_profile} e response mode plan and operate "
                    "permitem operacao local bounded sob governanca"
                ),
                selected_mode="core_with_local_operation",
                authorization_status="governance_review_required",
                fallback_mode="core_guidance_without_operation",
                tool_class="local_artifact_generation",
                handoff_mode=handoff_mode,
                eligible_capabilities=eligible_capabilities,
                selected_capabilities=selected_capabilities,
            )

        return CapabilityDecision(
            status="resolved",
            objective=objective,
            reason=(
                f"workflow {workflow_profile} permanece em guidance soberano "
                "sem operacao local adicional"
            ),
            selected_mode=(
                "core_with_specialist_handoff"
                if specialist_handoff_eligible
                else "core_guidance_only"
            ),
            authorization_status=(
                "pre_authorized_internal"
                if specialist_handoff_eligible
                else "pre_authorized"
            ),
            fallback_mode=fallback_mode,
            tool_class=tool_class,
            handoff_mode=handoff_mode,
            eligible_capabilities=eligible_capabilities,
            selected_capabilities=selected_capabilities,
        )

    def _capability_decision_from_plan(
        self,
        *,
        plan: DeliberativePlanContract,
        recommended_task_type: str,
        requires_human_validation: bool,
        adaptive_intervention: AdaptiveIntervention,
        specialist_hints: list[str],
    ) -> CapabilityDecision:
        context = PlanningContext(
            intent="refined_plan",
            query=plan.goal,
            recovered_context=[],
            active_domains=list(plan.active_domains),
            active_minds=list(plan.active_minds),
            knowledge_snippets=[],
            risk_markers=[],
            requires_clarification=(
                adaptive_intervention.selected_action == "clarification_checkpoint"
            ),
            preferred_response_mode=(
                "plan_and_operate"
                if recommended_task_type == "draft_plan"
                else "analysis_only"
            ),
            route_consumer_objective=plan.route_consumer_objective,
            route_workflow_profile=plan.route_workflow_profile,
            workflow_lifecycle_transition=plan.workflow_lifecycle_transition,
            adapter_action_request=plan.adapter_action_request,
        )
        return self._capability_decision(
            context,
            goal=plan.goal,
            recommended_task_type=recommended_task_type,
            requires_human_validation=requires_human_validation,
            adaptive_intervention=adaptive_intervention,
            specialist_hints=specialist_hints,
        )

    def _request_identity_policy(
        self,
        context: PlanningContext,
        *,
        mission_goal: str,
        recommended_task_type: str,
        requires_human_validation: bool,
        capability_decision: CapabilityDecision,
        adaptive_intervention: AdaptiveIntervention,
    ) -> RequestIdentityPolicy:
        executive_posture = context.identity_mode or context.preferred_response_mode
        active_mission = mission_goal or SYSTEM_IDENTITY.mission_statement
        authority_level = self._request_authority_level(
            recommended_task_type=recommended_task_type,
            capability_decision=capability_decision,
            adaptive_intervention=adaptive_intervention,
        )
        risk_profile = self._request_risk_profile(
            context=context,
            requires_human_validation=requires_human_validation,
            adaptive_intervention=adaptive_intervention,
            capability_decision=capability_decision,
        )
        reversibility_mode = self._request_reversibility_mode(
            capability_decision=capability_decision,
            requires_human_validation=requires_human_validation,
        )
        confirmation_mode = self._request_confirmation_mode(
            capability_decision=capability_decision,
            requires_human_validation=requires_human_validation,
        )
        summary = (
            f"mission={active_mission}; posture={executive_posture}; "
            f"authority={authority_level}; risk={risk_profile}; "
            f"reversibility={reversibility_mode}; confirmation={confirmation_mode}"
        )
        return RequestIdentityPolicy(
            status="resolved",
            active_mission=active_mission,
            executive_posture=executive_posture,
            authority_level=authority_level,
            risk_profile=risk_profile,
            reversibility_mode=reversibility_mode,
            confirmation_mode=confirmation_mode,
            summary=summary,
            policy_refs=["policy://request-identity/default"],
        )

    @staticmethod
    def _request_authority_level(
        *,
        recommended_task_type: str,
        capability_decision: CapabilityDecision,
        adaptive_intervention: AdaptiveIntervention,
    ) -> str:
        if adaptive_intervention.selected_action == "clarification_checkpoint":
            return "clarification_only"
        if capability_decision.selected_mode == "contained_guidance":
            return "contained_guidance"
        if capability_decision.selected_mode == "core_with_local_operation":
            return "bounded_execution"
        if capability_decision.selected_mode == "core_with_specialist_handoff":
            return "core_mediated_specialist"
        if recommended_task_type == "produce_analysis_brief":
            return "analysis_only"
        return "bounded_guidance"

    @staticmethod
    def _request_risk_profile(
        *,
        context: PlanningContext,
        requires_human_validation: bool,
        adaptive_intervention: AdaptiveIntervention,
        capability_decision: CapabilityDecision,
    ) -> str:
        if adaptive_intervention.selected_action in {
            "clarification_checkpoint",
            "safe_containment",
        }:
            return "contained_review"
        if capability_decision.selected_mode == "core_with_local_operation":
            return "governed_caution"
        if requires_human_validation or context.risk_markers:
            return "governed_caution"
        return "bounded_confidence"

    @staticmethod
    def _request_reversibility_mode(
        *,
        capability_decision: CapabilityDecision,
        requires_human_validation: bool,
    ) -> str:
        if requires_human_validation:
            return "prefer_reversible_change"
        if capability_decision.tool_class is not None:
            return "prefer_reversible_change"
        return "analysis_reversible"

    @staticmethod
    def _request_confirmation_mode(
        *,
        capability_decision: CapabilityDecision,
        requires_human_validation: bool,
    ) -> str:
        if requires_human_validation or capability_decision.authorization_status in {
            "human_validation_required",
            "clarification_required",
        }:
            return "explicit_confirmation_required"
        # Governance review is an in-runtime policy decision, not human evidence.
        # The autonomy ladder raises this bounded recommendation to exact
        # confirmation for confirm-before-action, supervised external actions,
        # or an explicitly stricter operator request.
        if capability_decision.authorization_status == "governance_review_required":
            return "bounded_autonomy"
        if capability_decision.authorization_status == "authorized_with_conditions":
            return "conditional_confirmation"
        return "bounded_autonomy"

    @staticmethod
    def _mind_domain_specialist_contract(
        *,
        primary_mind: str | None,
        primary_domain_driver: str | None,
        primary_route: str | None,
        specialist_hints: list[str],
        arbitration_source: str | None,
        capability_handoff_mode: str | None,
    ):
        return build_mind_domain_specialist_contract(
            primary_mind=primary_mind,
            primary_domain_driver=primary_domain_driver,
            primary_route=primary_route,
            planned_specialists=list(specialist_hints),
            arbitration_source=arbitration_source,
            capability_handoff_mode=capability_handoff_mode,
        )

    def _adaptive_intervention(
        self,
        context: PlanningContext,
        *,
        continuity_action: str,
        goal_conflict: str | None,
        dominant_tension: str,
        mind_disagreement_status: str,
        mind_validation_checkpoints: list[str],
        memory_decision,
    ) -> AdaptiveIntervention:
        if context.requires_clarification:
            return AdaptiveIntervention(
                applied=True,
                status="applied",
                reason="pedido ainda exige checkpoint soberano de clarificacao",
                trigger="clarification_required",
                selected_action="clarification_checkpoint",
                expected_effect=(
                    "contain execution until the intent and expected outcome "
                    "are explicit"
                ),
                effects=[
                    "steps",
                    "constraints",
                    "success_criteria",
                    "smallest_safe_next_action",
                ],
                next_action="executar checkpoint de clarificacao antes de qualquer execucao",
            )
        if (
            context.continuity_requires_manual_resume
            or continuity_action == "reformular"
            or goal_conflict is not None
        ):
            return AdaptiveIntervention(
                applied=True,
                status="applied",
                reason="continuidade recuperada ou conflito de missao exige contencao governada",
                trigger=(
                    "manual_resume_required"
                    if context.continuity_requires_manual_resume
                    else "mission_conflict_detected"
                ),
                selected_action="safe_containment",
                expected_effect=(
                    "freeze unsafe continuity until a governed direction is "
                    "explicitly confirmed"
                ),
                effects=[
                    "steps",
                    "constraints",
                    "success_criteria",
                    "smallest_safe_next_action",
                    "requires_human_validation",
                ],
                next_action="conter a continuidade ativa e validar a direcao antes de operar",
                requires_human_validation=True,
            )
        if (
            memory_decision.review_status == "review_recommended"
            or context.memory_corpus_status == "review_recommended"
            or context.memory_retention_pressure == "high"
        ):
            memory_review_candidate = AdaptiveIntervention(
                applied=True,
                status="applied",
                reason="pressao de memoria ou corpus governado exige checkpoint de revisao",
                trigger=(
                    "memory_retention_pressure_high"
                    if context.memory_retention_pressure == "high"
                    else "memory_review_recommended"
                ),
                selected_action="memory_review_checkpoint",
                expected_effect="stabilize recall usage before final synthesis or reuse expansion",
                effects=[
                    "steps",
                    "constraints",
                    "success_criteria",
                    "smallest_safe_next_action",
                ],
                next_action=(
                    "executar checkpoint de memoria antes da sintese final"
                    if not context.memory_corpus_status
                    else (
                        "executar checkpoint de memoria antes da sintese final: "
                        f"{context.memory_corpus_status}"
                    )
                ),
            )
        else:
            memory_review_candidate = None
        if mind_disagreement_status in {"validation_required", "deep_review_required"}:
            checkpoint = mind_validation_checkpoints[0] if mind_validation_checkpoints else None
            reason = (
                "discordancia entre mentes exige reavaliacao especializada antes do fechamento"
            )
            if dominant_tension:
                reason = f"{reason}: {dominant_tension}"
            specialist_candidate = AdaptiveIntervention(
                applied=True,
                status="applied",
                reason=reason,
                trigger=(
                    "deep_review_required"
                    if mind_disagreement_status == "deep_review_required"
                    else "mind_validation_required"
                ),
                selected_action="specialist_reevaluation",
                expected_effect=(
                    "force governed specialist reevaluation before the final "
                    "synthesis closes the active tension"
                ),
                effects=[
                    "steps",
                    "constraints",
                    "success_criteria",
                    "smallest_safe_next_action",
                ],
                next_action=(
                    f"executar reavaliacao especializada: {checkpoint}"
                    if checkpoint
                    else "executar reavaliacao especializada antes da sintese final"
                ),
                requires_human_validation=False,
            )
        else:
            specialist_candidate = None
        selected = self._select_workflow_adaptive_intervention(
            workflow_profile=context.route_workflow_profile,
            candidates=[
                candidate
                for candidate in (memory_review_candidate, specialist_candidate)
                if candidate is not None
            ],
        )
        if selected is not None:
            return selected
        return AdaptiveIntervention(
            applied=False,
            status="not_applicable",
            reason=None,
            trigger=None,
            selected_action=None,
            expected_effect=None,
            effects=[],
        )

    def _adaptive_intervention_from_specialist_review(
        self,
        *,
        plan: DeliberativePlanContract,
        specialist_summary: str,
        specialist_contributions: list[SpecialistContributionContract],
        open_loop_hints: list[str],
    ) -> AdaptiveIntervention:
        unresolved_findings = sum(
            1
            for contribution in specialist_contributions
            for finding in contribution.findings
            if finding.startswith(("risk:", "constraint:", "open_loop:", "success:"))
        )
        current_plan_intervention = (
            AdaptiveIntervention(
                applied=plan.adaptive_intervention_status == "applied",
                status=plan.adaptive_intervention_status or "not_applicable",
                reason=plan.adaptive_intervention_reason,
                trigger=plan.adaptive_intervention_trigger,
                selected_action=plan.adaptive_intervention_selected_action,
                expected_effect=plan.adaptive_intervention_expected_effect,
                effects=list(plan.adaptive_intervention_effects),
                next_action=plan.smallest_safe_next_action,
                requires_human_validation=(
                    plan.adaptive_intervention_selected_action
                    == "safe_containment"
                ),
            )
            if plan.adaptive_intervention_status == "applied"
            and plan.adaptive_intervention_selected_action
            else None
        )
        if (
            specialist_contributions
            and plan.mind_disagreement_status in {"validation_required", "deep_review_required"}
            and unresolved_findings > 0
        ):
            focus = open_loop_hints[0] if open_loop_hints else specialist_summary
            specialist_candidate = AdaptiveIntervention(
                applied=True,
                status="applied",
                reason=(
                    "revisao especializada preservou tensao ativa e exige nova convergencia "
                    f"antes do fechamento: {focus}"
                ),
                trigger=(
                    "deep_review_impasse"
                    if plan.mind_disagreement_status == "deep_review_required"
                    else "guided_validation_impasse"
                ),
                selected_action="specialist_reevaluation",
                expected_effect=(
                    "close specialist disagreement under governed review "
                    "before the final synthesis"
                ),
                effects=[
                    "steps",
                    "constraints",
                    "success_criteria",
                    "smallest_safe_next_action",
                ],
                next_action=(
                    f"executar reavaliacao especializada sobre {focus}"
                    if focus
                    else "executar reavaliacao especializada antes da sintese final"
                ),
                requires_human_validation=False,
            )
            selected = self._select_workflow_adaptive_intervention(
                workflow_profile=plan.route_workflow_profile,
                candidates=[
                    candidate
                    for candidate in (current_plan_intervention, specialist_candidate)
                    if candidate is not None
                ],
            )
            if selected is not None:
                return selected
        if current_plan_intervention is not None:
            return current_plan_intervention
        return AdaptiveIntervention(
            applied=False,
            status="not_applicable",
            reason=None,
            trigger=None,
            selected_action=None,
            expected_effect=None,
            effects=[],
        )

    def _select_workflow_adaptive_intervention(
        self,
        *,
        workflow_profile: str | None,
        candidates: list[AdaptiveIntervention],
    ) -> AdaptiveIntervention | None:
        if not candidates:
            return None
        if len(candidates) == 1:
            return candidates[0]

        priority = workflow_runtime_guidance(
            workflow_profile
        ).adaptive_intervention_priority
        priority_map = {
            action: index for index, action in enumerate(priority)
        }
        selected = min(
            candidates,
            key=lambda candidate: priority_map.get(
                candidate.selected_action or "",
                len(priority_map),
            ),
        )
        competing_actions = [
            candidate.selected_action
            for candidate in candidates
            if candidate.selected_action and candidate.selected_action != selected.selected_action
        ]
        if not competing_actions:
            return selected
        workflow_label = workflow_profile or "default_workflow"
        competing_labels = ", ".join(competing_actions)
        selection_reason = (
            f"{selected.reason}; prioridade soberana de {workflow_label} favoreceu "
            f"{selected.selected_action} sobre {competing_labels}"
            if selected.reason
            else (
                f"prioridade soberana de {workflow_label} favoreceu "
                f"{selected.selected_action} sobre {competing_labels}"
            )
        )
        return replace(selected, reason=selection_reason)

    def _apply_adaptive_intervention(
        self,
        *,
        steps: list[str],
        constraints: list[str],
        success_criteria: list[str],
        smallest_safe_next_action: str | None,
        adaptive_intervention: AdaptiveIntervention,
    ) -> tuple[list[str], list[str], list[str], str | None, bool]:
        if not adaptive_intervention.applied or not adaptive_intervention.selected_action:
            return (
                steps,
                constraints,
                success_criteria,
                smallest_safe_next_action,
                False,
            )

        updated_steps = list(steps)
        updated_constraints = list(constraints)
        updated_success = list(success_criteria)

        constraint_map = {
            "clarification_checkpoint": (
                "nao operar enquanto o objetivo e o resultado esperado permanecerem ambiguos"
            ),
            "safe_containment": (
                "manter contencao governada ate confirmar direcao segura e auditavel"
            ),
            "memory_review_checkpoint": (
                "nao expandir o uso de memoria guiada sem checkpoint de revisao soberano"
            ),
            "specialist_reevaluation": (
                "nao encerrar a sintese final sem reavaliacao especializada governada"
            ),
        }
        success_map = {
            "clarification_checkpoint": (
                "saida final deve mostrar que a clarificacao fechou a ambiguidade operacional"
            ),
            "safe_containment": (
                "saida final deve explicitar como a contencao preservou a direcao segura"
            ),
            "memory_review_checkpoint": (
                "saida final deve explicitar como o checkpoint de memoria estabilizou a resposta"
            ),
            "specialist_reevaluation": (
                "saida final deve mostrar como a reavaliacao especializada fechou a tensao ativa"
            ),
        }
        intervention_constraint = constraint_map[adaptive_intervention.selected_action]
        if intervention_constraint not in updated_constraints:
            updated_constraints.append(intervention_constraint)
        intervention_success = success_map[adaptive_intervention.selected_action]
        if intervention_success not in updated_success:
            updated_success.append(intervention_success)

        if adaptive_intervention.selected_action == "clarification_checkpoint":
            intervention_step = (
                "executar checkpoint de clarificacao antes de qualquer operacao"
            )
            if intervention_step not in updated_steps:
                updated_steps.insert(0, intervention_step)
            next_action = adaptive_intervention.next_action or smallest_safe_next_action
        elif adaptive_intervention.selected_action == "safe_containment":
            if not any("contencao" in step for step in updated_steps[:2]):
                updated_steps.append(
                    "manter a continuidade sob contencao governada ate validacao explicita"
                )
            next_action = smallest_safe_next_action or adaptive_intervention.next_action
        elif adaptive_intervention.selected_action == "memory_review_checkpoint":
            if not any("checkpoint de memoria" in step for step in updated_steps):
                updated_steps.append("executar checkpoint de memoria antes da sintese final")
            next_action = smallest_safe_next_action or adaptive_intervention.next_action
        else:
            if not any("validacao cognitiva" in step for step in updated_steps):
                updated_steps.append(
                    "executar reavaliacao especializada antes da sintese final"
                )
            next_action = smallest_safe_next_action or adaptive_intervention.next_action

        return (
            updated_steps[:6],
            updated_constraints[:9],
            updated_success[:8],
            next_action,
            adaptive_intervention.requires_human_validation,
        )

    def _repair_plan_contract(
        self,
        plan: DeliberativePlanContract,
        *,
        context: PlanningContext,
        errors: list[str],
    ) -> DeliberativePlanContract:
        missing_fields = {
            error.removeprefix("missing_required_field:")
            for error in errors
            if error.startswith("missing_required_field:")
        }
        if not missing_fields:
            return plan

        goal = plan.goal or context.dominant_goal or context.query
        repair_fields: dict[str, object] = {}
        if "goal" in missing_fields:
            repair_fields["goal"] = goal or "manter leitura segura do objetivo atual"
        if "plan_summary" in missing_fields:
            repair_fields["plan_summary"] = (
                f"objetivo={goal or 'manter leitura segura do objetivo atual'}; "
                "validacao=repair_applied"
            )
        if "steps" in missing_fields:
            fallback_step = (
                plan.smallest_safe_next_action
                or "clarificar a menor proxima acao segura antes de operar"
            )
            repair_fields["steps"] = [fallback_step]
        if "active_domains" in missing_fields:
            repair_fields["active_domains"] = list(
                plan.active_domains
                or context.active_domains
                or ["assistencia_pessoal_e_operacional"]
            )
        if "active_minds" in missing_fields:
            repair_fields["active_minds"] = list(
                plan.active_minds or context.active_minds or ["mente_executiva"]
            )
        if "constraints" in missing_fields:
            repair_fields["constraints"] = list(plan.constraints) or [
                "preservar governanca, rastreabilidade e reversibilidade",
            ]
        if "risks" in missing_fields:
            repair_fields["risks"] = list(plan.risks) or [
                "nenhum risco material explicitado; manter revisao governada",
            ]
        if "recommended_task_type" in missing_fields:
            repair_fields["recommended_task_type"] = (
                plan.recommended_task_type or "general_response"
            )
        if "rationale" in missing_fields:
            repair_fields["rationale"] = (
                f"validacao_canonicidade=repair_applied; "
                f"objetivo_dominante={goal or 'indefinido'}"
            )
        if "success_criteria" in missing_fields:
            repair_fields["success_criteria"] = list(plan.success_criteria) or [
                "resposta deve permanecer coerente com o objetivo e a governanca",
            ]
        return replace(plan, **repair_fields)

    @staticmethod
    def _specialist_step(specialist_type: str) -> str | None:
        if specialist_type == OPERATIONAL_PLANNING_SPECIALIST:
            return "validar checkpoint intermediario apos a primeira etapa"
        if specialist_type == STRUCTURED_ANALYSIS_SPECIALIST:
            return "explicitar criterio dominante antes da conclusao final"
        if specialist_type == GOVERNANCE_REVIEW_SPECIALIST:
            return "confirmar limites normativos e condicoes de auditoria"
        return None

    def _build_steps(
        self,
        context: PlanningContext,
        *,
        continuity_action: str,
        mission_goal: str,
        goal_conflict: str | None,
        open_loops: list[str],
    ) -> list[str]:
        loop_focus = self._open_loop_focus(open_loops)
        guidance = workflow_runtime_guidance(context.route_workflow_profile)
        if context.continuity_requires_manual_resume:
            resume_point = context.continuity_resume_point or "ultimo checkpoint consistente"
            steps = [
                f"revisar o ponto de retomada antes de continuar: {resume_point}",
                "conter a continuidade em modo governado ate validacao explicita",
                "retomar o fluxo apenas depois de confirmar a direcao segura",
            ]
        elif context.requires_clarification:
            steps = [
                "clarificar a leitura atual do pedido",
                "pedir confirmacao do objetivo ou do resultado esperado",
                "adiar qualquer operacao ate haver direcao suficiente",
            ]
        elif continuity_action == "reformular":
            steps = [
                "explicitar o conflito entre o novo pedido e a missao ativa",
                "decidir se o objetivo atual substitui, adia ou preserva a missao em curso",
                "manter a resposta em orientacao governavel antes de qualquer operacao",
            ]
        elif continuity_action == "retomar":
            related_goal = context.related_mission_goal or mission_goal
            steps = [
                f"retomar a linha de continuidade relacionada: {related_goal}",
                "explicitar por que a retomada relacionada vence abrir um escopo novo",
                "reancorar a resposta no objetivo relacionado antes de operar",
            ]
        elif context.intent == "analysis":
            steps = [
                "consolidar o contexto e a evidencia relevante",
                "comparar trade-offs e implicacoes principais",
                "entregar recomendacao argumentada sem executar mudanca",
            ]
        elif context.intent == "planning":
            steps = [
                "definir o objetivo dominante e o criterio de sucesso",
                "decompor em etapas reversiveis e priorizadas",
                "executar apenas a menor proxima acao segura quando apropriado",
            ]
        else:
            steps = [
                "interpretar o objetivo imediato sem ampliar escopo",
                "fornecer orientacao executiva compacta e coerente",
            ]

        if (
            continuity_action == "continuar"
            and len(steps) < 5
            and not context.continuity_requires_manual_resume
        ):
            if loop_focus:
                steps.insert(0, f"retomar o loop principal da missao: {loop_focus}")
            else:
                steps.insert(0, "continuar o fio condutor da missao antes de abrir novo escopo")
        elif continuity_action == "encerrar" and len(steps) < 5:
            if loop_focus:
                steps.insert(0, f"fechar explicitamente o loop principal: {loop_focus}")
            else:
                steps.insert(0, "fechar explicitamente o loop ativo antes de abrir nova frente")
        elif continuity_action == "retomar" and len(steps) < 5:
            steps.insert(
                0,
                "retomar explicitamente a missao relacionada antes de abrir novo escopo",
            )
        elif continuity_action == "reformular" and len(steps) < 5 and goal_conflict:
            steps.insert(
                0,
                f"reformular a missao ativa sem perder rastreabilidade: {mission_goal}",
            )

        if context.mission_recommendation and len(steps) < 4:
            steps.append(
                "usar a recomendacao anterior como checkpoint antes da conclusao final"
            )
        semantic_step = self._semantic_memory_step(context, guidance=guidance)
        if semantic_step and semantic_step not in steps:
            steps.insert(1 if steps else 0, semantic_step)
            steps = steps[:5]
        procedural_step = self._procedural_memory_step(context, guidance=guidance)
        if procedural_step and procedural_step not in steps:
            steps.insert(2 if len(steps) > 1 else len(steps), procedural_step)
            steps = steps[:5]
        workflow_step_label = self._present_contract_label(
            (context.route_workflow_steps or [None])[0]
        )
        if workflow_step_label and len(steps) < 5:
            steps.append(f"cobrir a etapa do workflow ativo: {workflow_step_label}")
        deliverable_labels = [
            label
            for item in (context.route_expected_deliverables or [])[:2]
            if (label := self._present_contract_label(item))
        ]
        if deliverable_labels and len(steps) < 5:
            if len(deliverable_labels) == 1:
                deliverable_hint = deliverable_labels[0]
            else:
                deliverable_hint = " e ".join(deliverable_labels)
            steps.append(f"orientar a saida para {deliverable_hint} da rota ativa")
        workflow_label = self._present_contract_label(context.route_workflow_profile)
        if workflow_label and len(steps) < 5:
            steps.append(
                f"manter o workflow ativo: {workflow_label}, priorizando {guidance.planning_focus}"
            )
        return steps[:5]

    def _build_constraints(
        self,
        context: PlanningContext,
        *,
        continuity_action: str,
        open_loops: list[str],
        goal_conflict: str | None,
    ) -> list[str]:
        guidance = workflow_runtime_guidance(context.route_workflow_profile)
        constraints = [
            "manter escopo reversivel",
            "preservar rastreabilidade",
            "evitar efeitos externos nao validados",
        ]
        if context.dominant_tension:
            constraints.append("manter a tensao dominante resolvida antes de operar")
        if context.supporting_minds:
            constraints.append("fundir apoio cognitivo em uma unica linha de resposta")
        if context.requires_clarification:
            constraints.insert(0, "clarificar objetivo antes de operar")
        if context.continuity_requires_manual_resume:
            constraints.insert(
                0,
                "nao retomar automaticamente a partir de checkpoint governado ou contido",
            )
        if open_loops:
            constraints.append("tratar a missao ativa como referencia antes de expandir escopo")
        if context.route_consumer_profile:
            constraints.append(
                f"preservar o contrato guiado da rota ativa: {context.route_consumer_profile}"
            )
        workflow_decision_label = self._present_contract_label(
            (context.route_workflow_decision_points or [None])[0]
        )
        if workflow_decision_label:
            constraints.append(
                f"governar o decision point ativo: {workflow_decision_label}"
            )
        telemetry_label = self._present_contract_label(
            (context.route_telemetry_focus or [None])[0]
        )
        if telemetry_label:
            constraints.append(f"preservar o foco observavel da rota ativa: {telemetry_label}")
        semantic_anchor = self._semantic_memory_anchor(context)
        if semantic_anchor:
            constraints.append(
                "usar memoria semantica apenas para "
                f"{guidance.semantic_memory_role}: {semantic_anchor}"
            )
        procedural_anchor = self._procedural_memory_anchor(context)
        if procedural_anchor:
            constraints.append(
                "usar memoria procedural apenas para "
                f"{guidance.procedural_memory_role}: {procedural_anchor}"
            )
        if context.context_compaction_status in {
            "compressed_live_context",
            "seeded_live_context",
        }:
            constraints.append(
                "preservar contexto vivo compactado sem reabrir historico bruto da sessao"
            )
        if context.cross_session_recall_status == "active":
            constraints.append(
                "usar recall cross-session apenas por resumo soberano e rastreavel"
            )
        if continuity_action == "retomar":
            constraints.append(
                "explicitar por que a retomada relacionada vence abrir um escopo novo"
            )
        if continuity_action == "reformular" and goal_conflict:
            constraints.append("nao permitir desvio silencioso da missao ativa")
        return constraints

    def _build_risks(
        self,
        context: PlanningContext,
        *,
        continuity_action: str,
        goal_conflict: str | None,
    ) -> list[str]:
        risks: list[str] = []
        if context.risk_markers:
            risks.append("pedido contem sinais de risco operacional")
        if context.requires_clarification:
            risks.append("objetivo ainda ambiguo para execucao")
        if context.continuity_recovery_mode == "governed_review":
            risks.append("checkpoint recuperado ainda aguarda validacao explicita")
        if context.continuity_recovery_mode == "contained_recovery":
            risks.append("checkpoint recuperado partiu de uma contencao governada")
        if not context.knowledge_snippets:
            risks.append("sem apoio adicional de conhecimento alem do baseline local")
        if context.open_loops:
            risks.append("existem loops abertos que podem ampliar escopo da missao")
        if continuity_action == "retomar" and context.open_loops:
            risks.append(
                "retomada relacionada pode competir com loops ainda abertos da missao ativa"
            )
        if goal_conflict:
            risks.append(
                "pedido atual pode deslocar a missao ativa sem reformulacao explicita"
            )
        return risks or ["sem risco material alem do escopo controlado do v1"]

    def _mind_disagreement_status(
        self,
        context: PlanningContext,
        *,
        dominant_tension: str,
    ) -> str:
        if not dominant_tension:
            return "not_applicable"
        supporting_count = len(context.supporting_minds or [])
        suppressed_count = len(context.suppressed_minds or [])
        if supporting_count == 0 and suppressed_count == 0:
            return "not_applicable"
        deep_workflow = context.route_workflow_profile in DEEP_COGNITIVE_WORKFLOWS
        if suppressed_count > 0 and deep_workflow:
            return "deep_review_required"
        if suppressed_count > 0 or (supporting_count >= 2 and deep_workflow):
            return "validation_required"
        return "contained"

    def _mind_validation_checkpoints(
        self,
        context: PlanningContext,
        *,
        dominant_tension: str,
        disagreement_status: str,
    ) -> list[str]:
        if disagreement_status == "not_applicable":
            return []
        checkpoints: list[str] = [
            f"validar a tensao dominante antes de concluir: {dominant_tension}"
        ]
        workflow_checkpoint_label = self._present_contract_label(
            (context.route_workflow_checkpoints or [None])[0]
        )
        if workflow_checkpoint_label:
            checkpoints.append(
                f"passar pelo checkpoint governado: {workflow_checkpoint_label}"
            )
        workflow_decision_label = self._present_contract_label(
            (context.route_workflow_decision_points or [None])[0]
        )
        if workflow_decision_label:
            checkpoints.append(
                f"revisar o decision point ativo sob discordancia: {workflow_decision_label}"
            )
        if context.suppressed_minds:
            suppressed = ", ".join((context.suppressed_minds or [])[:2])
            checkpoints.append(
                f"conferir se a linha final absorveu a discordancia de {suppressed}"
            )
        return checkpoints[:3]

    def _apply_mind_validation_guidance(
        self,
        *,
        steps: list[str],
        constraints: list[str],
        success_criteria: list[str],
        context: PlanningContext,
        mind_validation_checkpoints: list[str],
        disagreement_status: str,
        dominant_tension: str,
    ) -> tuple[list[str], list[str], list[str]]:
        if disagreement_status == "not_applicable":
            return steps, constraints, success_criteria

        updated_steps = list(steps)
        updated_constraints = list(constraints)
        updated_success = list(success_criteria)

        if mind_validation_checkpoints:
            validation_step = (
                f"executar validacao cognitiva: {mind_validation_checkpoints[0]}"
            )
            if validation_step not in updated_steps:
                updated_steps.append(validation_step)
        if disagreement_status in {"validation_required", "deep_review_required"}:
            constraint = "nao encerrar a resposta sem validacao cognitiva governada"
            if constraint not in updated_constraints:
                updated_constraints.append(constraint)
            criterion = (
                "saida final deve deixar explicito como a discordancia "
                "entre mentes foi resolvida"
            )
            if criterion not in updated_success:
                updated_success.append(criterion)
            supporting = ", ".join((context.supporting_minds or [])[:2])
            suppressed = ", ".join((context.suppressed_minds or [])[:2])
            if supporting:
                composition_step = (
                    f"reconciliar o apoio de {supporting} antes do fechamento final"
                )
                if composition_step not in updated_steps:
                    updated_steps.insert(1 if updated_steps else 0, composition_step)
            if suppressed:
                composition_criterion = (
                    "saida final deve absorver a discordancia de "
                    f"{suppressed} sob tensao {dominant_tension}"
                )
                if composition_criterion not in updated_success:
                    updated_success.insert(1 if updated_success else 0, composition_criterion)
        if disagreement_status == "deep_review_required":
            deep_step = "adicionar um passo extra de revisao antes da conclusao final"
            if deep_step not in updated_steps:
                updated_steps.append(deep_step)
            deep_constraint = (
                "manter checkpoint adicional quando a tensao dominante exigir profundidade maior"
            )
            if deep_constraint not in updated_constraints:
                updated_constraints.append(deep_constraint)
        return updated_steps[:6], updated_constraints[:9], updated_success[:8]

    def _build_success_criteria(
        self,
        context: PlanningContext,
        *,
        continuity_action: str,
        open_loops: list[str],
        dominant_tension: str,
    ) -> list[str]:
        guidance = workflow_runtime_guidance(context.route_workflow_profile)
        criteria = [
            "resposta deve manter voz unificada e objetivo dominante explicito",
            "recomendacao deve ser executavel dentro do escopo controlado do v1",
        ]
        if context.intent == "analysis":
            criteria.append("conclusao deve explicitar o trade-off dominante")
        if context.intent == "planning":
            criteria.append("plano deve indicar a menor proxima acao segura")
        if continuity_action == "continuar":
            criteria.append("resposta deve fechar ou avancar o loop principal da missao")
        elif continuity_action == "encerrar":
            criteria.append("resposta deve fechar explicitamente o loop principal da missao")
        elif continuity_action == "retomar":
            criteria.append(
                "retomada relacionada deve parecer continuidade intencional, nao deriva arbitraria"
            )
        elif continuity_action == "reformular":
            criteria.append(
                "reformulacao da missao deve declarar o conflito com a meta ativa"
            )
        if open_loops and len(criteria) < 4:
            criteria.append("loop principal deve permanecer rastreavel na resposta final")
        semantic_anchor = self._semantic_memory_anchor(context)
        procedural_anchor = self._procedural_memory_anchor(context)
        if context.route_expected_deliverables and len(criteria) < 7:
            criterion = (
                f"saida deve refletir {context.route_expected_deliverables[0]} da rota ativa"
            )
            if semantic_anchor:
                criterion = (
                    f"{criterion} e manter {guidance.semantic_memory_role}"
                )
            criteria.append(criterion)
        primary_mind_label = self._present_contract_label(context.primary_mind)
        primary_domain_label = self._present_contract_label(context.primary_domain_driver)
        if primary_domain_label and dominant_tension and len(criteria) < 7:
            if primary_mind_label:
                criteria.append(
                    "ancora cognitiva "
                    f"{primary_mind_label} deve manter {primary_domain_label} "
                    f"explicito sob tensao {dominant_tension}"
                )
            else:
                criteria.append(
                    "dominio primario deve permanecer explicito em torno de "
                    f"{primary_domain_label} sob tensao {dominant_tension}"
                )
        elif primary_mind_label and dominant_tension and len(criteria) < 7:
            criteria.append(
                f"mente primaria {primary_mind_label} deve governar o criterio de saida "
                f"sob tensao {dominant_tension}"
            )
        workflow_checkpoint_label = self._present_contract_label(
            (context.route_workflow_checkpoints or [None])[0]
        )
        if workflow_checkpoint_label and len(criteria) < 7:
            criterion = (
                "checkpoint do workflow ativo deve chegar a "
                f"{workflow_checkpoint_label} e sustentar {guidance.success_focus}"
            )
            if procedural_anchor:
                criterion = (
                    f"{criterion} e preservar {guidance.procedural_memory_role}"
                )
            criteria.append(criterion)
        workflow_label = self._present_contract_label(context.route_workflow_profile)
        if workflow_label and len(criteria) < 7:
            criteria.append(
                "resposta deve manter o workflow ativo: "
                f"{workflow_label} com foco em {guidance.success_focus}"
            )
        elif context.route_workflow_profile and len(criteria) < 7:
            criteria.append(f"saida deve sustentar {guidance.success_focus}")
        return criteria[:7]

    @staticmethod
    def _apply_workflow_lifecycle_success_criteria(
        success_criteria: list[str],
        *,
        context: PlanningContext,
    ) -> list[str]:
        lifecycle = context.workflow_lifecycle_transition
        if lifecycle is None:
            return success_criteria

        merged: list[str] = []
        for criterion in [*lifecycle.active_success_criteria, *success_criteria]:
            normalized = criterion.strip()
            if normalized and normalized not in merged:
                merged.append(normalized)
        return merged

    def _recommended_task_type(
        self,
        context: PlanningContext,
        *,
        continuity_action: str,
    ) -> str:
        if context.requires_clarification:
            return "general_response"
        if context.continuity_requires_manual_resume:
            return "general_response"
        if continuity_action == "reformular":
            return "general_response"
        if context.conversation_only:
            return "conversational_reply"
        if context.intent == "analysis" or context.preferred_response_mode == "analysis_only":
            return "produce_analysis_brief"
        if context.intent == "planning":
            return "draft_plan"
        return "general_response"

    def _requires_human_validation(
        self,
        context: PlanningContext,
        *,
        risks: list[str],
        continuity_action: str,
        open_loops: list[str],
    ) -> bool:
        if context.intent == "analysis" and continuity_action != "reformular":
            return False
        if context.requires_clarification:
            return False
        if context.continuity_requires_manual_resume:
            return True
        if any(marker for marker in context.risk_markers):
            return True
        if continuity_action == "retomar" and bool(open_loops):
            return True
        if continuity_action == "reformular" and bool(
            open_loops or context.identity_continuity_brief
        ):
            return True
        return any("risco operacional" in risk for risk in risks)

    def _build_summary(
        self,
        context: PlanningContext,
        *,
        dominant_goal: str,
        mission_goal: str,
        dominant_tension: str,
        smallest_safe_next_action: str,
        metacognitive_guidance: MetacognitiveGuidance,
        memory_decision,
        memory_maintenance,
        continuity_action: str,
        continuity_reason: str,
        continuity_source: str,
        semantic_memory_anchor_refs: list[str],
        semantic_memory_evidence_refs: list[str],
        semantic_memory_use_reason: str | None,
        semantic_memory_non_use_reason: str | None,
    ) -> str:
        guidance = workflow_runtime_guidance(context.route_workflow_profile)
        mode = context.identity_mode or context.preferred_response_mode
        route_profile = context.route_consumer_profile or "none"
        workflow_profile = context.route_workflow_profile or "none"
        primary_mind = context.primary_mind or "none"
        primary_mind_family = context.primary_mind_family or "none"
        primary_domain_driver = context.primary_domain_driver or "none"
        arbitration_source = context.arbitration_source or "none"
        memory_priority_status = context.memory_priority_status or "registry_only"
        memory_priority_domains = ",".join(context.memory_priority_domains or []) or "none"
        memory_priority_specialists = (
            ",".join(context.memory_priority_specialists or []) or "none"
        )
        memory_priority_sources = ",".join(context.memory_priority_sources or []) or "none"
        semantic_anchor = self._semantic_memory_anchor(context) or "none"
        procedural_anchor = self._procedural_memory_anchor(context) or "none"
        procedural_artifact_status = context.procedural_artifact_status or "none"
        procedural_artifact_ref = context.procedural_artifact_ref or "none"
        semantic_anchor_ref_text = ",".join(semantic_memory_anchor_refs) or "none"
        semantic_evidence_ref_text = ",".join(semantic_memory_evidence_refs) or "none"
        return (
            f"objetivo={dominant_goal}; missao_ativa={mission_goal}; modo={mode}; "
            f"mente_primaria={primary_mind}; familia_primaria={primary_mind_family}; "
            f"dominio_primario={primary_domain_driver}; arbitragem_fonte={arbitration_source}; "
            f"rota_primaria={context.primary_route or 'none'}; consumer_profile={route_profile}; "
            f"workflow_profile={workflow_profile}; workflow_focus={guidance.planning_focus}; "
            f"memory_priority_status={memory_priority_status}; "
            f"memory_priority_domains={memory_priority_domains}; "
            f"memory_priority_specialists={memory_priority_specialists}; "
            f"memory_priority_sources={memory_priority_sources}; "
            f"semantic_memory_anchor={semantic_anchor}; "
            f"semantic_memory_anchor_refs={semantic_anchor_ref_text}; "
            f"semantic_memory_evidence_refs={semantic_evidence_ref_text}; "
            f"semantic_memory_use_reason={semantic_memory_use_reason or 'none'}; "
            "semantic_memory_non_use_reason="
            f"{semantic_memory_non_use_reason or 'none'}; "
            f"procedural_memory_anchor={procedural_anchor}; "
            f"semantic_memory_source={memory_decision.semantic_source or 'none'}; "
            f"procedural_memory_source={memory_decision.procedural_source or 'none'}; "
            f"procedural_artifact_status={procedural_artifact_status}; "
            f"procedural_artifact_ref={procedural_artifact_ref}; "
            f"context_compaction={context.context_compaction_status or 'none'}; "
            f"cross_session_recall={context.cross_session_recall_status or 'none'}; "
            "semantic_memory_effects="
            f"{','.join(memory_decision.semantic_effects) or 'none'}; "
            "procedural_memory_effects="
            f"{','.join(memory_decision.procedural_effects) or 'none'}; "
            f"memory_lifecycle={memory_decision.lifecycle_status}; "
            f"memory_review={memory_decision.review_status}; "
            f"memory_maintenance={memory_maintenance.status}; "
            f"memory_maintenance_fallback={memory_maintenance.fallback_mode}; "
            f"continuidade={continuity_action}; "
            f"fonte_continuidade={continuity_source}; "
            f"replay_status={context.continuity_replay_status or 'none'}; "
            f"recovery_mode={context.continuity_recovery_mode or 'none'}; "
            f"motivo_continuidade={continuity_reason}; "
            f"tensao={dominant_tension}; "
            f"metacognitive_guidance={metacognitive_guidance.summary or 'none'}; "
            f"metacognitive_effects={','.join(metacognitive_guidance.effects) or 'none'}; "
            f"proxima_acao={smallest_safe_next_action}"
        )

    def _build_rationale(
        self,
        context: PlanningContext,
        *,
        risks: list[str],
        dominant_goal: str,
        mission_goal: str,
        dominant_tension: str,
        metacognitive_guidance: MetacognitiveGuidance,
        memory_decision,
        memory_maintenance,
        continuity_action: str,
        goal_conflict: str | None,
        continuity_reason: str,
        semantic_memory_anchor_refs: list[str],
        semantic_memory_evidence_refs: list[str],
        semantic_memory_use_reason: str | None,
        semantic_memory_non_use_reason: str | None,
    ) -> str:
        context_hint = self._select_context_hint(context.recovered_context)
        knowledge_hint = (
            context.knowledge_snippets[0]
            if context.knowledge_snippets
            else "sem apoio extra de conhecimento"
        )
        continuity_hint = context.identity_continuity_brief or "sem fio de continuidade consolidado"
        semantic_hint = context.mission_semantic_brief or "sem memoria semantica de missao"
        open_loops = ", ".join((context.open_loops or [])[:3]) or "nenhum"
        related_goal = context.related_mission_goal or "nenhuma"
        related_reason = context.related_continuity_reason or "nenhuma"
        related_priority = (
            f"{context.related_continuity_priority:.2f}"
            if context.related_continuity_priority is not None
            else "0.00"
        )
        secondary = ", ".join((context.secondary_goals or [])[:2]) or "nenhum"
        arbitration = context.arbitration_summary or context.cognitive_rationale
        risk_text = "; ".join(risks)
        previous_recommendation = context.mission_recommendation or "sem recomendacao previa"
        ranking_summary = context.continuity_ranking_summary or "sem ranking explicito"
        conflict_text = goal_conflict or "nenhum"
        replay_status = context.continuity_replay_status or "none"
        recovery_mode = context.continuity_recovery_mode or "none"
        resume_point = context.continuity_resume_point or "nenhum"
        guidance = workflow_runtime_guidance(context.route_workflow_profile)
        route_profile = context.route_consumer_profile or "none"
        route_objective = context.route_consumer_objective or "none"
        route_deliverables = ",".join((context.route_expected_deliverables or [])[:3]) or "none"
        route_telemetry = ",".join((context.route_telemetry_focus or [])[:3]) or "none"
        route_workflow = context.route_workflow_profile or "none"
        workflow_checkpoints = ",".join((context.route_workflow_checkpoints or [])[:3]) or "none"
        workflow_decisions = ",".join((context.route_workflow_decision_points or [])[:3]) or "none"
        memory_priority_status = context.memory_priority_status or "registry_only"
        memory_priority_domains = ",".join((context.memory_priority_domains or [])[:3]) or "none"
        memory_priority_specialists = (
            ",".join((context.memory_priority_specialists or [])[:3]) or "none"
        )
        memory_priority_sources = ",".join((context.memory_priority_sources or [])[:3]) or "none"
        memory_priority_summary = context.memory_priority_summary or "none"
        primary_mind = context.primary_mind or "none"
        primary_mind_family = context.primary_mind_family or "none"
        primary_domain_driver = context.primary_domain_driver or "none"
        arbitration_source = context.arbitration_source or "none"
        semantic_anchor = self._semantic_memory_anchor(context) or "none"
        semantic_anchor_ref_text = ",".join(semantic_memory_anchor_refs) or "none"
        semantic_evidence_ref_text = ",".join(semantic_memory_evidence_refs) or "none"
        procedural_anchor = self._procedural_memory_anchor(context) or "none"
        procedural_artifact_status = context.procedural_artifact_status or "none"
        procedural_artifact_ref = context.procedural_artifact_ref or "none"
        procedural_artifact_version = (
            str(context.procedural_artifact_version)
            if context.procedural_artifact_version is not None
            else "none"
        )
        procedural_artifact_summary = context.procedural_artifact_summary or "none"
        user_scope_status = context.user_scope_status or "none"
        user_domain_focus = ",".join((context.user_domain_focus or [])[:3]) or "none"
        user_task_type = context.user_last_recommended_task_type or "none"
        user_continuity_preference = context.user_continuity_preference or "none"
        context_compaction = context.context_compaction_status or "none"
        context_compaction_summary = context.context_compaction_summary or "none"
        context_live_summary = context.context_live_summary or "none"
        cross_session_recall = context.cross_session_recall_status or "none"
        cross_session_summary = context.cross_session_recall_summary or "none"
        return (
            f"objetivo_dominante={dominant_goal}; missao_ativa={mission_goal}; "
            f"objetivos_secundarios={secondary}; continuidade={continuity_hint}; "
            f"mente_primaria={primary_mind}; familia_primaria={primary_mind_family}; "
            f"dominio_primario={primary_domain_driver}; arbitragem_fonte={arbitration_source}; "
            f"loops_abertos={open_loops}; acao_continuidade={continuity_action}; "
            f"rota_primaria={context.primary_route or 'none'}; consumer_profile={route_profile}; "
            f"consumer_objective={route_objective}; deliverables={route_deliverables}; "
            f"telemetry_focus={route_telemetry}; workflow_profile={route_workflow}; "
            f"workflow_focus={guidance.planning_focus}; response_focus={guidance.response_focus}; "
            f"workflow_checkpoints={workflow_checkpoints}; "
            f"workflow_decision_points={workflow_decisions}; "
            f"memory_priority_status={memory_priority_status}; "
            f"memory_priority_domains={memory_priority_domains}; "
            f"memory_priority_specialists={memory_priority_specialists}; "
            f"memory_priority_sources={memory_priority_sources}; "
            f"memory_priority_summary={memory_priority_summary}; "
            f"semantic_memory_anchor={semantic_anchor}; "
            f"semantic_memory_anchor_refs={semantic_anchor_ref_text}; "
            f"semantic_memory_evidence_refs={semantic_evidence_ref_text}; "
            f"semantic_memory_use_reason={semantic_memory_use_reason or 'none'}; "
            "semantic_memory_non_use_reason="
            f"{semantic_memory_non_use_reason or 'none'}; "
            f"procedural_memory_anchor={procedural_anchor}; "
            f"semantic_memory_source={memory_decision.semantic_source or 'none'}; "
            f"procedural_memory_source={memory_decision.procedural_source or 'none'}; "
            f"procedural_artifact_status={procedural_artifact_status}; "
            f"procedural_artifact_ref={procedural_artifact_ref}; "
            f"procedural_artifact_version={procedural_artifact_version}; "
            f"procedural_artifact_summary={procedural_artifact_summary}; "
            "semantic_memory_effects="
            f"{','.join(memory_decision.semantic_effects) or 'none'}; "
            "procedural_memory_effects="
            f"{','.join(memory_decision.procedural_effects) or 'none'}; "
            f"semantic_memory_lifecycle={memory_decision.semantic_lifecycle or 'none'}; "
            f"procedural_memory_lifecycle={memory_decision.procedural_lifecycle or 'none'}; "
            f"semantic_memory_state={memory_decision.semantic_memory_state or 'none'}; "
            f"procedural_memory_state={memory_decision.procedural_memory_state or 'none'}; "
            f"memory_lifecycle={memory_decision.lifecycle_status}; "
            f"memory_review={memory_decision.review_status}; "
            f"memory_maintenance={memory_maintenance.status}; "
            f"memory_maintenance_fallback={memory_maintenance.fallback_mode}; "
            f"memory_consolidation={memory_decision.consolidation_status}; "
            f"memory_fixation={memory_decision.fixation_status}; "
            f"memory_archive={memory_decision.archive_status}; "
            f"user_scope_status={user_scope_status}; "
            f"user_domain_focus={user_domain_focus}; "
            f"user_last_recommended_task_type={user_task_type}; "
            f"user_continuity_preference={user_continuity_preference}; "
            f"context_compaction={context_compaction}; "
            f"context_compaction_summary={context_compaction_summary}; "
            f"context_live_summary={context_live_summary}; "
            f"cross_session_recall={cross_session_recall}; "
            f"cross_session_summary={cross_session_summary}; "
            f"replay_status={replay_status}; recovery_mode={recovery_mode}; "
            f"resume_point={resume_point}; "
            f"motivo_continuidade={continuity_reason}; "
            f"conflito_missao={conflict_text}; contexto={context_hint}; apoio={knowledge_hint}; "
            f"arbitragem={arbitration}; tensao={dominant_tension}; "
            f"metacognitive_guidance={metacognitive_guidance.summary or 'none'}; "
            f"metacognitive_effects={','.join(metacognitive_guidance.effects) or 'none'}; "
            f"metacognitive_containment="
            f"{metacognitive_guidance.containment_recommendation or 'none'}; "
            f"memoria_semantica={semantic_hint}; recomendacao_previa={previous_recommendation}; "
            f"missao_relacionada={related_goal}; razao_relacionada={related_reason}; "
            f"prioridade_relacionada={related_priority}; ranking_continuidade={ranking_summary}; "
            f"riscos={risk_text}"
        )

    def _continuity_action(
        self,
        context: PlanningContext,
        *,
        mission_goal: str,
        goal_conflict: str | None,
    ) -> str:
        if goal_conflict:
            return "reformular"
        lowered_query = context.query.lower()
        if any(word in lowered_query for word in MISSION_CLOSE_KEYWORDS):
            return "encerrar"
        if (
            context.continuity_recommendation == "retomar_missao_relacionada"
            and context.related_mission_id
        ):
            return "retomar"
        if context.open_loops:
            return "continuar"
        if context.identity_continuity_brief or mission_goal or context.mission_semantic_brief:
            return "continuar"
        return "encerrar"

    def _smallest_safe_next_action(
        self,
        context: PlanningContext,
        steps: list[str],
        *,
        continuity_action: str,
        open_loops: list[str],
        goal_conflict: str | None,
        dominant_tension: str,
    ) -> str:
        loop_focus = self._open_loop_focus(open_loops)
        guidance = workflow_runtime_guidance(context.route_workflow_profile)
        semantic_anchor = self._semantic_memory_anchor(context)
        procedural_anchor = self._procedural_memory_anchor(context)
        memory_priority_route = self._present_contract_label(
            (context.memory_priority_domains or [None])[0]
        )
        action_anchor = self._metacognitive_action_anchor(
            context,
            dominant_tension=dominant_tension,
        )
        deliverable_label = self._present_contract_label(
            (context.route_expected_deliverables or [None])[0]
        )
        if context.requires_clarification:
            return "pedir confirmacao antes de qualquer execucao"
        if continuity_action == "reformular":
            if loop_focus:
                if action_anchor:
                    return f"explicitar como o novo pedido afeta {loop_focus}; {action_anchor}"
                return f"explicitar como o novo pedido afeta {loop_focus}"
            if goal_conflict:
                if action_anchor:
                    return (
                        "explicitar se o novo pedido substitui ou adia a missao ativa; "
                        f"{action_anchor}"
                    )
                return "explicitar se o novo pedido substitui ou adia a missao ativa"
        if context.continuity_requires_manual_resume:
            if context.continuity_resume_point:
                return (
                    "explicitar o ponto de retomada e pedir validacao antes de "
                    f"continuar: {context.continuity_resume_point}"
                )
            return "pedir validacao antes de retomar qualquer continuidade"
        if continuity_action == "retomar":
            if context.related_mission_goal:
                route_clause = (
                    f" e preservar a rota priorizada por memoria em {memory_priority_route}"
                    if memory_priority_route
                    else ""
                )
                if action_anchor:
                    return (
                        "explicitar por que a missao relacionada deve ser retomada antes de "
                        f"abrir novo escopo{route_clause}; {action_anchor}"
                    )
                return (
                    "explicitar por que a missao relacionada deve ser retomada antes de "
                    f"abrir novo escopo{route_clause}"
                )
            if action_anchor:
                return (
                    "retomar a continuidade relacionada antes de abrir novo escopo; "
                    f"{action_anchor}"
                )
            return "retomar a continuidade relacionada antes de abrir novo escopo"
        if continuity_action == "encerrar" and loop_focus:
            if action_anchor:
                return f"fechar {loop_focus} com criterio explicito; {action_anchor}"
            return f"fechar {loop_focus} com criterio explicito"
        if continuity_action == "continuar" and loop_focus:
            if procedural_anchor and context.route_workflow_profile:
                action = (
                    f"retomar {loop_focus} preservando "
                    f"{guidance.procedural_memory_role}: {procedural_anchor}"
                )
                if memory_priority_route:
                    action = (
                        f"{action}; manter prioridade de rota guiada por memoria em "
                        f"{memory_priority_route}"
                    )
                if action_anchor:
                    return f"{action}; {action_anchor}"
                return action
            if action_anchor:
                return f"retomar {loop_focus} antes de abrir novo escopo; {action_anchor}"
            return f"retomar {loop_focus} antes de abrir novo escopo"
        if (
            continuity_action == "continuar"
            and context.related_mission_id
            and context.related_continuity_priority
            and context.related_continuity_priority >= 0.6
        ):
            return "explicitar se a nova missao deve herdar continuidade de uma missao relacionada"
        if context.intent == "analysis":
            if semantic_anchor and context.route_workflow_profile:
                action = (
                    "explicitar o trade-off dominante usando "
                    f"{guidance.semantic_memory_role}: {semantic_anchor}"
                )
                if action_anchor:
                    return f"{action}; {action_anchor}"
                return action
            if action_anchor:
                return f"explicitar o trade-off dominante antes de recomendar; {action_anchor}"
            return "explicitar o trade-off dominante antes de recomendar"
        if (
            context.intent == "planning"
            and procedural_anchor
            and context.route_workflow_profile
            and deliverable_label
        ):
            action = (
                f"preservar {guidance.procedural_memory_role}: {procedural_anchor}; "
                f"convergir para {deliverable_label}"
            )
            if action_anchor:
                return f"{action}; {action_anchor}"
            return action
        if steps:
            return steps[0]
        return "avaliar pedido sem ampliar escopo"

    def _build_metacognitive_guidance(
        self,
        context: PlanningContext,
        *,
        dominant_tension: str,
        continuity_action: str,
        goal_conflict: str | None,
        success_criteria: list[str],
        smallest_safe_next_action: str,
    ) -> MetacognitiveGuidance:
        summary = self._metacognitive_guidance_summary(
            context,
            dominant_tension=dominant_tension,
        )
        if summary is None:
            return MetacognitiveGuidance(
                applied=False,
                summary=None,
                effects=[],
                containment_recommendation=None,
            )
        effects: list[str] = []
        if any(
            criterion.startswith("ancora cognitiva")
            or criterion.startswith("mente primaria")
            for criterion in success_criteria
        ):
            effects.append("success_criteria")
        if "ancora cognitiva" in smallest_safe_next_action:
            effects.append("smallest_safe_next_action")
        containment_recommendation = self._metacognitive_containment_recommendation(
            context,
            dominant_tension=dominant_tension,
            continuity_action=continuity_action,
            goal_conflict=goal_conflict,
        )
        if containment_recommendation is not None:
            effects.append("containment_recommendation")
        return MetacognitiveGuidance(
            applied=bool(effects),
            summary=summary,
            effects=effects,
            containment_recommendation=containment_recommendation,
        )

    def _metacognitive_guidance_summary(
        self,
        context: PlanningContext,
        *,
        dominant_tension: str,
    ) -> str | None:
        if not dominant_tension:
            return None
        primary_mind_label = self._present_contract_label(context.primary_mind)
        primary_domain_label = self._present_contract_label(context.primary_domain_driver)
        primary_route_label = self._present_contract_label(context.primary_route)
        if primary_mind_label and primary_domain_label and primary_route_label:
            return (
                f"{primary_mind_label} ancora {primary_domain_label} via "
                f"{primary_route_label} sob tensao {dominant_tension}"
            )
        if primary_mind_label and primary_domain_label:
            return (
                f"{primary_mind_label} ancora {primary_domain_label} "
                f"sob tensao {dominant_tension}"
            )
        if primary_domain_label:
            return (
                f"dominio primario {primary_domain_label} ancora a deliberacao "
                f"sob tensao {dominant_tension}"
            )
        if primary_mind_label:
            return (
                f"mente primaria {primary_mind_label} ancora a deliberacao "
                f"sob tensao {dominant_tension}"
            )
        return None

    def _metacognitive_action_anchor(
        self,
        context: PlanningContext,
        *,
        dominant_tension: str,
    ) -> str | None:
        summary = self._metacognitive_guidance_summary(
            context,
            dominant_tension=dominant_tension,
        )
        if summary is None:
            return None
        return f"ancora cognitiva: {summary}"

    def _metacognitive_containment_recommendation(
        self,
        context: PlanningContext,
        *,
        dominant_tension: str,
        continuity_action: str,
        goal_conflict: str | None,
    ) -> str | None:
        summary = self._metacognitive_guidance_summary(
            context,
            dominant_tension=dominant_tension,
        )
        if summary is None:
            return None
        if goal_conflict or continuity_action == "reformular":
            return (
                "conter ampliacao de escopo ate "
                f"{summary} explicitar como o pedido atual afeta a missao ativa"
            )
        if context.continuity_requires_manual_resume:
            return (
                "conter retomada automatica ate "
                f"{summary} validar o checkpoint recuperado"
            )
        if context.route_workflow_profile == "governance_boundary_workflow":
            return (
                "conter progressao ate "
                f"{summary} explicitar limites, condicoes e trilha governada"
            )
        return None

    def _resolve_dominant_tension(
        self,
        context: PlanningContext,
        goal_conflict: str | None,
    ) -> str:
        if goal_conflict:
            return "equilibrar continuidade da missao com a pressao por mudanca de objetivo"
        if context.continuity_requires_manual_resume:
            return "equilibrar retomada segura com validacao governada do checkpoint"
        if context.continuity_recommendation == "retomar_missao_relacionada" and context.open_loops:
            return "equilibrar loops ativos com a retomada de uma missao relacionada"
        if context.dominant_tension:
            return context.dominant_tension
        tensions = list(context.tensions or [])
        if tensions:
            return tensions[0]
        if context.related_mission_id:
            return "equilibrar a missao ativa com sinais de continuidade relacionada"
        return "manter foco executivo suficiente"

    @staticmethod
    def _continuity_source(
        context: PlanningContext,
        *,
        open_loops: list[str],
    ) -> str:
        if (
            context.continuity_recommendation == "retomar_missao_relacionada"
            and context.related_mission_id
        ):
            return "related_mission"
        if context.continuity_recommendation in {
            "priorizar_loop_ativo",
            "priorizar_missao_ativa",
        }:
            return "active_mission"
        if context.continuity_recommendation == "seguir_novo_pedido":
            return "fresh_request"
        if open_loops or context.identity_continuity_brief or context.mission_goal:
            return "active_mission"
        if context.related_mission_id:
            return "related_mission"
        return "fresh_request"

    def _continuity_reason(
        self,
        context: PlanningContext,
        *,
        mission_goal: str,
        continuity_action: str,
        goal_conflict: str | None,
    ) -> str:
        loop_focus = self._open_loop_focus(list(context.open_loops or []))
        if continuity_action == "reformular":
            return goal_conflict or "pedido atual exige reformulacao explicita da missao"
        if context.continuity_requires_manual_resume and context.continuity_resume_point:
            return (
                "checkpoint recuperado exige retomada governada a partir de "
                f"{context.continuity_resume_point}"
            )
        if continuity_action == "encerrar":
            if loop_focus:
                return f"pedido explicita fechamento do loop principal {loop_focus}"
            return "pedido atual indica encerramento controlado do escopo em curso"
        if continuity_action == "retomar":
            if context.continuity_ranking_summary:
                return context.continuity_ranking_summary
            if context.related_continuity_reason:
                return context.related_continuity_reason
            return (
                "retomar a continuidade relacionada oferece melhor ancora do que "
                "abrir um escopo novo"
            )
        if loop_focus:
            return f"existem loops ativos que mantem a missao atual ancorada em {loop_focus}"
        if context.mission_recommendation:
            return context.mission_recommendation
        if mission_goal:
            return f"manter a missao ativa como ancora principal: {mission_goal}"
        return "sem ancora suficiente para manter continuidade forte"

    def _mission_goal_conflict(
        self,
        context: PlanningContext,
        mission_goal: str,
    ) -> str | None:
        if not mission_goal or not (context.open_loops or context.identity_continuity_brief):
            return None
        lowered_query = context.query.lower()
        if any(word in lowered_query for word in MISSION_CLOSE_KEYWORDS):
            return None
        mission_tokens = self._meaningful_tokens(mission_goal)
        query_tokens = self._meaningful_tokens(context.query)
        if not mission_tokens or not query_tokens:
            return None
        overlap = mission_tokens.intersection(query_tokens)
        scope_shift = any(word in lowered_query for word in MISSION_SHIFT_KEYWORDS)
        if scope_shift and not overlap:
            return f"pedido atual desloca o foco da missao ativa '{mission_goal}'"
        return None

    @staticmethod
    def _seed_open_loops(
        context: PlanningContext,
        *,
        mission_goal: str,
        dominant_goal: str,
        continuity_action: str,
    ) -> list[str]:
        open_loops = list(context.open_loops or [])[:3]
        if open_loops or continuity_action != "continuar":
            return open_loops
        if context.intent != "planning":
            return open_loops
        for candidate in (mission_goal, dominant_goal, context.mission_recommendation):
            if candidate:
                return [candidate]
        return open_loops

    @staticmethod
    def _meaningful_tokens(text: str) -> set[str]:
        return {
            token
            for token in "".join(
                char if char.isalnum() else " " for char in text.lower()
            ).split()
            if len(token) > 3 and token not in IGNORED_TOKENS
        }

    @staticmethod
    def _open_loop_focus(open_loops: list[str]) -> str | None:
        return open_loops[0] if open_loops else None

    @staticmethod
    def _specialist_resolution_summary(
        contributions: list[SpecialistContributionContract],
        fallback_summary: str,
    ) -> str:
        if not contributions:
            return fallback_summary
        resolutions = [
            contribution.recommendation
            for contribution in contributions
            if contribution.recommendation
        ]
        return "; ".join(resolutions[:3]) or fallback_summary

    @staticmethod
    def _semantic_memory_anchor(context: PlanningContext) -> str | None:
        focus = ", ".join((context.mission_focus or [])[:2])
        if focus:
            return focus
        user_focus = ", ".join((context.user_domain_focus or [])[:2])
        if user_focus:
            return user_focus
        if context.related_mission_goal:
            return context.related_mission_goal
        return context.mission_semantic_brief

    @staticmethod
    def _semantic_memory_anchor_refs(context: PlanningContext) -> list[str]:
        refs: list[str] = []
        if context.mission_focus or context.mission_semantic_brief:
            mission_ref = context.mission_id or "active"
            refs.append(f"memory://mission/{mission_ref}/semantic")
        if context.related_mission_id and (
            context.related_mission_goal
            or context.related_continuity_reason
            or context.related_open_loops
        ):
            refs.append(f"memory://mission/{context.related_mission_id}/semantic")
        if (
            context.user_scope_status not in {None, "not_applicable", "incomplete"}
            and (
                context.user_domain_focus
                or context.user_continuity_preference
                or context.primary_canonical_domain
            )
        ):
            refs.append("memory://user-scope/semantic")
        return list(dict.fromkeys(refs))

    @staticmethod
    def _semantic_memory_evidence_refs(
        context: PlanningContext,
        *,
        anchor_refs: list[str],
    ) -> list[str]:
        refs = [f"{ref}#evidence" for ref in anchor_refs]
        if context.route_workflow_profile:
            refs.append(f"workflow://{context.route_workflow_profile}")
        if context.primary_route:
            refs.append(f"route://{context.primary_route}")
        if context.primary_canonical_domain:
            refs.append(f"domain://{context.primary_canonical_domain}")
        return list(dict.fromkeys(refs))

    def _semantic_memory_use_reason(
        self,
        context: PlanningContext,
        *,
        memory_decision,
    ) -> str | None:
        if not memory_decision.semantic_source:
            return None
        anchor = self._semantic_memory_anchor(context)
        if not anchor:
            return None
        workflow = context.route_workflow_profile or "unscoped_workflow"
        route = context.primary_route or context.primary_canonical_domain or "unscoped_route"
        return (
            f"matched {memory_decision.semantic_source} to {workflow}/{route} "
            f"with anchor {anchor}"
        )

    def _semantic_memory_non_use_reason(
        self,
        context: PlanningContext,
        *,
        memory_decision,
    ) -> str | None:
        if memory_decision.semantic_source:
            return None
        if not self._semantic_memory_anchor(context):
            return "no_semantic_anchor_recovered"
        if not (
            context.primary_route
            or context.primary_canonical_domain
            or context.route_workflow_profile
        ):
            return "semantic_anchor_without_route_domain_or_workflow_match"
        return "semantic_memory_evaluated_but_not_selected"

    def _semantic_memory_step(
        self,
        context: PlanningContext,
        *,
        guidance,
    ) -> str | None:
        if not self._semantic_memory_anchor(context) or not context.route_workflow_profile:
            return None
        route_objective = self._present_contract_label(context.route_consumer_objective)
        if route_objective:
            return (
                "usar memoria semantica para "
                f"{guidance.semantic_memory_role} antes de fechar {route_objective}"
            )
        deliverable_label = self._present_contract_label(
            (context.route_expected_deliverables or [None])[0]
        )
        if deliverable_label:
            return (
                "usar memoria semantica para "
                f"{guidance.semantic_memory_role} antes de consolidar {deliverable_label}"
            )
        return f"usar memoria semantica para {guidance.semantic_memory_role} antes da direcao final"

    @staticmethod
    def _procedural_memory_anchor(context: PlanningContext) -> str | None:
        return (
            context.mission_recommendation
            or context.last_decision_frame
            or context.continuity_resume_point
            or context.user_last_recommended_task_type
            or context.user_continuity_preference
        )

    def _procedural_memory_step(
        self,
        context: PlanningContext,
        *,
        guidance,
    ) -> str | None:
        if not self._procedural_memory_anchor(context) or not context.route_workflow_profile:
            return None
        deliverable_label = self._present_contract_label(
            (context.route_expected_deliverables or [None])[0]
        )
        if deliverable_label:
            return (
                "usar memoria procedural para "
                f"{guidance.procedural_memory_role} e sustentar {deliverable_label}"
            )
        return (
            "usar memoria procedural para "
            f"{guidance.procedural_memory_role} na proxima acao"
        )

    @staticmethod
    def _select_context_hint(recovered_context: list[str]) -> str:
        skipped_prefixes = (
            "mission_",
            "prior_",
            "identity_continuity_",
            "open_loops=",
            "last_decision_frame=",
            "context_compaction_",
            "context_live_summary=",
            "cross_session_recall_",
        )
        for item in reversed(recovered_context):
            if not item.startswith(skipped_prefixes):
                return item
        return recovered_context[-1] if recovered_context else "sem continuidade previa relevante"

    def _guided_memory_decision(
        self,
        context: PlanningContext,
        *,
        continuity_source: str,
    ):
        return guided_memory_decision(
            semantic_sources=self._semantic_memory_sources(context),
            procedural_sources=self._procedural_memory_sources(context),
            domain_compatible=bool(
                context.primary_route
                or context.primary_canonical_domain
                or context.route_workflow_profile
            ),
            workflow_profile=context.route_workflow_profile,
            continuity_source=continuity_source,
        )

    @staticmethod
    def _semantic_memory_sources(context: PlanningContext) -> list[str]:
        sources: list[str] = []
        if context.mission_focus or context.mission_semantic_brief:
            sources.append("active_mission")
        if context.related_mission_id and (
            context.related_mission_goal
            or context.related_continuity_reason
            or context.related_open_loops
        ):
            sources.append("related_mission")
        if (
            context.user_scope_status not in {None, "not_applicable", "incomplete"}
            and (
                context.user_domain_focus
                or context.user_continuity_preference
                or context.primary_canonical_domain
            )
        ):
            sources.append("user_scope")
        return sources

    @staticmethod
    def _procedural_memory_sources(context: PlanningContext) -> list[str]:
        sources: list[str] = []
        if (
            context.mission_recommendation
            or context.last_decision_frame
            or context.continuity_resume_point
        ):
            sources.append("active_mission")
        if context.related_mission_id and (
            context.related_continuity_reason
            or context.related_open_loops
            or context.related_mission_goal
        ):
            sources.append("related_mission")
        if (
            context.user_scope_status not in {None, "not_applicable", "incomplete"}
            and (
                context.user_last_recommended_task_type
                or context.user_continuity_preference
            )
        ):
            sources.append("user_scope")
        return sources

    def _memory_influence_signals(
        self,
        context: PlanningContext,
        *,
        memory_decision,
        semantic_anchor_refs: list[str],
        semantic_evidence_refs: list[str],
    ) -> list[MemoryInfluenceSignalContract]:
        signals: list[MemoryInfluenceSignalContract] = []
        scope = {
            "route": context.primary_route,
            "workflow_profile": context.route_workflow_profile,
            "domain": (
                context.primary_domain_driver or context.primary_canonical_domain
            ),
        }
        semantic_anchor = self._semantic_memory_anchor(context)
        if context.semantic_memory_candidates is not None:
            active_scope = {
                value
                for value in (
                    context.primary_route,
                    context.route_workflow_profile,
                    context.primary_domain_driver,
                    context.primary_canonical_domain,
                    *(context.canonical_domains or []),
                )
                if value
            }
            active_domain = (
                context.primary_domain_driver or context.primary_canonical_domain
            )
            for candidate in context.semantic_memory_candidates[:8]:
                candidate_scope = set(candidate.domain_hints)
                scope_matches = bool(active_scope.intersection(candidate_scope))
                signals.append(
                    MemoryInfluenceSignalContract(
                        signal_ref=candidate.anchor_ref,
                        source_kind="semantic",
                        summary=candidate.summary[:1000],
                        evidence_refs=list(candidate.evidence_refs),
                        conflict_group="semantic_context",
                        directive=candidate.summary[:1000],
                        route=context.primary_route if scope_matches else None,
                        workflow_profile=(
                            context.route_workflow_profile if scope_matches else None
                        ),
                        domain=(
                            active_domain
                            if scope_matches
                            else candidate.domain_hints[0]
                            if candidate.domain_hints
                            else None
                        ),
                        lifecycle_status=candidate.lifecycle_status,
                        review_status=(
                            "stable"
                            if candidate.freshness_status in {"current", "aging"}
                            else "review_recommended"
                        ),
                        observed_at=candidate.observed_at,
                        freshness_status=candidate.freshness_status,
                        relevance_score=candidate.relevance_score,
                        relevance_reason=candidate.relevance_reason,
                        read_only=candidate.read_only,
                        memory_write_allowed=candidate.memory_write_allowed,
                        automatic_promotion_allowed=(
                            candidate.automatic_promotion_allowed
                        ),
                        core_mutation_allowed=candidate.core_mutation_allowed,
                    )
                )
        elif memory_decision.semantic_source and semantic_anchor_refs and semantic_anchor:
            signals.append(
                MemoryInfluenceSignalContract(
                    signal_ref=semantic_anchor_refs[0],
                    source_kind="semantic",
                    summary=semantic_anchor[:1000],
                    evidence_refs=list(semantic_evidence_refs),
                    conflict_group="semantic_context",
                    directive=semantic_anchor[:1000],
                    lifecycle_status=memory_decision.semantic_lifecycle,
                    review_status=memory_decision.review_status,
                    observed_at=context.request_timestamp or "runtime",
                    freshness_status="current",
                    relevance_score=1.0,
                    relevance_reason="legacy_explicit_planning_context",
                    **scope,
                )
            )
        for playbook in (context.reviewed_procedural_playbooks or [])[:100]:
            signal_ref = self._reviewed_procedural_playbook_signal_ref(playbook)
            directive = " -> ".join(playbook.bounded_steps)[:1000]
            active_playbook_domains = {
                value
                for value in (
                    context.primary_domain_driver,
                    context.primary_canonical_domain,
                    *(context.canonical_domains or []),
                )
                if value
            }
            active_playbook_domain = (
                context.primary_domain_driver or context.primary_canonical_domain
            )
            signals.append(
                MemoryInfluenceSignalContract(
                    signal_ref=signal_ref,
                    source_kind="procedural",
                    summary=(
                        f"{playbook.procedure_name}: {directive}"
                    )[:1000],
                    evidence_refs=list(playbook.evidence_refs),
                    conflict_group=(
                        "reviewed_procedural_playbook:"
                        f"{playbook.playbook_id}"
                    ),
                    directive=directive,
                    route=playbook.route,
                    workflow_profile=playbook.workflow_profile,
                    domain=(
                        active_playbook_domain
                        if playbook.domain in active_playbook_domains
                        else playbook.domain
                    ),
                    lifecycle_status=(
                        "revoked"
                        if playbook.review_status == "revoked"
                        else "reviewed"
                    ),
                    review_status=playbook.review_status,
                    observed_at=playbook.timestamp,
                    version_ref=playbook.version,
                    review_decision_ref=playbook.source_review_decision_id,
                    allowed_usage=list(playbook.allowed_usage),
                    read_only=playbook.read_only,
                    memory_write_allowed=(playbook.memory_write_mode != "read_only"),
                    execution_allowed=playbook.execution_allowed,
                    tool_dispatch_allowed=playbook.tool_dispatch_allowed,
                    automatic_promotion_allowed=(
                        playbook.automatic_promotion_allowed
                    ),
                    core_mutation_allowed=playbook.core_mutation_allowed,
                )
            )
        procedural_ref = self._procedural_memory_policy_ref(
            context,
            source=memory_decision.procedural_source,
        )
        procedural_anchor = self._procedural_memory_anchor(context)
        if memory_decision.procedural_source and procedural_ref and procedural_anchor:
            procedural_evidence = [f"{procedural_ref}#evidence"]
            if context.route_workflow_profile:
                procedural_evidence.append(
                    f"workflow://{context.route_workflow_profile}"
                )
            if context.primary_route:
                procedural_evidence.append(f"route://{context.primary_route}")
            signals.append(
                MemoryInfluenceSignalContract(
                    signal_ref=procedural_ref,
                    source_kind="procedural",
                    summary=procedural_anchor[:1000],
                    evidence_refs=procedural_evidence,
                    conflict_group="procedural_execution",
                    directive=procedural_anchor[:1000],
                    lifecycle_status=memory_decision.procedural_lifecycle,
                    review_status=memory_decision.review_status,
                    **scope,
                )
            )
        if (
            context.reflection_influence_status == "applied"
            and context.reflection_influence_refs
        ):
            reflection_summary = (
                context.reflection_influence_summary
                or "bounded prior reflection"
            )[:1000]
            signals.append(
                MemoryInfluenceSignalContract(
                    signal_ref=context.reflection_influence_refs[0],
                    source_kind="reflection",
                    summary=reflection_summary,
                    evidence_refs=list(
                        context.reflection_influence_evidence_refs
                        or context.reflection_influence_refs
                    ),
                    conflict_group="learning_guidance",
                    directive=reflection_summary,
                    lifecycle_status="bounded",
                    review_status=(
                        context.reflection_influence_review_status or "candidate"
                    ),
                    **scope,
                )
            )
        if (
            context.reviewed_learning_influence_status == "applied"
            and context.reviewed_learning_influence_refs
        ):
            reviewed_summary = (
                context.reviewed_learning_influence_summary
                or "human-reviewed learning guidance"
            )[:1000]
            signals.append(
                MemoryInfluenceSignalContract(
                    signal_ref=context.reviewed_learning_influence_refs[0],
                    source_kind="reviewed_learning",
                    summary=reviewed_summary,
                    evidence_refs=list(
                        context.reviewed_learning_influence_evidence_refs
                        or context.reviewed_learning_influence_refs
                    ),
                    conflict_group="learning_guidance",
                    directive=reviewed_summary,
                    lifecycle_status="reviewed",
                    review_status=(
                        context.reviewed_learning_influence_review_status
                        or "approved"
                    ),
                    **scope,
                )
            )
        return signals

    @staticmethod
    def _reviewed_procedural_playbook_signal_ref(
        playbook: ReviewedProceduralPlaybookContract,
    ) -> str:
        return f"{playbook.playbook_id}@{playbook.version}"

    @staticmethod
    def _procedural_memory_policy_ref(
        context: PlanningContext,
        *,
        source: str | None,
    ) -> str | None:
        if context.procedural_artifact_ref:
            return context.procedural_artifact_ref
        if source == "active_mission":
            return f"memory://mission/{context.mission_id or 'active'}/procedural"
        if source == "related_mission" and context.related_mission_id:
            return f"memory://mission/{context.related_mission_id}/procedural"
        if source == "user_scope":
            return "memory://user-scope/procedural"
        return None

    @staticmethod
    def _policy_selects_kind(
        decision: MemoryInfluencePolicyDecisionContract,
        signals: list[MemoryInfluenceSignalContract],
        source_kind: str,
    ) -> bool:
        selected = set(decision.selected_refs)
        return any(
            signal.source_kind == source_kind and signal.signal_ref in selected
            for signal in signals
        )

    @staticmethod
    def _policy_selects_ref(
        decision: MemoryInfluencePolicyDecisionContract,
        signal_ref: str | None,
    ) -> bool:
        return bool(signal_ref and signal_ref in decision.selected_refs)

    def _apply_guided_memory_to_next_action(
        self,
        action: str,
        *,
        context: PlanningContext,
        memory_decision,
        memory_influence_policy_decision: MemoryInfluencePolicyDecisionContract,
        memory_influence_signals: list[MemoryInfluenceSignalContract],
    ) -> str:
        procedural_ref = self._procedural_memory_policy_ref(
            context,
            source=memory_decision.procedural_source,
        )
        if (
            not memory_decision.procedural_source
            or "next_action" not in memory_decision.procedural_effects
            or not self._policy_selects_ref(
                memory_influence_policy_decision,
                procedural_ref,
            )
        ):
            return action
        anchor = self._procedural_memory_anchor(context)
        if not anchor or anchor in action:
            return action
        role = workflow_runtime_guidance(context.route_workflow_profile).procedural_memory_role
        return f"{action}; preservar {role}: {anchor}"

    def _apply_memory_causality_guidance(
        self,
        *,
        steps: list[str],
        constraints: list[str],
        success_criteria: list[str],
        context: PlanningContext,
        memory_decision,
        memory_influence_policy_decision: MemoryInfluencePolicyDecisionContract,
        memory_influence_signals: list[MemoryInfluenceSignalContract],
    ) -> tuple[list[str], list[str], list[str]]:
        updated_steps = list(steps)
        updated_constraints = list(constraints)
        updated_success = list(success_criteria)
        guidance = workflow_runtime_guidance(context.route_workflow_profile)

        semantic_selected = self._policy_selects_kind(
            memory_influence_policy_decision,
            memory_influence_signals,
            "semantic",
        )
        procedural_selected = self._policy_selects_ref(
            memory_influence_policy_decision,
            self._procedural_memory_policy_ref(
                context,
                source=memory_decision.procedural_source,
            ),
        )
        if semantic_selected and "priority" in memory_decision.semantic_effects:
            semantic_step = (
                "priorizar a leitura semantica antes de consolidar o fechamento "
                f"do workflow: {guidance.semantic_memory_role}"
            )
            if semantic_step not in updated_steps:
                updated_steps.insert(0, semantic_step)
        if semantic_selected and "depth" in memory_decision.semantic_effects:
            depth_constraint = (
                "nao reduzir a leitura final enquanto a memoria semantica ainda "
                f"estiver aprofundando {guidance.semantic_memory_role}"
            )
            if depth_constraint not in updated_constraints:
                updated_constraints.append(depth_constraint)
        if semantic_selected and "recommendation" in memory_decision.semantic_effects:
            semantic_criterion = (
                "recomendacao final deve refletir o framing semantico dominante "
                "do workflow ativo"
            )
            if semantic_criterion not in updated_success:
                updated_success.append(semantic_criterion)

        if procedural_selected and "priority" in memory_decision.procedural_effects:
            procedural_step = (
                "priorizar a memoria procedural na ordenacao da proxima acao segura"
            )
            if procedural_step not in updated_steps:
                updated_steps.append(procedural_step)
        if procedural_selected and "depth" in memory_decision.procedural_effects:
            procedural_constraint = (
                "manter validacao procedural extra antes de concluir a resposta final"
            )
            if procedural_constraint not in updated_constraints:
                updated_constraints.append(procedural_constraint)
        if procedural_selected and "recommendation" in memory_decision.procedural_effects:
            procedural_criterion = (
                "recomendacao final deve preservar a continuidade procedural do workflow"
            )
            if procedural_criterion not in updated_success:
                updated_success.append(procedural_criterion)

        return updated_steps[:7], updated_constraints[:10], updated_success[:9]

    def _apply_reviewed_procedural_playbook_guidance(
        self,
        *,
        steps: list[str],
        constraints: list[str],
        success_criteria: list[str],
        context: PlanningContext,
        memory_influence_policy_decision: MemoryInfluencePolicyDecisionContract,
    ) -> tuple[list[str], list[str], list[str]]:
        """Apply reviewed procedures as text guidance, never executable steps."""

        updated_steps = list(steps)
        updated_constraints = list(constraints)
        updated_success = list(success_criteria)
        selected = set(memory_influence_policy_decision.selected_refs)
        for playbook in (context.reviewed_procedural_playbooks or [])[:100]:
            signal_ref = self._reviewed_procedural_playbook_signal_ref(playbook)
            if signal_ref not in selected:
                continue
            bounded_guidance = " -> ".join(playbook.bounded_steps)
            step = (
                "consider reviewed procedural playbook as read-only guidance "
                f"{playbook.playbook_id}@{playbook.version}: {bounded_guidance}"
            )[:1000]
            constraint = (
                "reviewed procedural playbook is guidance only; do not execute "
                "tools, dispatch actions, write memory, or promote automatically"
            )
            success = (
                "plan records reviewed procedural playbook version and human "
                f"review ref: {playbook.version}; {playbook.source_review_decision_id}"
            )[:500]
            if step not in updated_steps:
                updated_steps.insert(0, step)
            if constraint not in updated_constraints:
                updated_constraints.insert(0, constraint)
            if success not in updated_success:
                updated_success.insert(0, success)
        return updated_steps[:7], updated_constraints[:10], updated_success[:9]

    def _apply_reflection_influence(
        self,
        *,
        steps: list[str],
        constraints: list[str],
        success_criteria: list[str],
        context: PlanningContext,
        memory_influence_policy_decision: MemoryInfluencePolicyDecisionContract,
        memory_influence_signals: list[MemoryInfluenceSignalContract],
    ) -> tuple[list[str], list[str], list[str]]:
        updated_steps = list(steps)
        updated_constraints = list(constraints)
        updated_success = list(success_criteria)
        if (
            context.reflection_influence_status != "applied"
            or not self._policy_selects_kind(
                memory_influence_policy_decision,
                memory_influence_signals,
                "reflection",
            )
        ):
            return updated_steps, updated_constraints, updated_success

        summary = context.reflection_influence_summary or "bounded prior reflection"
        step = f"considerar reflexao pos-tarefa relevante antes da proxima acao: {summary}"
        constraint = (
            "usar reflexao anterior apenas como influencia bounded; nao promover "
            "mudanca sem revisao humana"
        )
        success = (
            "plano deve registrar quando a reflexao anterior influenciou a decisao"
        )
        if step not in updated_steps:
            updated_steps.insert(0, step)
        if constraint not in updated_constraints:
            updated_constraints.append(constraint)
        if success not in updated_success:
            updated_success.append(success)
        return updated_steps[:7], updated_constraints[:10], updated_success[:9]

    def _apply_reviewed_learning_influence(
        self,
        *,
        steps: list[str],
        constraints: list[str],
        success_criteria: list[str],
        context: PlanningContext,
        memory_influence_policy_decision: MemoryInfluencePolicyDecisionContract,
        memory_influence_signals: list[MemoryInfluenceSignalContract],
    ) -> tuple[list[str], list[str], list[str]]:
        updated_steps = list(steps)
        updated_constraints = list(constraints)
        updated_success = list(success_criteria)
        if (
            context.reviewed_learning_influence_status != "applied"
            or not self._policy_selects_kind(
                memory_influence_policy_decision,
                memory_influence_signals,
                "reviewed_learning",
            )
        ):
            return updated_steps, updated_constraints, updated_success

        summary = (
            context.reviewed_learning_influence_summary
            or "human-reviewed learning guidance"
        )
        step = (
            "considerar aprendizado revisado por humano antes da proxima acao: "
            f"{summary}"
        )
        constraint = (
            "usar aprendizado revisado apenas como guidance bounded; nao promover "
            "mudanca sem release gate"
        )
        success = (
            "plano deve registrar quando aprendizado revisado influenciou a decisao"
        )
        if step not in updated_steps:
            updated_steps.insert(0, step)
        if constraint not in updated_constraints:
            updated_constraints.append(constraint)
        if success not in updated_success:
            updated_success.append(success)
        return updated_steps[:7], updated_constraints[:10], updated_success[:9]

    def _memory_maintenance_decision(self, context: PlanningContext, *, memory_decision):
        if (
            context.memory_maintenance_status is not None
            and context.memory_maintenance_reason is not None
            and context.memory_maintenance_fallback_mode is not None
        ):
            effects: list[str] = []
            if memory_decision.review_status in {"review_recommended", "attention_required"}:
                effects.append("review")
            if context.context_compaction_status in {
                "compressed_live_context",
                "seeded_live_context",
            }:
                effects.append("compaction")
            if context.cross_session_recall_status in {"active", "seeded"}:
                effects.append("cross_session_recall")
            if context.memory_maintenance_status == "contained_fallback":
                effects.append("contained_fallback")
            return memory_maintenance_decision(
                memory_review_status=memory_decision.review_status,
                retention_pressure=context.memory_retention_pressure,
                context_compaction_status=context.context_compaction_status,
                cross_session_recall_status=context.cross_session_recall_status,
            ).__class__(
                status=context.memory_maintenance_status,
                reason=context.memory_maintenance_reason,
                fallback_mode=context.memory_maintenance_fallback_mode,
                effects=tuple(dict.fromkeys(effects or ["monitoring"])),
            )
        return memory_maintenance_decision(
            memory_review_status=memory_decision.review_status,
            retention_pressure=context.memory_retention_pressure,
            context_compaction_status=context.context_compaction_status,
            cross_session_recall_status=context.cross_session_recall_status,
        )

    def _apply_memory_maintenance_guidance(
        self,
        *,
        steps: list[str],
        constraints: list[str],
        success_criteria: list[str],
        memory_maintenance,
    ) -> tuple[list[str], list[str], list[str]]:
        updated_steps = list(steps)
        updated_constraints = list(constraints)
        updated_success = list(success_criteria)

        if memory_maintenance.status == "review_required":
            review_step = "revisar memoria viva antes de expandir recall ou reuse cross-session"
            review_constraint = (
                "usar recall cross-session apenas por resumo soberano ate a revisao da memoria viva"
            )
            review_success = (
                "memoria viva revisada sem inflar janela contextual nem reabrir historico bruto"
            )
            if review_step not in updated_steps:
                updated_steps.insert(0, review_step)
            if review_constraint not in updated_constraints:
                updated_constraints.append(review_constraint)
            if review_success not in updated_success:
                updated_success.append(review_success)
        elif memory_maintenance.status == "contained_fallback":
            fallback_step = "conter reuse em resumo canonico compacto antes de prosseguir"
            fallback_constraint = (
                "nao reabrir historico bruto; operar apenas com resumo soberano e contexto minimo"
            )
            fallback_success = "fallback de memoria aplicado sem bypassar memoria canonica"
            if fallback_step not in updated_steps:
                updated_steps.insert(0, fallback_step)
            if fallback_constraint not in updated_constraints:
                updated_constraints.append(fallback_constraint)
            if fallback_success not in updated_success:
                updated_success.append(fallback_success)
        elif memory_maintenance.status == "cross_session_recall_active":
            recall_success = "recall cross-session aplicado apenas por resumo rastreavel"
            if recall_success not in updated_success:
                updated_success.append(recall_success)
        elif memory_maintenance.status == "compaction_active":
            compaction_constraint = "preservar contexto compacto sem inflar a janela de memoria"
            if compaction_constraint not in updated_constraints:
                updated_constraints.append(compaction_constraint)

        return updated_steps[:7], updated_constraints[:10], updated_success[:9]

    @staticmethod
    def _apply_memory_maintenance_to_next_action(action: str, *, memory_maintenance) -> str:
        if memory_maintenance.status == "review_required":
            return f"{action}; revisar memoria viva antes de expandir o reuse"
        if memory_maintenance.status == "contained_fallback":
            return f"{action}; conter reuse em resumo canonico compacto"
        return action

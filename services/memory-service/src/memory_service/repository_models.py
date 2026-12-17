"""Immutable stored models and row mappers for the memory repository."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from json import loads
from sqlite3 import Row

from shared.artifact_physical_saga import (
    artifact_physical_fingerprint,
    canonical_artifact_physical_payload,
    require_valid_artifact_physical_apply_plan,
    require_valid_artifact_physical_canonical_commit_receipt,
    require_valid_artifact_physical_lineage,
    require_valid_artifact_physical_outbox_delivery,
    require_valid_artifact_physical_outbox_item,
    require_valid_artifact_physical_rollback_plan,
    require_valid_artifact_physical_saga_event,
    require_valid_local_text_physical_state_attestation,
    require_valid_physical_artifact_version,
    saga_state_from_event,
)
from shared.contracts import (
    ArtifactPhysicalApplyPlanContract,
    ArtifactPhysicalCanonicalCommitReceiptContract,
    ArtifactPhysicalLineageContract,
    ArtifactPhysicalOutboxDeliveryContract,
    ArtifactPhysicalOutboxItemContract,
    ArtifactPhysicalRollbackPlanContract,
    ArtifactPhysicalSagaEventContract,
    ArtifactPhysicalSagaStateContract,
    DecisionOutcomeAttributionRecordContract,
    ExperienceRecordContract,
    LocalTextPhysicalStateAttestationContract,
    MemoryLifecycleReviewDecisionContract,
    PhysicalArtifactVersionContract,
    PostTaskReflectionContract,
    ProceduralPlaybookCandidateContract,
    ReviewedLearningGuidanceContract,
    ReviewedProceduralPlaybookContract,
    SkillCandidateContract,
    WorkflowLifecycleGovernanceAssessmentContract,
    WorkflowLifecycleTransitionContract,
)
from shared.decision_attribution import (
    canonical_decision_attribution_payload,
    decision_attribution_fingerprint,
    validate_decision_attribution_record,
)
from shared.types import EvolutionProposalId, MissionId, RiskLevel
from shared.workflow_lifecycle import (
    canonical_workflow_lifecycle_payload,
    workflow_lifecycle_artifact_fingerprint,
    workflow_lifecycle_transition_fingerprint,
)


@dataclass(frozen=True)
class StoredTurn:
    session_id: str
    mission_id: str | None
    user_id: str | None
    request_content: str
    intent: str
    response_text: str
    timestamp: str
    plan_summary: str | None = None
    plan_steps: list[str] = field(default_factory=list)
    recommended_task_type: str | None = None


@dataclass(frozen=True)
class StoredUserScopeSnapshot:
    user_id: str
    context_status: str
    interaction_count: int
    updated_at: str
    user_context_brief: str | None = None
    recent_intents: list[str] = field(default_factory=list)
    recent_domain_focus: list[str] = field(default_factory=list)
    active_mission_ids: list[str] = field(default_factory=list)
    recent_session_ids: list[str] = field(default_factory=list)
    last_recommended_task_type: str | None = None
    continuity_preference: str | None = None
    memory_refs: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SessionContinuitySnapshot:
    session_id: str
    continuity_brief: str
    continuity_mode: str
    anchor_mission_id: str | None
    anchor_goal: str | None
    related_mission_id: str | None
    related_goal: str | None
    updated_at: str
    ecosystem_state_status: str | None = None
    active_work_items: list[str] = field(default_factory=list)
    active_artifact_refs: list[str] = field(default_factory=list)
    open_checkpoint_refs: list[str] = field(default_factory=list)
    surface_presence: list[str] = field(default_factory=list)
    ecosystem_state_summary: str | None = None
    linked_surface_ids: list[str] = field(default_factory=list)
    active_surface_id: str | None = None
    last_surface_id: str | None = None
    surface_continuity_status: str | None = None
    surface_identity_conflict_flags: list[str] = field(default_factory=list)
    project_ref: str | None = None
    objective_ref: str | None = None
    work_item_refs: list[str] = field(default_factory=list)
    checkpoint_refs: list[str] = field(default_factory=list)
    artifact_refs: list[str] = field(default_factory=list)
    objective_status: str | None = None
    next_action_ref: str | None = None


@dataclass(frozen=True)
class StoredContinuityCheckpoint:
    checkpoint_id: str
    session_id: str
    continuity_action: str
    checkpoint_status: str
    checkpoint_summary: str
    updated_at: str
    mission_id: str | None = None
    continuity_source: str | None = None
    target_mission_id: str | None = None
    target_goal: str | None = None
    origin_request_id: str | None = None
    replay_summary: str | None = None
    ecosystem_state_status: str | None = None
    active_work_items: list[str] = field(default_factory=list)
    active_artifact_refs: list[str] = field(default_factory=list)
    open_checkpoint_refs: list[str] = field(default_factory=list)
    surface_presence: list[str] = field(default_factory=list)
    ecosystem_state_summary: str | None = None
    linked_surface_ids: list[str] = field(default_factory=list)
    active_surface_id: str | None = None
    last_surface_id: str | None = None
    surface_continuity_status: str | None = None
    surface_identity_conflict_flags: list[str] = field(default_factory=list)
    project_ref: str | None = None
    objective_ref: str | None = None
    work_item_refs: list[str] = field(default_factory=list)
    checkpoint_refs: list[str] = field(default_factory=list)
    artifact_refs: list[str] = field(default_factory=list)
    objective_status: str | None = None
    next_action_ref: str | None = None


@dataclass(frozen=True)
class StoredContinuityPauseResolution:
    session_id: str
    checkpoint_id: str
    resolution_status: str
    resolved_at: str
    resolved_by: str | None = None
    resolution_note: str | None = None


@dataclass(frozen=True)
class StoredExperienceReflection:
    experience: ExperienceRecordContract
    reflection: PostTaskReflectionContract | None = None


def _validate_operator_feedback_replacement(
    expected: StoredExperienceReflection,
    replacement: StoredExperienceReflection,
) -> None:
    """Keep compare-and-swap feedback writes inside the bounded enrichment seam."""

    expected_experience = asdict(expected.experience)
    replacement_experience = asdict(replacement.experience)
    for field_name in ("user_feedback", "evidence_refs", "signal_refs"):
        expected_experience.pop(field_name)
        replacement_experience.pop(field_name)
    if expected_experience != replacement_experience:
        raise ValueError("operator feedback cannot mutate experience identity or outcome")
    if expected.reflection is None or replacement.reflection is None:
        raise ValueError("operator feedback requires an existing reflection")
    expected_reflection = asdict(expected.reflection)
    replacement_reflection = asdict(replacement.reflection)
    for field_name in ("evidence_refs", "proposed_tests"):
        expected_reflection.pop(field_name)
        replacement_reflection.pop(field_name)
    if expected_reflection != replacement_reflection:
        raise ValueError("operator feedback cannot replace reflection identity")
    if replacement.experience.evidence_refs != replacement.reflection.evidence_refs:
        raise ValueError("operator feedback evidence must remain canonical")
    if len(replacement.experience.user_feedback or "") > 2000:
        raise ValueError("operator feedback summary must remain bounded")


@dataclass(frozen=True)
class StoredReviewedLearningGuidance:
    guidance: ReviewedLearningGuidanceContract


@dataclass(frozen=True)
class StoredMemoryLifecycleReviewDecision:
    decision: MemoryLifecycleReviewDecisionContract


@dataclass(frozen=True)
class StoredProceduralPlaybookCandidate:
    candidate: ProceduralPlaybookCandidateContract


@dataclass(frozen=True)
class StoredReviewedProceduralPlaybook:
    playbook: ReviewedProceduralPlaybookContract


@dataclass(frozen=True)
class StoredRuntimeRequestClaim:
    request_id: str
    session_id: str
    claimed_at: str


def _stored_reviewed_procedural_playbook_from_row(
    row: Row | dict[str, object],
) -> StoredReviewedProceduralPlaybook:
    return StoredReviewedProceduralPlaybook(
        playbook=ReviewedProceduralPlaybookContract(
            playbook_id=str(row["playbook_id"]),
            version=str(row["version"]),
            source_candidate_id=str(row["source_candidate_id"]),
            source_review_decision_id=str(row["source_review_decision_id"]),
            evolution_proposal_id=EvolutionProposalId(str(row["evolution_proposal_id"])),
            review_status=str(row["review_status"]),
            procedure_name=str(row["procedure_name"]),
            route=str(row["route"]),
            workflow_profile=str(row["workflow_profile"]),
            domain=str(row["domain"]),
            bounded_steps=list(loads(str(row["bounded_steps"] or "[]"))),
            allowed_usage=list(loads(str(row["allowed_usage"] or "[]"))),
            evidence_refs=list(loads(str(row["evidence_refs"] or "[]"))),
            rollback_plan_ref=str(row["rollback_plan_ref"]),
            timestamp=str(row["timestamp"]),
            revoked_at=(str(row["revoked_at"]) if row["revoked_at"] is not None else None),
            revocation_ref=(
                str(row["revocation_ref"]) if row["revocation_ref"] is not None else None
            ),
            read_only=bool(row["read_only"]),
            human_review_required=bool(row["human_review_required"]),
            execution_allowed=bool(row["execution_allowed"]),
            tool_dispatch_allowed=bool(row["tool_dispatch_allowed"]),
            memory_write_mode=str(row["memory_write_mode"]),
            automatic_promotion_allowed=bool(row["automatic_promotion_allowed"]),
            core_mutation_allowed=bool(row["core_mutation_allowed"]),
        )
    )


def _decision_outcome_attribution_from_row(
    row: Row | dict[str, object],
) -> DecisionOutcomeAttributionRecordContract:
    payload_json = str(row["payload_json"])
    payload_sha256 = str(row["payload_sha256"])
    try:
        payload = loads(payload_json)
        if not isinstance(payload, dict):
            raise ValueError("payload must be a JSON object")
        record = DecisionOutcomeAttributionRecordContract(**payload)
        validate_decision_attribution_record(record)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("decision outcome attribution payload is invalid") from exc
    if (
        canonical_decision_attribution_payload(record) != payload_json
        or decision_attribution_fingerprint(record) != payload_sha256
        or str(record.attribution_record_id) != str(row["attribution_record_id"])
        or str(record.request_id) != str(row["request_id"])
        or str(record.session_id) != str(row["session_id"])
        or (str(record.mission_id) if record.mission_id is not None else None)
        != (str(row["mission_id"]) if row["mission_id"] is not None else None)
        or record.workflow_profile
        != (str(row["workflow_profile"]) if row["workflow_profile"] is not None else None)
        or str(record.observed_at) != str(row["observed_at"])
    ):
        raise ValueError("decision outcome attribution integrity check failed")
    return record


@dataclass(frozen=True)
class StoredWorkflowLifecycleTransition:
    """One integrity-bound transition and the governance assessment that authorized it."""

    transition: WorkflowLifecycleTransitionContract
    governance_assessment: WorkflowLifecycleGovernanceAssessmentContract
    transition_fingerprint: str
    governance_assessment_fingerprint: str


def _stored_workflow_lifecycle_transition_from_row(
    row: Row | dict[str, object],
) -> StoredWorkflowLifecycleTransition:
    transition_payload_json = str(row["transition_payload_json"])
    transition_fingerprint = str(row["transition_fingerprint"])
    assessment_payload_json = str(row["governance_assessment_payload_json"])
    assessment_fingerprint = str(row["governance_assessment_fingerprint"])
    try:
        transition_payload = loads(transition_payload_json)
        assessment_payload = loads(assessment_payload_json)
        if not isinstance(transition_payload, dict) or not isinstance(assessment_payload, dict):
            raise ValueError("workflow lifecycle payloads must be JSON objects")
        transition = WorkflowLifecycleTransitionContract(**transition_payload)
        assessment = WorkflowLifecycleGovernanceAssessmentContract(**assessment_payload)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("workflow lifecycle persisted payload is invalid") from exc

    expected_transition_payload = canonical_workflow_lifecycle_payload(transition)
    expected_assessment_payload = canonical_workflow_lifecycle_payload(assessment)
    expected_transition_fingerprint = workflow_lifecycle_transition_fingerprint(transition)
    expected_assessment_fingerprint = workflow_lifecycle_artifact_fingerprint(assessment)
    row_previous_transition_id = (
        str(row["previous_transition_id"]) if row["previous_transition_id"] is not None else None
    )
    row_previous_transition_fingerprint = (
        str(row["previous_transition_fingerprint"])
        if row["previous_transition_fingerprint"] is not None
        else None
    )
    if (
        expected_transition_payload != transition_payload_json
        or expected_assessment_payload != assessment_payload_json
        or expected_transition_fingerprint != transition_fingerprint
        or expected_assessment_fingerprint != assessment_fingerprint
        or assessment.transition_fingerprint != transition_fingerprint
        or transition.transition_id != str(row["transition_id"])
        or transition.workflow_profile != str(row["workflow_profile"])
        or transition.route != str(row["route"])
        or transition.revision != int(row["revision"])
        or transition.previous_transition_id != row_previous_transition_id
        or transition.previous_transition_fingerprint != row_previous_transition_fingerprint
        or transition.transition_action != str(row["transition_action"])
        or transition.transition_status != str(row["transition_status"])
        or str(transition.timestamp) != str(row["timestamp"])
        or assessment.assessment_id != str(row["governance_assessment_id"])
        or assessment.transition_id != transition.transition_id
        or assessment.transition_action != transition.transition_action
    ):
        raise ValueError("workflow lifecycle persisted integrity check failed")
    return StoredWorkflowLifecycleTransition(
        transition=transition,
        governance_assessment=assessment,
        transition_fingerprint=transition_fingerprint,
        governance_assessment_fingerprint=assessment_fingerprint,
    )


ArtifactPhysicalPlanContract = (
    ArtifactPhysicalApplyPlanContract | ArtifactPhysicalRollbackPlanContract
)


def _artifact_physical_plan_from_row(
    row: Row | dict[str, object],
) -> ArtifactPhysicalPlanContract:
    payload_json = str(row["plan_payload_json"])
    try:
        payload = loads(payload_json)
        if not isinstance(payload, dict):
            raise ValueError("plan payload must be an object")
        purpose = str(row["purpose"])
        payload["plan_fingerprint"] = str(row["plan_fingerprint"])
        plan: ArtifactPhysicalPlanContract
        if purpose == "apply":
            plan = ArtifactPhysicalApplyPlanContract(**payload)
            require_valid_artifact_physical_apply_plan(plan)
        elif purpose == "rollback":
            plan = ArtifactPhysicalRollbackPlanContract(**payload)
            require_valid_artifact_physical_rollback_plan(plan)
        else:
            raise ValueError("unknown saga purpose")
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("artifact physical persisted plan is invalid") from exc
    if (
        canonical_artifact_physical_payload(plan) != payload_json
        or artifact_physical_fingerprint(plan) != str(row["plan_fingerprint"])
        or plan.plan_fingerprint != str(row["plan_fingerprint"])
        or plan.saga_id != str(row["saga_id"])
        or plan.purpose != str(row["purpose"])
        or str(plan.mission_id) != str(row["mission_id"])
        or plan.physical_operation_id != str(row["physical_operation_id"])
        or plan.resource_ref != str(row["resource_ref"])
    ):
        raise ValueError("artifact physical persisted plan integrity check failed")
    return plan


def _artifact_physical_event_from_row(
    row: Row | dict[str, object],
) -> ArtifactPhysicalSagaEventContract:
    payload_json = str(row["event_payload_json"])
    try:
        payload = loads(payload_json)
        if not isinstance(payload, dict):
            raise ValueError("event payload must be an object")
        payload["event_fingerprint"] = str(row["event_fingerprint"])
        event = ArtifactPhysicalSagaEventContract(**payload)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("artifact physical persisted event is invalid") from exc
    if (
        canonical_artifact_physical_payload(event) != payload_json
        or artifact_physical_fingerprint(event) != str(row["event_fingerprint"])
        or event.event_fingerprint != str(row["event_fingerprint"])
        or event.event_id != str(row["event_id"])
        or event.saga_id != str(row["saga_id"])
        or event.sequence != int(row["sequence"])
        or event.phase != str(row["phase"])
        or event.previous_event_fingerprint
        != (
            str(row["previous_event_fingerprint"])
            if row["previous_event_fingerprint"] is not None
            else None
        )
    ):
        raise ValueError("artifact physical persisted event integrity check failed")
    return event


def _physical_artifact_version_from_row(
    row: Row | dict[str, object],
) -> PhysicalArtifactVersionContract:
    payload_json = str(row["version_payload_json"])
    try:
        payload = loads(payload_json)
        if not isinstance(payload, dict):
            raise ValueError("version payload must be an object")
        payload["version_fingerprint"] = str(row["version_fingerprint"])
        version = PhysicalArtifactVersionContract(**payload)
        require_valid_physical_artifact_version(version)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("physical artifact persisted version is invalid") from exc
    if (
        canonical_artifact_physical_payload(version) != payload_json
        or version.version_fingerprint != str(row["version_fingerprint"])
        or version.artifact_ref != str(row["artifact_ref"])
        or str(version.mission_id) != str(row["mission_id"])
        or version.artifact_version != int(row["artifact_version"])
        or str(version.owner_mission_id) != str(row["owner_mission_id"])
        or version.work_item_ref != str(row["work_item_ref"])
        or version.lineage_root_ref != str(row["lineage_root_ref"])
        or version.resource_ref != str(row["resource_ref"])
        or version.physical_operation_id != str(row["physical_operation_id"])
        or version.mutation_receipt_fingerprint != str(row["mutation_receipt_fingerprint"])
    ):
        raise ValueError("physical artifact persisted version integrity check failed")
    return version


def _artifact_physical_lineage_from_row(
    row: Row | dict[str, object],
) -> ArtifactPhysicalLineageContract:
    lineage = ArtifactPhysicalLineageContract(
        mission_id=MissionId(str(row["mission_id"])),
        lineage_root_ref=str(row["lineage_root_ref"]),
        revision=int(row["revision"]),
        active_artifact_ref=str(row["active_artifact_ref"]),
        last_saga_id=str(row["last_saga_id"]),
        last_event_fingerprint=str(row["last_event_fingerprint"]),
        updated_at=str(row["updated_at"]),
        lineage_fingerprint=str(row["lineage_fingerprint"]),
    )
    require_valid_artifact_physical_lineage(lineage)
    return lineage


def _artifact_physical_outbox_from_row(
    row: Row | dict[str, object],
) -> ArtifactPhysicalOutboxItemContract:
    payload_json = str(row["outbox_payload_json"])
    try:
        payload = loads(payload_json)
        if not isinstance(payload, dict):
            raise ValueError("outbox payload must be an object")
        payload["outbox_fingerprint"] = str(row["outbox_fingerprint"])
        item = ArtifactPhysicalOutboxItemContract(**payload)
        require_valid_artifact_physical_outbox_item(item)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("artifact physical persisted outbox is invalid") from exc
    if (
        canonical_artifact_physical_payload(item) != payload_json
        or item.outbox_fingerprint != str(row["outbox_fingerprint"])
        or item.outbox_id != str(row["outbox_id"])
        or item.saga_id != str(row["saga_id"])
    ):
        raise ValueError("artifact physical persisted outbox integrity check failed")
    return item


def _artifact_physical_delivery_from_row(
    row: Row | dict[str, object],
) -> ArtifactPhysicalOutboxDeliveryContract:
    payload_json = str(row["delivery_payload_json"])
    try:
        payload = loads(payload_json)
        if not isinstance(payload, dict):
            raise ValueError("delivery payload must be an object")
        payload["delivery_fingerprint"] = str(row["delivery_fingerprint"])
        delivery = ArtifactPhysicalOutboxDeliveryContract(**payload)
        require_valid_artifact_physical_outbox_delivery(delivery)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("artifact physical persisted delivery is invalid") from exc
    if (
        canonical_artifact_physical_payload(delivery) != payload_json
        or delivery.delivery_fingerprint != str(row["delivery_fingerprint"])
        or delivery.delivery_id != str(row["delivery_id"])
        or delivery.outbox_id != str(row["outbox_id"])
    ):
        raise ValueError("artifact physical persisted delivery integrity check failed")
    return delivery


def _local_text_physical_attestation_from_row(
    row: Row | dict[str, object],
) -> LocalTextPhysicalStateAttestationContract:
    payload_json = str(row["attestation_payload_json"])
    try:
        payload = loads(payload_json)
        if not isinstance(payload, dict):
            raise ValueError("attestation payload must be an object")
        payload["attestation_fingerprint"] = str(row["attestation_fingerprint"])
        attestation = LocalTextPhysicalStateAttestationContract(**payload)
        require_valid_local_text_physical_state_attestation(attestation)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("artifact physical persisted attestation is invalid") from exc
    if (
        canonical_artifact_physical_payload(attestation) != payload_json
        or attestation.attestation_fingerprint != str(row["attestation_fingerprint"])
        or attestation.attestation_id != str(row["attestation_id"])
        or attestation.receipt_fingerprint != str(row["receipt_fingerprint"])
    ):
        raise ValueError("artifact physical persisted attestation integrity check failed")
    return attestation


def _artifact_physical_commit_receipt_from_row(
    row: Row | dict[str, object],
) -> ArtifactPhysicalCanonicalCommitReceiptContract:
    payload_json = str(row["commit_payload_json"])
    try:
        payload = loads(payload_json)
        if not isinstance(payload, dict):
            raise ValueError("commit payload must be an object")
        payload["commit_fingerprint"] = str(row["commit_fingerprint"])
        receipt = ArtifactPhysicalCanonicalCommitReceiptContract(**payload)
        require_valid_artifact_physical_canonical_commit_receipt(receipt)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("artifact physical persisted commit receipt is invalid") from exc
    if (
        canonical_artifact_physical_payload(receipt) != payload_json
        or receipt.commit_fingerprint != str(row["commit_fingerprint"])
        or receipt.commit_id != str(row["commit_id"])
        or receipt.saga_id != str(row["saga_id"])
    ):
        raise ValueError("artifact physical persisted commit receipt integrity check failed")
    return receipt


def _validated_artifact_physical_chain(
    plan: ArtifactPhysicalPlanContract,
    rows: list[Row] | list[dict[str, object]],
) -> tuple[list[ArtifactPhysicalSagaEventContract], ArtifactPhysicalSagaStateContract]:
    events: list[ArtifactPhysicalSagaEventContract] = []
    previous: ArtifactPhysicalSagaEventContract | None = None
    for row in rows:
        event = _artifact_physical_event_from_row(row)
        require_valid_artifact_physical_saga_event(event, previous_event=previous)
        if (
            event.saga_id != plan.saga_id
            or event.purpose != plan.purpose
            or event.plan_fingerprint != plan.plan_fingerprint
            or event.physical_operation_id != plan.physical_operation_id
            or (event.sequence == 1 and event.occurred_at != plan.created_at)
        ):
            raise ValueError("artifact physical persisted event binding changed")
        events.append(event)
        previous = event
    if not events or previous is None:
        raise ValueError("artifact physical saga has no checkpoint")
    return events, saga_state_from_event(
        previous,
        plan=plan,
        previous_event=events[-2] if len(events) > 1 else None,
    )


@dataclass(frozen=True)
class StoredSkillCandidate:
    candidate: SkillCandidateContract


def _stored_skill_candidate_from_row(row: Row | dict[str, object]) -> StoredSkillCandidate:
    return StoredSkillCandidate(
        candidate=SkillCandidateContract(
            skill_candidate_id=str(row["skill_candidate_id"]),
            skill_id=str(row["skill_id"]),
            skill_name=str(row["skill_name"]),
            version=str(row["version"]),
            workflow_profile=str(row["workflow_profile"]),
            domain=str(row["domain"]),
            specialist_type=str(row["specialist_type"]),
            inputs=list(loads(str(row["inputs"] or "[]"))),
            outputs=list(loads(str(row["outputs"] or "[]"))),
            allowed_tools=list(loads(str(row["allowed_tools"] or "[]"))),
            bounded_instructions=list(loads(str(row["bounded_instructions"] or "[]"))),
            risk_level=RiskLevel(str(row["risk_level"])),
            evidence_refs=list(loads(str(row["evidence_refs"] or "[]"))),
            source_pattern_refs=list(loads(str(row["source_pattern_refs"] or "[]"))),
            failure_modes=list(loads(str(row["failure_modes"] or "[]"))),
            proposed_tests=list(loads(str(row["proposed_tests"] or "[]"))),
            rollback_plan_ref=str(row["rollback_plan_ref"]),
            registry_status=str(row["registry_status"]),
            review_status=str(row["review_status"]),
            activation_status=str(row["activation_status"]),
            blockers=list(loads(str(row["blockers"] or "[]"))),
            sandbox_required=bool(row["sandbox_required"]),
            human_review_required=bool(row["human_review_required"]),
            automatic_activation_allowed=bool(row["automatic_activation_allowed"]),
            automatic_promotion_allowed=bool(row["automatic_promotion_allowed"]),
            core_mutation_allowed=bool(row["core_mutation_allowed"]),
            memory_write_mode=str(row["memory_write_mode"]),
            timestamp=str(row["timestamp"]),
        )
    )


def _stored_memory_lifecycle_review_from_row(
    row: Row | dict[str, object],
) -> StoredMemoryLifecycleReviewDecision:
    return StoredMemoryLifecycleReviewDecision(
        decision=MemoryLifecycleReviewDecisionContract(
            review_decision_id=str(row["review_decision_id"]),
            candidate_id=str(row["candidate_id"]),
            maintenance_action=str(row["maintenance_action"]),
            decision_action=str(row["decision_action"]),
            review_status=str(row["review_status"]),
            operator_ref=str(row["operator_ref"]),
            evidence_refs=list(loads(str(row["evidence_refs"] or "[]"))),
            rollback_plan_ref=str(row["rollback_plan_ref"]),
            governance_assessment_id=str(row["governance_assessment_id"]),
            timestamp=str(row["timestamp"]),
            review_notes=list(loads(str(row["review_notes"] or "[]"))),
            execution_authorized=bool(row["execution_authorized"]),
            automatic_execution_allowed=bool(row["automatic_execution_allowed"]),
            core_mutation_allowed=bool(row["core_mutation_allowed"]),
        )
    )


@dataclass(frozen=True)
class StoredSpecialistSharedMemory:
    session_id: str
    specialist_type: str
    sharing_mode: str
    continuity_mode: str
    shared_memory_brief: str
    write_policy: str
    updated_at: str
    user_id: str | None = None
    consumer_mode: str = "baseline_shared_context"
    source_mission_id: str | None = None
    source_mission_goal: str | None = None
    mission_context_brief: str | None = None
    domain_context_brief: str | None = None
    continuity_context_brief: str | None = None
    consumer_profile: str | None = None
    consumer_objective: str | None = None
    expected_deliverables: list[str] = field(default_factory=list)
    telemetry_focus: list[str] = field(default_factory=list)
    related_mission_ids: list[str] = field(default_factory=list)
    memory_refs: list[str] = field(default_factory=list)
    memory_class_policies: dict[str, dict[str, object]] = field(default_factory=dict)
    consumed_memory_classes: list[str] = field(default_factory=list)
    memory_write_policies: dict[str, str] = field(default_factory=dict)
    semantic_focus: list[str] = field(default_factory=list)
    open_loops: list[str] = field(default_factory=list)
    last_recommendation: str | None = None
    semantic_memory_lifecycle: str | None = None
    procedural_memory_lifecycle: str | None = None
    memory_lifecycle_status: str | None = None
    memory_review_status: str | None = None
    procedural_artifact_status: str | None = None
    procedural_artifact_refs: list[str] = field(default_factory=list)
    procedural_artifact_version: int | None = None
    procedural_artifact_summary: str | None = None
    domain_mission_link_reason: str | None = None
    recurrent_context_status: str = "not_applicable"
    recurrent_interaction_count: int = 0
    recurrent_context_brief: str | None = None
    recurrent_domain_focus: list[str] = field(default_factory=list)
    recurrent_memory_refs: list[str] = field(default_factory=list)
    recurrent_continuity_modes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class MemoryCorpusSummary:
    user_scope_records: int
    mission_state_records: int
    specialist_context_records: int
    semantic_records: int
    procedural_records: int
    retained_records: int
    promoted_records: int
    aging_records: int
    review_recommended_records: int
    fixed_records: int
    operational_records: int
    archivable_records: int
    consolidating_records: int


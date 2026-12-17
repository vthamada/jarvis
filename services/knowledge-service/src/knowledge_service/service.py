"""Deterministic local knowledge service aligned to the canonical domain map."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from json import loads
from pathlib import Path
from unicodedata import normalize

from shared.contracts import (
    DomainKnowledgePackContract,
    DomainOnboardingAssessmentContract,
    DomainOnboardingCandidateContract,
    DomainRegistryEntryContract,
    DomainSpecialistRouteContract,
    KnowledgeSourceEvidenceContract,
    TechnologyRadarIntakeContract,
)
from shared.domain_onboarding import (
    DEFAULT_DOMAIN_ONBOARDING_BASELINE_PATH,
    assess_domain_onboarding_candidate,
    load_domain_onboarding_manifest,
)
from shared.domain_registry import (
    FALLBACK_RUNTIME_ROUTE,
    DomainEntry,
    canonical_scopes_for_route,
    load_domain_registries,
    route_routing_source,
)
from shared.reviewed_knowledge import ReviewedKnowledgeContext
from shared.specialist_registry import CANONICAL_SPECIALIST_TYPES
from shared.technology_radar_intake import (
    technology_radar_intake_fingerprint,
    technology_radar_source_identity,
    validate_technology_radar_intake,
)

from .routing_aliases import routing_aliases


@dataclass(frozen=True)
class KnowledgeDomain:
    """Curated local knowledge entry used by deterministic retrieval."""

    name: str
    keywords: list[str]
    snippets: list[str]
    registry_entry: DomainRegistryEntryContract | None = None
    source_metadata: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class KnowledgeRetrievalResult:
    """Structured retrieval result for planning and analysis flows."""

    intent: str
    query: str
    active_domains: list[str]
    registry_domains: list[str]
    snippets: list[str]
    sources: list[str]
    specialist_routes: list[DomainSpecialistRouteContract]
    source_evidence: list[KnowledgeSourceEvidenceContract] = field(default_factory=list)
    provenance_status: str = "missing"
    freshness_status: str = "unknown"
    conflict_status: str = "unknown"
    uncertainty_notes: list[str] = field(default_factory=list)
    reviewed_knowledge: ReviewedKnowledgeContext | None = field(default=None, repr=False)


@dataclass(frozen=True)
class TechnologyRadarIntakeAssessment:
    """Read-only intake qualification that grants no registry or runtime authority."""

    intake_id: str
    intake_version: str
    status: str
    blockers: list[str]
    source_identity: tuple[str, str] | None
    intake_fingerprint: str
    eligible_for_reviewed_registry: bool
    source_trusted: bool = False
    read_only: bool = True
    registry_write_authorized: bool = False
    network_fetch_allowed: bool = False
    knowledge_ingestion_allowed: bool = False
    evolution_proposal_allowed: bool = False
    dependency_installation_allowed: bool = False
    execution_allowed: bool = False
    runtime_activation_allowed: bool = False
    promotion_authorized: bool = False
    automatic_promotion_allowed: bool = False
    core_mutation_allowed: bool = False
    priority_mutation_allowed: bool = False


# In source/editable checkouts the service is nested under services; a flat
# package places knowledge beside knowledge_service. Never search the caller's
# working directory or a different checkout when a resource is missing.
_PACKAGE = Path(__file__).resolve().parent
_ROOT = (
    _PACKAGE.parents[3]
    if _PACKAGE.parts[-4:] == ("services", "knowledge-service", "src", "knowledge_service")
    else _PACKAGE.parent
)
DEFAULT_CORPUS_PATH = _ROOT / "knowledge" / "curated" / "v1_corpus.json"
DEFAULT_DOMAIN_REGISTRY_PATH = _ROOT / "knowledge" / "curated" / "domain_registry.json"


class KnowledgeService:
    """Provide deterministic retrieval from a local curated corpus."""

    name = "knowledge-service"
    _DOMAIN_NAME_MATCH_WEIGHT: float = 1.6
    _KEYWORD_MATCH_WEIGHT: float = 1.25
    _REGISTRY_ROUTE_MATCH_WEIGHT: float = 6.0
    _REGISTRY_CANONICAL_MATCH_WEIGHT: float = 5.0

    def __init__(
        self,
        corpus_path: str | None = None,
        domain_registry_path: str | None = None,
    ) -> None:
        resolved_path = Path(corpus_path) if corpus_path else DEFAULT_CORPUS_PATH
        self.corpus_path = resolved_path
        registry_path = (
            Path(domain_registry_path) if domain_registry_path else DEFAULT_DOMAIN_REGISTRY_PATH
        )
        (
            self.canonical_domain_registry,
            self.domain_routes,
        ) = self._load_domain_registry(registry_path)
        self.domains = self._load_domains(resolved_path)

    def retrieve_for_intent(
        self,
        *,
        intent: str,
        query: str,
        as_of: str | None = None,
        reviewed_knowledge: ReviewedKnowledgeContext | None = None,
        reviewed_as_of: str | None = None,
    ) -> KnowledgeRetrievalResult:
        """Return the most relevant domains and snippets for the given intent."""

        active_domains = self._select_domains(intent, query)
        registry_domains = self._resolve_canonical_domains(active_domains)
        snippets = [
            self.domains[domain].snippets[0] for domain in active_domains if domain in self.domains
        ]
        retrieved_at = as_of or datetime.now(UTC).isoformat()
        source_evidence = [
            self._build_source_evidence(domain, retrieved_at=retrieved_at)
            for domain in active_domains
            if domain in self.domains
        ]
        sources = [item.source_ref for item in source_evidence]
        provenance_status = self._aggregate_status(
            [item.provenance_status for item in source_evidence],
            preferred="complete",
            priority=("missing", "partial", "complete"),
            empty="missing",
        )
        freshness_status = self._aggregate_status(
            [item.freshness_status for item in source_evidence],
            preferred="current",
            priority=("stale", "unknown", "current"),
            empty="unknown",
        )
        conflict_status = self._aggregate_status(
            [item.conflict_status for item in source_evidence],
            preferred="none_declared",
            priority=("conflict_detected", "unknown", "none_declared"),
            empty="unknown",
        )
        uncertainty_notes = list(
            dict.fromkeys(
                note
                for item in source_evidence
                for note in item.uncertainty_notes
            )
        )
        specialist_routes = self._resolve_specialist_routes(active_domains)
        result = KnowledgeRetrievalResult(
            intent=intent,
            query=query,
            active_domains=active_domains,
            registry_domains=registry_domains,
            snippets=snippets,
            sources=sources,
            specialist_routes=specialist_routes,
            source_evidence=source_evidence,
            provenance_status=provenance_status,
            freshness_status=freshness_status,
            conflict_status=conflict_status,
            uncertainty_notes=uncertainty_notes,
        )
        if reviewed_knowledge is not None:
            from .request_evidence import attach_reviewed_evidence

            return attach_reviewed_evidence(
                result, reviewed_knowledge,
                as_of=(datetime.now(UTC).isoformat()
                       if reviewed_as_of is None else reviewed_as_of),
            )
        return result

    def _build_source_evidence(
        self,
        domain_name: str,
        *,
        retrieved_at: str,
    ) -> KnowledgeSourceEvidenceContract:
        domain = self.domains[domain_name]
        metadata = {**self.source_policy, **domain.source_metadata}
        source_prefix = str(metadata.get("source_ref_prefix") or "").rstrip("/")
        explicit_source_ref = str(metadata.get("source_ref") or "").strip()
        source_ref = explicit_source_ref or (
            f"{source_prefix}/{domain_name}"
            if source_prefix
            else f"local://knowledge/{domain_name}"
        )
        source_kind = str(metadata.get("source_kind") or "unspecified")
        reviewed_at = self._optional_text(metadata.get("reviewed_at"))
        published_at = self._optional_text(metadata.get("published_at"))
        valid_until = self._optional_text(metadata.get("valid_until"))
        provenance_fields = (source_prefix or explicit_source_ref, source_kind, reviewed_at)
        if all(provenance_fields) and source_kind != "unspecified":
            provenance_status = "complete"
        elif any(provenance_fields) and source_kind != "unspecified":
            provenance_status = "partial"
        else:
            provenance_status = "missing"

        freshness_status, freshness_note = self._freshness_status(
            retrieved_at=retrieved_at,
            valid_until=valid_until,
        )
        conflict_refs = [str(item) for item in metadata.get("conflict_refs", [])]
        declared_conflict_status = str(metadata.get("conflict_status") or "unknown")
        conflict_status = (
            "conflict_detected" if conflict_refs else declared_conflict_status
        )
        if conflict_status not in {"conflict_detected", "none_declared"}:
            conflict_status = "unknown"

        uncertainty_notes: list[str] = []
        if provenance_status == "missing":
            uncertainty_notes.append(f"source metadata missing for {domain_name}")
        elif provenance_status == "partial":
            uncertainty_notes.append(f"source metadata incomplete for {domain_name}")
        if freshness_note:
            uncertainty_notes.append(freshness_note)
        if conflict_status == "unknown":
            uncertainty_notes.append(f"source conflict status unknown for {domain_name}")
        if conflict_refs:
            uncertainty_notes.append(f"source conflicts declared for {domain_name}")

        return KnowledgeSourceEvidenceContract(
            source_ref=source_ref,
            domain_name=domain_name,
            source_kind=source_kind,
            retrieved_at=retrieved_at,
            provenance_status=provenance_status,
            freshness_status=freshness_status,
            conflict_status=conflict_status,
            confidence_status=str(metadata.get("confidence_status") or "unverified"),
            published_at=published_at,
            reviewed_at=reviewed_at,
            valid_until=valid_until,
            conflict_refs=conflict_refs,
            uncertainty_notes=uncertainty_notes,
        )

    @staticmethod
    def _optional_text(value: object | None) -> str | None:
        normalized = str(value).strip() if value is not None else ""
        return normalized or None

    @classmethod
    def _freshness_status(
        cls,
        *,
        retrieved_at: str,
        valid_until: str | None,
    ) -> tuple[str, str | None]:
        if not valid_until:
            return "unknown", "source freshness window missing"
        try:
            retrieval_time = cls._parse_timestamp(retrieved_at)
            expiry_time = cls._parse_timestamp(valid_until)
        except ValueError:
            return "unknown", "source freshness timestamp invalid"
        if retrieval_time <= expiry_time:
            return "current", None
        return "stale", f"source freshness expired at {valid_until}"

    @staticmethod
    def _parse_timestamp(value: str) -> datetime:
        normalized = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)

    @staticmethod
    def _aggregate_status(
        values: list[str],
        *,
        preferred: str,
        priority: tuple[str, ...],
        empty: str,
    ) -> str:
        if not values:
            return empty
        for candidate in priority:
            if candidate in values:
                return candidate
        return preferred

    def list_domains(self) -> list[str]:
        """Expose the curated runtime domains available to deterministic retrieval."""

        return list(self.domains.keys())

    def list_registry_domains(self) -> list[str]:
        """Expose the canonical registry domains available to the system."""

        return list(self.canonical_domain_registry.keys())

    def list_runtime_route_domains(self) -> list[str]:
        """Expose runtime route labels currently wired into retrieval."""

        return list(self.domain_routes.keys())

    def assess_technology_radar_intake(
        self,
        intake: TechnologyRadarIntakeContract,
    ) -> TechnologyRadarIntakeAssessment:
        """Qualify one reviewed reference without storing, fetching or ingesting it."""

        blockers = validate_technology_radar_intake(intake)
        eligible = not blockers
        source_identity = None
        try:
            resolved_source_identity = technology_radar_source_identity(
                intake.source_locator,
                intake.source_version_ref,
            )
        except ValueError:
            pass
        else:
            if "source_locator_not_canonical" not in blockers:
                source_identity = resolved_source_identity
        return TechnologyRadarIntakeAssessment(
            intake_id=intake.intake_id,
            intake_version=intake.intake_version,
            status=(
                "eligible_for_reviewed_registry" if eligible else "blocked"
            ),
            blockers=list(blockers),
            source_identity=source_identity,
            intake_fingerprint=technology_radar_intake_fingerprint(intake),
            eligible_for_reviewed_registry=eligible,
        )

    def assess_domain_onboarding(
        self,
        *,
        candidate: DomainOnboardingCandidateContract,
        knowledge_pack: DomainKnowledgePackContract,
    ) -> DomainOnboardingAssessmentContract:
        """Assess a candidate without changing canonical or runtime registries."""

        return assess_domain_onboarding_candidate(
            candidate=candidate,
            knowledge_pack=knowledge_pack,
            canonical_domains=self.canonical_domain_registry,
            runtime_routes=self.domain_routes,
            canonical_specialist_types=CANONICAL_SPECIALIST_TYPES,
        )

    def assess_domain_onboarding_manifest(
        self,
        manifest_path: str | None = None,
    ) -> DomainOnboardingAssessmentContract:
        """Load and assess the bounded baseline or another local candidate manifest."""

        candidate, knowledge_pack = load_domain_onboarding_manifest(
            Path(manifest_path) if manifest_path else DEFAULT_DOMAIN_ONBOARDING_BASELINE_PATH
        )
        return self.assess_domain_onboarding(
            candidate=candidate,
            knowledge_pack=knowledge_pack,
        )

    @staticmethod
    def _normalize_text(value: str) -> str:
        folded = normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
        return folded.lower().replace("_", " ")

    def _select_domains(self, intent: str, query: str) -> list[str]:
        normalized_query = routing_aliases(self._normalize_text(query))
        scores: dict[str, float] = {}
        for domain_name, entry in self.domains.items():
            route_entry = self.domain_routes.get(domain_name)
            if route_entry is not None and route_entry.maturity == "canonical_only":
                scores[domain_name] = 0.0
                continue
            score = self._intent_prior(intent, domain_name)
            score += self._registry_declaration_boost(domain_name, normalized_query)
            normalized_domain_name = self._normalize_text(domain_name)
            if normalized_domain_name and normalized_domain_name in normalized_query:
                score += self._DOMAIN_NAME_MATCH_WEIGHT
            score += sum(
                self._KEYWORD_MATCH_WEIGHT
                for keyword in entry.keywords
                if self._normalize_text(keyword) in normalized_query
            )
            scores[domain_name] = score
        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        selected = [name for name, score in ranked if score > 0.0]
        return selected[:3] or [FALLBACK_RUNTIME_ROUTE]

    def _registry_declaration_boost(self, route_name: str, normalized_query: str) -> float:
        entry = self.domain_routes.get(route_name)
        if entry is None:
            return 0.0
        boost = 0.0
        route_tokens = {
            self._normalize_text(route_name),
            self._normalize_text(route_name.replace("_", " ")),
            self._normalize_text(entry.display_name),
        }
        if any(token and token in normalized_query for token in route_tokens):
            boost = max(boost, self._REGISTRY_ROUTE_MATCH_WEIGHT)
        for canonical_ref in entry.canonical_refs:
            canonical_entry = self.canonical_domain_registry.get(canonical_ref)
            canonical_tokens = {
                self._normalize_text(canonical_ref),
                self._normalize_text(canonical_ref.replace("_", " ")),
            }
            if canonical_entry is not None:
                canonical_tokens.add(self._normalize_text(canonical_entry.display_name))
            if any(token and token in normalized_query for token in canonical_tokens):
                boost = max(boost, self._REGISTRY_CANONICAL_MATCH_WEIGHT)
        if boost and entry.maturity == "active_specialist":
            boost += 0.4
        elif boost and entry.maturity == "active_registry":
            boost += 0.2
        return boost

    def _intent_prior(self, intent: str, domain_name: str) -> float:
        route_entry = self.domain_routes.get(domain_name)
        if route_entry is None:
            return 0.0
        scopes = canonical_scopes_for_route(domain_name)
        maturity = route_entry.maturity
        if intent == "planning":
            if "operational" in scopes:
                return 1.8
            if "primary" in scopes:
                return 1.4
            return 0.4
        if intent == "analysis":
            if maturity in {"shadow_specialist", "active_specialist"}:
                return 1.7 if maturity == "active_specialist" else 1.6
            if "primary" in scopes:
                return 1.3
            if "operational" in scopes:
                return 0.8
            return 0.5
        return 0.4

    @staticmethod
    def _to_registry_contract(entry: DomainEntry) -> DomainRegistryEntryContract:
        return DomainRegistryEntryContract(
            domain_name=entry.domain_name,
            display_name=entry.display_name,
            domain_scope=entry.domain_scope,
            activation_stage=entry.activation_stage,
            maturity=entry.maturity,
            canonical_refs=list(entry.canonical_refs),
            linked_specialist_type=entry.linked_specialist_type,
            specialist_mode=entry.specialist_mode,
            summary=entry.summary,
        )

    def _load_domain_registry(
        self,
        registry_path: Path,
    ) -> tuple[dict[str, DomainRegistryEntryContract], dict[str, DomainRegistryEntryContract]]:
        canonical_entries, runtime_entries = load_domain_registries(registry_path)
        canonical_domains = {
            name: self._to_registry_contract(entry) for name, entry in canonical_entries.items()
        }
        runtime_routes = {
            name: self._to_registry_contract(entry) for name, entry in runtime_entries.items()
        }
        return canonical_domains, runtime_routes

    def _load_domains(self, corpus_path: Path) -> dict[str, KnowledgeDomain]:
        payload = loads(corpus_path.read_text(encoding="utf-8"))
        self.source_policy = dict(payload.get("source_policy", {}))
        return {
            item["name"]: KnowledgeDomain(
                name=item["name"],
                keywords=item.get("keywords", []),
                snippets=item.get("snippets", []),
                registry_entry=self.domain_routes.get(item["name"]),
                source_metadata=dict(item.get("source", {})),
            )
            for item in payload.get("domains", [])
        }

    def _resolve_canonical_domains(self, active_domains: list[str]) -> list[str]:
        canonical_domains: list[str] = []
        for domain_name in active_domains:
            entry = self.domain_routes.get(domain_name)
            if entry is None:
                continue
            for canonical_ref in entry.canonical_refs:
                if canonical_ref not in canonical_domains:
                    canonical_domains.append(canonical_ref)
        return canonical_domains

    def _resolve_specialist_routes(
        self,
        active_domains: list[str],
    ) -> list[DomainSpecialistRouteContract]:
        routes: list[DomainSpecialistRouteContract] = []
        for domain_name in active_domains:
            entry = self.domain_routes.get(domain_name)
            if not entry or not entry.linked_specialist_type or not entry.specialist_mode:
                continue
            routes.append(
                DomainSpecialistRouteContract(
                    domain_name=domain_name,
                    specialist_type=entry.linked_specialist_type,
                    specialist_mode=entry.specialist_mode,
                    routing_reason=entry.summary
                    or f"rota canonica ativa para o dominio {domain_name}",
                    canonical_domain_refs=list(entry.canonical_refs),
                    routing_source=route_routing_source(domain_name),
                )
            )
        return routes

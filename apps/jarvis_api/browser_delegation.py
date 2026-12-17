"""Host-only, directed review of a synthetic browser observation, not an LLM turn.

The host owns consent, the mission ledger and browser provenance. A reviewer checks
a closed, independent reference catalog, never instructions or arbitrary DOM text.
The canonical collaboration receipt has no power to launch a browser or an agent.
"""

from __future__ import annotations

import hashlib
import json
import re

from memory_service.collaboration import CollaborationRefused

from apps.jarvis_api.agent_profiles import AgentProfiles
from apps.jarvis_api.contracts import LocalWebRejected

_CATALOG = {
    "P-101": "P-101 | Separado | 17 unidades",
    "P-202": "P-202 | Em trânsito | 23 unidades",
    "P-303": None,
}


def _refuse():
    raise ValueError("browser_delegation_refused")


def _record(profiles, binding, *, consent=False, receipt_sha256=None):
    if type(profiles) is not AgentProfiles or type(binding) is not dict:
        _refuse()
    try:
        # Resolve model aliases through the same host profile registry. The
        # repository checks membership and epochs again at the commit boundary.
        for key in ("reader_id", "reviewer_id"):
            profiles.resolve_agent(binding.get(key))
        return profiles._coordinator.browser_review(
            binding=binding, consent=consent, receipt_sha256=receipt_sha256,
        )
    except (CollaborationRefused, LocalWebRejected):
        _refuse()


def _reviewers(profiles, group_id, reader_id, capabilities):
    snapshot = profiles.snapshot()
    groups = [g for g in snapshot["groups"] if g["group_id"] == group_id]
    if len(groups) != 1 or reader_id not in groups[0]["agent_ids"]:
        _refuse()
    reader = profiles.resolve_agent(reader_id)
    members = groups[0]["agent_ids"]
    if any(key == reader_id or key not in members for key in capabilities):
        _refuse()
    active = {a["agent_id"] for a in snapshot["agents"] if a["status"] == "active"}
    candidates = []
    for key in members:
        if key in active and key in capabilities:
            agent = profiles.resolve_agent(key)
            candidates.append((key, agent["revision"], capabilities[key]))
    return reader["revision"], candidates


def propose_reviewer(profiles, *, group_id, reader_id, capabilities, order_id, mission_id,
                     choose=None, budget=0):
    """Host preview only. Never accept a capability map or selector from the page.

    A trusted optional port owns its deadline and gets at most one call with
    anonymous capability labels. No profile text, identifiers or observation.
    A proposal fingerprint checks equality, not authority or operator consent.
    """
    if (type(profiles) is not AgentProfiles or type(group_id) is not str
            or type(mission_id) is not str or not re.fullmatch(r"browser-[0-9a-f]{32}", mission_id)
            or type(reader_id) is not str or type(order_id) is not str or order_id not in _CATALOG
            or type(capabilities) is not dict or len(capabilities) > 7
            or any(type(k) is not str or type(v) is not str or v not in ("orders-v1", "catalog-v1")
                   for k, v in capabilities.items())
            or type(budget) is not int or budget not in (0, 1)
            or choose is not None and not callable(choose)):
        _refuse()
    try:
        revision, candidates = _reviewers(profiles, group_id, reader_id, capabilities)
    except LocalWebRejected:
        _refuse()
    decision = dict(group_id=group_id, reader_id=reader_id, reader_revision=revision,
                    mission_id=mission_id, order_id=order_id, calls=0,
                    candidates_sha256=_digest(candidates))

    def abstain(reason):
        return dict(decision, status="abstained", reviewer_id=None, reviewer_revision=None,
                    reason=reason, fingerprint=None)

    if not candidates:
        return abstain("no_active_reviewer")
    if choose is None:
        best = [row for row in candidates if row[2] == "orders-v1"] or candidates
        if len(best) != 1:
            return abstain("ambiguous_reviewers")
        target, epoch, capability = best[0]
        reason = "orders_specialist" if capability == "orders-v1" else "catalog_reviewer"
    else:
        if not budget:
            return abstain("budget_exhausted")
        decision["calls"] = 1
        try:
            choice = choose(dict(task="review-orders-v1", candidates=[
                dict(slot=i, capability=row[2]) for i, row in enumerate(candidates)
            ]))
        except Exception:
            return abstain("selector_unavailable")
        if (type(choice) is not dict or set(choice) != {"action", "slot"}
                or type(choice["action"]) is not str):
            return abstain("invalid_selection")
        slot = choice["slot"]
        if choice["action"] == "abstain" and slot is None:
            return abstain("selector_abstained")
        if (choice["action"] != "select" or type(slot) is not int
                or not 0 <= slot < len(candidates)):
            return abstain("invalid_selection")
        target, epoch, _ = candidates[slot]
        reason = "selector_choice"
        try:
            if (revision, candidates) != _reviewers(profiles, group_id, reader_id, capabilities):
                return abstain("profiles_changed")
        except (LocalWebRejected, ValueError):
            return abstain("profiles_changed")
    decision.update(status="proposed", reviewer_id=target, reviewer_revision=epoch, reason=reason)
    return dict(decision, fingerprint=_digest(decision))


def bind_agents(profiles, *, mission_id, order_id, group_id, reader_id, reviewer_id,
                consent=False, proposal=None, approved_fingerprint=None):
    """Called once by the trusted host on explicit consent; idempotent on the same scope."""
    if consent is not True or type(profiles) is not AgentProfiles:
        _refuse()
    try:
        reader = profiles.resolve_agent(reader_id)
        reviewer = profiles.resolve_agent(reviewer_id)
    except LocalWebRejected:
        _refuse()
    binding = dict(
        mission_id=mission_id, order_id=order_id, group_id=group_id, reader_id=reader_id,
        reviewer_id=reviewer_id, reader_revision=reader["revision"],
        reviewer_revision=reviewer["revision"],
    )
    if proposal is not None or approved_fingerprint is not None:
        if type(proposal) is not dict or type(approved_fingerprint) is not str:
            _refuse()
        preview = proposal.copy()
        if (preview.pop("fingerprint", None) != approved_fingerprint
                or preview.get("status") != "proposed"
                or any(preview.get(k) != v for k, v in binding.items())
                or _digest(preview) != approved_fingerprint):
            _refuse()
    _record(profiles, binding, consent=True)
    return binding


def _result(binding, mission_id, order_id):
    if (type(binding) is not dict or type(mission_id) is not str or type(order_id) is not str
            or type(binding.get("reader_id")) is not str
            or type(binding.get("reviewer_id")) is not str
            or binding.get("mission_id") != mission_id or order_id not in _CATALOG
            or binding.get("order_id") != order_id):
        _refuse()
    quote = _CATALOG[order_id]
    return dict(
        mission_id=mission_id, order_id=order_id, reader_id=binding.get("reader_id"),
        reviewer_id=binding.get("reviewer_id"), status="verified" if quote else "missing",
        method="catalog-v1", quote=quote,
    )


def _digest(receipt):
    raw = json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def check_agents(profiles, binding):
    """Recheck the exact persisted mandate before dispatch. Does not acquire a job lease."""
    if _record(profiles, binding) is not None:
        # A stale operational journal must not redispatch a reviewed mission.
        _refuse()


def find_review(profiles, binding, *, mission_id, order_id):
    """Read a verified receipt only. A mandate or known catalog item alone is not evidence."""
    saved = _record(profiles, binding)
    result = _result(binding, mission_id, order_id)
    if saved is None:
        return None
    if saved != _digest(result):
        _refuse()
    return result


def review_order(profiles, binding, *, mission_id, order_id, observation):
    """Only the trusted host can attest that the observation came from its isolated worker."""
    result = _result(binding, mission_id, order_id)
    quote = result["quote"]
    expected = dict(catalog="orders-v1", order_id=order_id, status="found" if quote else "missing",
                    quote=quote)
    if (type(observation) is not dict or any(type(k) is not str or v is not None
                                            and type(v) is not str for k, v in observation.items())
            or observation != expected):
        _refuse()
    digest = _digest(result)
    if _record(profiles, binding, receipt_sha256=digest) != digest:
        _refuse()
    return result

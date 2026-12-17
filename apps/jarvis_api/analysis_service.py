"""Single-flight local Core composition with ephemeral, server-owned tickets.

Revocation/expiry fences delivery, not a rollback of an already-running Core
commit. A failed outcome may have been persisted and is never rerun. Injected
factories are a test seam, not a promoted provider or execution capability.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from math import isfinite
from pathlib import Path
from threading import Condition, Event, RLock, Thread
from uuid import uuid4

from apps.jarvis_api.analysis_validation import (
    _INTENT,
    _MEMORY,
    _NAMES,
    _analysis_core,
    _fresh_runtime,
    _generative_block,
    _hash,
    _identity,
    _reject,
    _stamp,
    _text,
)
from apps.jarvis_api.analysis_validation import (
    _STAMP as _STAMP,
)
from apps.jarvis_api.analysis_validation import (
    _deny_operation as _deny_operation,
)
from apps.jarvis_api.analysis_validation import (
    _literal_values as _literal_values,
)
from apps.jarvis_api.contracts import (
    ANALYSIS_GENERATIVE_SCHEMA,
    ANALYSIS_SCHEMA,
    CONVERSATION_SCHEMA,
    DIALOGUE_SCHEMA,
    DIALOGUE_TOOLS_SCHEMA,
    GENERATIVE_ERROR_CODES,
    MAX_QUERY_CHARACTERS,
    MAX_RESPONSE_CHARACTERS,
    MAX_TICKETS,
    TICKET_PATTERN,
    TICKET_SECONDS,
    LocalWebRejected,
    SessionIdentity,
)
from shared.contracts import InputContract
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER
from shared.types import ChannelType, InputType, RequestId, SessionId


@dataclass
class _Ticket:
    identity: SessionIdentity
    ticket: str
    expires: float
    cancelled: Event
    mode: str = "native"
    status: str = "issued"
    phase: str = "issued"
    error: str | None = None
    result: dict | None = None
    canonical_identity: SessionIdentity | None = None
    agent_binding: tuple | None = None

    def __setattr__(self, name, value):
        if name in {"mode", "canonical_identity", "agent_binding"} and name in self.__dict__:
            raise AttributeError("ticket_mode_immutable")
        super().__setattr__(name, value)


class AnalysisService:
    """One active Core call globally, with bounded in-memory ticket history."""

    def __init__(self, runtime_dir: Path, *, core_factory=None, clock=time.monotonic,
                 generative_profile=None, conversation_profile=None, conversation_workspace=None,
                 enable_agent_profiles=False):
        if (type(enable_agent_profiles) is not bool
                or enable_agent_profiles and conversation_workspace is None):
            _reject("agent_profiles_refused")
        self._agent_profiles_enabled = enable_agent_profiles
        self._workspace = conversation_workspace
        try:
            self.runtime_dir = Path(runtime_dir)
            if conversation_workspace is None:
                _fresh_runtime(self.runtime_dir)
            else:
                from apps.jarvis_api.conversation_workspace import ConversationWorkspace
                if (type(conversation_workspace) is not ConversationWorkspace
                        or self.runtime_dir != conversation_workspace.runtime_dir):
                    _reject()
                conversation_workspace.validate()
            if not callable(clock) or (core_factory is not None and not callable(core_factory)):
                _reject()
        except Exception:
            _reject()
        self._factory = core_factory if core_factory is not None else _analysis_core
        self._conversation_profile = conversation_profile
        self._conversation_binding = None
        if conversation_profile is not None:
            from apps.jarvis_api.native_conversation_profile import NativeConversationProfile
            if (type(conversation_profile) is not NativeConversationProfile
                    or generative_profile is not None):
                _reject('conversation_unavailable')
            self._conversation_binding = conversation_profile._snapshot()
            self._conversation_fence()
        self._generative_profile = generative_profile
        self._profile_binding = None
        if generative_profile is not None:
            from apps.jarvis_api.generative_profile import GenerativeProfile
            if type(generative_profile) is not GenerativeProfile:
                _reject("generative_unavailable")
            try:
                self._profile_binding = (generative_profile.model, generative_profile.provider_id,
                                         generative_profile.evidence_mode,
                                         generative_profile.timeout_seconds,
                                         generative_profile.port_for,
                                         generative_profile._snapshot())
                self._profile_fence()
            except Exception:
                _reject("generative_unavailable")
        self._clock, self._last = clock, None
        self._lock = RLock()
        self._state_changed = Condition(self._lock)
        self._tickets, self._current, self._identities = {}, {}, {}
        self._revoked = set()
        self._closed, self._core, self._active, self._worker = False, None, None, None
        self._agents = None
        self._groups = None

    @property
    def history_enabled(self):
        return self._workspace is not None

    @property
    def agent_profiles_enabled(self):
        return self._agent_profiles_enabled

    def _ensure_core(self):
        # Call under the service lock. Metadata and model work share one Core;
        # constructing it does not construct an inference provider.
        if self._core is None:
            if self._workspace is None:
                _fresh_runtime(self.runtime_dir)
            else:
                self._workspace.validate()
            self._core = self._factory(self.runtime_dir)
            if self._workspace is not None:
                self._workspace.validate()
        return self._core

    def _profiles(self, identity, *, idle=True):
        self._history(identity)
        if not self.agent_profiles_enabled:
            _reject("agent_profiles_disabled")
        if idle:
            self._selection_idle()
        if self._agents is None:
            from apps.jarvis_api.agent_profiles import AgentProfiles
            self._agents = AgentProfiles(self._ensure_core(), authorized=True)
        return self._agents

    def agent_profiles(self, identity):
        with self._lock:
            return self._profiles(identity).snapshot()

    def _group_chat(self, identity):
        self._history(identity)
        if not self.agent_profiles_enabled:
            _reject("group_chat_disabled")
        if self._groups is None:
            from apps.jarvis_api.group_chat_service import GroupChatService
            self._groups = GroupChatService(self, self._profiles(identity))
        return self._groups

    def group_chat(self, identity, group_id, *, before=None):
        with self._lock:
            return self._group_call(identity, "read", group_id, before=before)

    def group_send(self, identity, group_id, **values):
        with self._lock:
            return self._group_call(identity, "start", group_id, **values)

    def group_run(self, identity, run_id):
        with self._lock:
            return self._group_call(identity, "status", run_id)

    def group_cancel(self, identity, run_id):
        with self._lock:
            return self._group_call(identity, "cancel", run_id)

    def _group_call(self, identity, method, *arguments, **values):
        try:
            return getattr(self._group_chat(identity), method)(identity, *arguments, **values)
        except LocalWebRejected:
            raise
        except ValueError:
            _reject("group_chat_refused")
        except Exception:
            _reject("group_chat_unavailable")

    def agent_create(self, identity, *, name, role, model_ref):
        with self._lock:
            profiles = self._profiles(identity)
            profiles.create_agent(name=name, role=role, model_ref=model_ref)
            return profiles.snapshot()

    def agent_status(self, identity, agent_id, *, status):
        with self._lock:
            profiles = self._profiles(identity)
            profiles.set_agent_status(agent_id=agent_id, status=status)
            return profiles.snapshot()

    def agent_group_create(self, identity, *, title, agent_ids):
        with self._lock:
            profiles = self._profiles(identity)
            profiles.create_group(title=title, agent_ids=agent_ids)
            return profiles.snapshot()

    def agent_conversation_create(self, identity, agent_id):
        with self._lock:
            profiles = self._profiles(identity)
            profiles.resolve_agent(agent_id)
            selected = self._workspace.create(agent_id=agent_id)
            self._current.pop(identity.session_ref, None)
            return {"schema_version": "jarvis-local-conversation-selection-v1",
                    "conversation_id": selected}

    def agent_context(self, identity):
        with self._lock:
            workspace = self._history(identity)
            if not self.agent_profiles_enabled:
                _reject("agent_profiles_disabled")
            self._selection_idle()
            selected = workspace.selected_id()
            agent_id = workspace.agent_id(selected) if selected else None
            agent = None
            if agent_id is not None:
                rows = self._profiles(identity).snapshot()["agents"]
                agent = next((row for row in rows if row["agent_id"] == agent_id), None)
                if agent is None:
                    _reject("agent_profiles_refused")
            return {"schema_version": "jarvis-agent-context-v1",
                    "conversation_id": selected, "agent": agent}

    def _agent_binding(self, identity, canonical):
        if self._workspace is None:
            return None
        selected = self._workspace.selected_id()
        if selected is None or self._workspace.identity(selected) != canonical:
            _reject("conversation_history_refused")
        agent_id = self._workspace.agent_id(selected)
        if agent_id is None:
            return None
        agent = self._profiles(identity, idle=False).resolve_agent(agent_id)
        return tuple(agent[key] for key in ("agent_id", "name", "role", "model_ref", "revision"))

    def _agent_fence(self, job):
        if self._agent_binding(job.identity, job.canonical_identity) != job.agent_binding:
            _reject("agent_profiles_refused")

    def _history(self, identity):
        self._bound(identity)
        if self._workspace is None:
            _reject("conversation_history_disabled")
        try:
            self._workspace.validate()
        except Exception:
            _reject("conversation_history_unavailable")
        return self._workspace

    def _selection_idle(self):
        if self._active is not None:
            _reject("analysis_busy")
        now = self._now()
        for job in self._tickets.values():
            self._expire(job, now)
            if job.status in {"issued", "running"}:
                _reject("analysis_busy")

    def conversation_list(self, identity, before=None):
        with self._lock:
            workspace = self._history(identity)
            try:
                return workspace.list_page(before)
            except Exception:
                _reject("conversation_history_unavailable")

    def conversation_previews(self, identity, before=None):
        from apps.jarvis_api.conversation_history import read_previews

        with self._lock:
            workspace = self._history(identity)
            try:
                page = workspace.list_page(before)
                pairs = [
                    (row["conversation_id"], workspace.identity(row["conversation_id"]).session_ref)
                    for row in page["conversations"]
                ]
            except Exception:
                _reject("conversation_history_unavailable")
            previews = read_previews(self.runtime_dir, pairs)
            workspace.validate()
            return {
                "schema_version": "jarvis-local-conversation-previews-v1",
                "previews": previews,
            }

    def conversation_create(self, identity):
        with self._lock:
            workspace = self._history(identity)
            self._selection_idle()
            try:
                selected = workspace.create()
            except Exception:
                _reject("conversation_history_unavailable")
            self._current.pop(identity.session_ref, None)
            return {"schema_version": "jarvis-local-conversation-selection-v1",
                    "conversation_id": selected}

    def conversation_select(self, identity, conversation_id):
        with self._lock:
            workspace = self._history(identity)
            self._selection_idle()
            try:
                workspace.select(conversation_id)
            except Exception:
                _reject("conversation_history_refused")
            self._current.pop(identity.session_ref, None)
            return {"schema_version": "jarvis-local-conversation-selection-v1",
                    "conversation_id": conversation_id}

    def conversation_turns(self, identity, conversation_id, before=None):
        from apps.jarvis_api.conversation_history import read_turns
        with self._lock:
            workspace = self._history(identity)
            if self._active is not None:
                _reject("analysis_busy")
            try:
                if workspace.selected_id() != conversation_id:
                    _reject("conversation_history_refused")
                canonical = workspace.identity(conversation_id)
            except Exception:
                _reject("conversation_history_refused")
            result = read_turns(self.runtime_dir, canonical, conversation_id, before)
            workspace.validate()
            return result

    def _now(self):
        try:
            now = self._clock()
            if (type(now) not in {int, float} or not isfinite(now)
                    or (self._last is not None and now < self._last)):
                _reject()
            self._last = now
            return now
        except Exception:
            _reject()

    def _bound(self, identity):
        identity = _identity(identity)
        if self._closed:
            _reject("analysis_closed")
        if (identity.session_ref in self._revoked
                or self._identities.get(identity.session_ref, identity) != identity):
            _reject("analysis_ticket_refused")
        return identity

    def _expire(self, job, now):
        if now >= job.expires:
            job.cancelled.set()
            job.status, job.phase, job.error, job.result = (
                "failed", "failed", "analysis_expired", None,
            )
            self._state_changed.notify_all()

    @staticmethod
    def _envelope(job):
        schema = {'native': ANALYSIS_SCHEMA, 'generative': ANALYSIS_GENERATIVE_SCHEMA,
                  'conversation': CONVERSATION_SCHEMA, 'dialogue': DIALOGUE_SCHEMA,
                  'dialogue_tools': DIALOGUE_TOOLS_SCHEMA}[job.mode]
        return {"schema_version": schema, "status": job.status, "ticket": job.ticket,
                "error_code": job.error, "result": dict(job.result) if job.result else None}

    def _profile_fence(self):
        profile, binding = self._generative_profile, self._profile_binding
        if profile is None or binding is None:
            _reject("generative_unavailable")
        try:
            from apps.jarvis_api.generative_profile import GenerativeProfile
            if (type(profile) is not GenerativeProfile
                    or (profile.model, profile.provider_id, profile.evidence_mode,
                        profile.timeout_seconds, profile.port_for) != binding[:5]
                    or binding[1] != "responses_plan"
                    or binding[2] not in {"live", "injected_transport"}
                    or type(binding[3]) not in {int, float} or not isfinite(binding[3])
                    or not 0 < binding[3] <= 20 or not callable(binding[4])):
                _reject("generative_unavailable")
            profile._fence(binding[5])
        except Exception:
            _reject("generative_unavailable")

    def _consent(self, consent):
        if consent is not True:
            _reject("analysis_invalid")
        self._profile_fence()

    def _conversation_fence(self):
        from apps.jarvis_api.native_conversation_profile import NativeConversationProfile
        profile = self._conversation_profile
        try:
            if (type(profile) is not NativeConversationProfile
                    or profile._snapshot() != self._conversation_binding):
                _reject('conversation_unavailable')
            profile._fence()
        except Exception:
            _reject('conversation_unavailable')

    def _conversation_consent(self, consent, *, scope="reports"):
        if consent is not True:
            _reject('analysis_invalid')
        # Never wait for the profile's inference lock while holding the service
        # lock: disconnect/expiry must still be able to cancel the active job.
        if self._active is not None:
            _reject('analysis_busy')
        self._conversation_fence()
        allowed_scopes = {scope} | ({"dialogue_tools"} if scope == "dialogue" else set())
        if self._conversation_profile.interaction_scope not in allowed_scopes:
            _reject('conversation_unavailable')
        try:
            self._conversation_profile.ensure_available()
        except Exception:
            _reject('conversation_unavailable')

    def issue_conversation_ticket(self, identity: SessionIdentity, *, consent=False):
        with self._lock:
            self._conversation_consent(consent)
            return self._issue(identity, 'conversation')

    def issue_dialogue_ticket(self, identity: SessionIdentity, *, consent=False):
        with self._lock:
            self._conversation_consent(consent, scope="dialogue")
            return self._issue(identity, self._dialogue_mode())

    def _dialogue_mode(self):
        return ("dialogue_tools" if self._conversation_profile.interaction_scope == "dialogue_tools"
                else "dialogue")

    def _lookup(self, identity, ticket):
        identity = self._bound(identity)
        if type(ticket) is not str or not TICKET_PATTERN.fullmatch(ticket):
            _reject("analysis_ticket_refused")
        job = self._tickets.get(ticket)
        if job is None or job.identity != identity:
            _reject("analysis_ticket_refused")
        if self._workspace is not None:
            workspace = self._history(identity)
            selected = workspace.selected_id()
            if selected is None or workspace.identity(selected) != job.canonical_identity:
                _reject("analysis_ticket_refused")
        self._expire(job, self._now())
        return job

    def issue_ticket(self, identity: SessionIdentity):
        return self._issue(identity, "native")

    def issue_bound_ticket(self, identity, mode, *, expected_conversation_id, consent=False):
        """Atomic selection fence; uncertain navigation must not retarget a question."""
        with self._lock:
            workspace = self._history(identity)
            if (expected_conversation_id is not None
                    and (type(expected_conversation_id) is not str or not re.fullmatch(
                        r"conversation-[a-f0-9]{32}", expected_conversation_id))):
                _reject("conversation_history_refused")
            if workspace.selected_id() != expected_conversation_id:
                _reject("conversation_history_refused")
            if mode == "native":
                return self.issue_ticket(identity)
            if mode == "generative":
                return self.issue_generative_ticket(identity, consent=consent)
            if mode == "conversation":
                return self.issue_conversation_ticket(identity, consent=consent)
            if mode == "dialogue":
                return self.issue_dialogue_ticket(identity, consent=consent)
            _reject("analysis_invalid")

    def issue_generative_ticket(self, identity: SessionIdentity, *, consent=False):
        with self._lock:
            self._consent(consent)
            return self._issue(identity, "generative")

    def _issue(self, identity, mode):
        with self._lock:
            identity, now = self._bound(identity), self._now()
            previous = self._tickets.get(self._current.get(identity.session_ref))
            if previous is not None:
                self._expire(previous, now)
                if previous.status in {"issued", "running"}:
                    _reject("analysis_busy")
            if len(self._tickets) >= MAX_TICKETS:
                if self._workspace is not None:
                    for old in list(self._tickets.values()):
                        self._expire(old, now)
                        if now >= old.expires and old.ticket != self._active:
                            self._tickets.pop(old.ticket, None)
            if len(self._tickets) >= MAX_TICKETS:
                _reject("analysis_busy")
            ticket = "web-request-" + uuid4().hex
            if ticket in self._tickets:
                _reject("analysis_busy")
            canonical = None
            if self._workspace is not None:
                workspace = self._history(identity)
                selected = workspace.selected_id() or workspace.create()
                canonical = workspace.identity(selected)
            agent_binding = self._agent_binding(identity, canonical)
            if agent_binding is not None and mode not in {"dialogue", "dialogue_tools"}:
                _reject("conversation_unavailable")
            job = _Ticket(identity, ticket, now + TICKET_SECONDS, Event(), mode,
                          canonical_identity=canonical, agent_binding=agent_binding)
            self._tickets[ticket] = job
            self._identities[identity.session_ref] = identity
            self._current[identity.session_ref] = ticket
            return self._envelope(job)

    def current_ticket(self, identity: SessionIdentity):
        with self._lock:
            identity, now = self._bound(identity), self._now()
            job = self._tickets.get(self._current.get(identity.session_ref))
            if job is None:
                return None
            self._expire(job, now)
            return job.ticket if now < job.expires else None

    def submit(self, identity: SessionIdentity, ticket, query):
        return self._submit(identity, ticket, query, "native")

    def submit_generative(self, identity: SessionIdentity, ticket, query, *, consent=False):
        with self._lock:
            self._consent(consent)
            return self._submit(identity, ticket, query, "generative")

    def submit_conversation(self, identity: SessionIdentity, ticket, query, *, consent=False):
        with self._lock:
            self._conversation_consent(consent)
            return self._submit(identity, ticket, query, 'conversation')

    def submit_dialogue(self, identity: SessionIdentity, ticket, query, *, consent=False):
        with self._lock:
            self._conversation_consent(consent, scope="dialogue")
            return self._submit(identity, ticket, query, self._dialogue_mode())

    def _submit(self, identity, ticket, query, mode):
        with self._lock:
            job = self._lookup(identity, ticket)
            if job.mode != mode:
                _reject("analysis_ticket_refused")
            _text(query, MAX_QUERY_CHARACTERS)
            if job.status != "issued":
                _reject("analysis_ticket_refused")
            if self._active is not None:
                _reject("analysis_busy")
            job.status, job.phase, self._active = "running", "queued", job.ticket
            self._state_changed.notify_all()
            envelope = self._envelope(job)
            self._worker = Thread(target=self._run, args=(job, query), daemon=True,
                                  name="jarvis-local-analysis")
            try:
                self._worker.start()
            except Exception:
                self._active = None
                job.status, job.phase, job.error = "failed", "failed", "analysis_outcome_unknown"
                self._state_changed.notify_all()
                return self._envelope(job)
            return envelope

    def get_result(self, identity: SessionIdentity, ticket):
        with self._lock:
            return self._envelope(self._lookup(identity, ticket))

    def cancel_ticket(self, identity: SessionIdentity, ticket):
        """Signal cooperative cancellation for an owned ticket without rolling back Core."""
        with self._lock:
            job = self._lookup(identity, ticket)
            if job.status in {"issued", "running"}:
                job.cancelled.set()
                if job.status == "issued":
                    job.status, job.phase, job.error = (
                        "failed", "failed", "analysis_outcome_unknown",
                    )
                self._state_changed.notify_all()
            return {
                "schema_version": "jarvis-local-cancel-v1",
                "ticket": job.ticket,
                "status": job.status,
                "cancel_signalled": True,
            }

    def wait_for_change(self, identity: SessionIdentity, ticket, last_key=None, timeout=1.5):
        """Wait boundedly for a phase or terminal status transition on an owned ticket."""
        with self._lock:
            job = self._lookup(identity, ticket)
            current_key = (job.status, job.phase)
            if last_key is not None and current_key == last_key and job.status == "running":
                self._state_changed.wait(timeout=timeout)
                job = self._lookup(identity, ticket)
            return job.phase, self._envelope(job)

    def record_voice_event(self, identity, ticket, phase, metadata):
        """Audit a voice complement of an already completed, persisted final.

        A voice job snapshots the validated final before the analysis ticket
        expires. Finishing its bounded synthesis does not renew that ticket or
        call Core again. This seam writes only fixed metadata, never audio/text.
        """
        from shared.events import InternalEventEnvelope

        with self._lock:
            try:
                self._bound(identity)
                job = self._tickets.get(ticket)
                if (job is None or job.identity != identity or self._core is None
                        or phase not in {"requested", "finished"}
                        or type(metadata) is not dict or set(metadata) != {
                            "kind", "status", "authority", "evidence_mode"}
                        or metadata["kind"] != "speech" or metadata["authority"] != "none"
                        or metadata["status"] not in {"running", "completed", "failed"}
                        or (phase == "requested" and metadata["status"] != "running")
                        or (phase == "finished" and metadata["status"] == "running")
                        or metadata["evidence_mode"] not in {"model_real", "fixture"}
                        or self._core.observability_service.agentic_adapter is not None):
                    return False
                if phase == "requested" and (job.status != "completed" or job.result is None):
                    return False
                event = InternalEventEnvelope(
                    event_id="web-voice-" + uuid4().hex, event_name="web_voice_" + phase,
                    timestamp=datetime.now(UTC).isoformat(), source_service="jarvis-web-voice",
                    payload=dict(metadata), request_id=RequestId(ticket),
                    session_id=SessionId((job.canonical_identity or identity).session_ref),
                    tags=["local_voice", "authority_none"],
                )
                repository = self._core.observability_service.repository
                repository.record_event(event)
                return event in repository.list_events(
                    limit=100, event_names=(event.event_name,), request_id=RequestId(ticket),
                    session_id=SessionId((job.canonical_identity or identity).session_ref),
                )
            except Exception:
                return False

    def revoke(self, identity: SessionIdentity):
        with self._lock:
            identity = _identity(identity)
            if self._identities.get(identity.session_ref) != identity:
                return
            self._revoked.add(identity.session_ref)
            if self._groups is not None:
                self._groups.revoke(identity)
            self._current.pop(identity.session_ref, None)
            for job in self._tickets.values():
                if job.identity == identity:
                    job.cancelled.set()
                    job.status, job.phase, job.error, job.result = (
                        "failed", "failed", "analysis_outcome_unknown", None,
                    )
            self._state_changed.notify_all()

    def close(self):
        with self._lock:
            self._closed = True
            if self._groups is not None:
                self._groups.revoke()
            for job in self._tickets.values():
                job.cancelled.set()
                job.status, job.phase, job.error, job.result = (
                    "failed", "failed", "analysis_outcome_unknown", None,
                )
            self._state_changed.notify_all()
            worker = self._worker
        if worker is not None and worker.is_alive():
            worker.join(timeout=0.2)
        if self._workspace is not None and (worker is None or not worker.is_alive()):
            self._workspace.close()

    def _run(self, job, query):
        result = None
        original_engine, composed = None, False
        original_loop, loop_composed, turns_before = None, False, None
        original_dialogue, dialogue_composed = None, False
        try:
            with self._lock:
                self._expire(job, self._now())
                if job.cancelled.is_set() or self._closed:
                    return
                job.phase = "governance_and_core"
                self._state_changed.notify_all()
            with self._lock:
                self._ensure_core()
                self._agent_fence(job)
            canonical = job.canonical_identity or job.identity
            contract = InputContract(
                RequestId(job.ticket), SessionId(canonical.session_ref), ChannelType.WEB,
                InputType.TEXT, query, datetime.now(UTC).isoformat(),
                user_id=canonical.canonical_user_ref,
                surface_id="surface://local-analysis", surface_kind="web",
                surface_session_id=canonical.session_ref, surface_capability_scope=[],
                operator_identity_ref=canonical.principal_ref,
                canonical_user_ref=canonical.canonical_user_ref,
                requested_autonomy_level="assist_only", max_autonomy_level="assist_only",
            )
            with self._lock:
                self._expire(job, self._now())
                if job.cancelled.is_set() or self._closed:
                    return
                job.phase = "governance_and_core"
                self._state_changed.notify_all()
            if job.mode == "generative":
                from synthesis_engine.engine import SynthesisEngine
                self._profile_fence()
                binding = self._profile_binding
                port = binding[4](job.cancelled)
                self._profile_fence()
                original_engine = getattr(self._core, "synthesis_engine", None)
                self._core.synthesis_engine = SynthesisEngine(
                    generative_port=port, generative_model=binding[0],
                    generative_provider_id=binding[1], generative_evidence_mode=binding[2],
                    generative_timeout_seconds=binding[3], generative_cancellation=job.cancelled,
                )
                composed = True
            elif job.mode in {'conversation', 'dialogue', 'dialogue_tools'}:
                self._conversation_fence()
                profile = self._conversation_profile
                original_loop = self._core.model_tool_loop
                original_dialogue = self._core.model_dialogue
                if original_loop is not None or original_dialogue is not None:
                    _reject('conversation_unavailable')
                turns_before = profile.application_turns_reserved
                config = profile.config_for(job.cancelled)
                if job.agent_binding is not None:
                    from shared.model_tool_loop import ToolAgentContext
                    config = replace(config, agent_context=ToolAgentContext(
                        agent_id=job.agent_binding[0], role=job.agent_binding[2],
                        constraints="Profile display name: " + job.agent_binding[1],
                        expecting="", peer_context="",
                    ))
                self._conversation_fence()
                if job.mode in {"dialogue", "dialogue_tools"}:
                    self._core.model_dialogue = config
                    dialogue_composed = True
                else:
                    self._core.model_tool_loop = config
                    loop_composed = True
            response = self._core.handle_input(contract)
            with self._lock:
                job.phase = "verifying_readback"
                self._state_changed.notify_all()
            if job.mode == "generative":
                self._profile_fence()
            elif job.mode in {'conversation', 'dialogue', 'dialogue_tools'}:
                self._conversation_fence()
            result = self._readback(response, contract, mode=job.mode)
            with self._lock:
                self._agent_fence(job)
        except Exception:
            result = None
        finally:
            if loop_composed:
                self._core.model_tool_loop = original_loop
            if dialogue_composed:
                self._core.model_dialogue = original_dialogue
            status_key = {"dialogue": "dialogue_status",
                          "dialogue_tools": "dialogue_tools_status"}.get(
                              job.mode, "conversation_status")
            if (job.mode in {'conversation', 'dialogue', 'dialogue_tools'}
                    and turns_before is not None
                    and self._conversation_profile.application_turns_reserved > turns_before
                    and (result is None or result.get(status_key) != 'completed')):
                self._conversation_profile.stop()
            if composed:
                if original_engine is None:
                    del self._core.synthesis_engine
                else:
                    self._core.synthesis_engine = original_engine
            with self._lock:
                try:
                    self._expire(job, self._now())
                    valid = not job.cancelled.is_set() and not self._closed
                except Exception:
                    valid = False
                if valid and result is not None:
                    job.status, job.phase, job.result, job.error = (
                        "completed", "completed", result, None,
                    )
                elif job.error != "analysis_expired":
                    job.status, job.phase, job.result, job.error = (
                        "failed", "failed", None, "analysis_outcome_unknown",
                    )
                self._active = None
                self._state_changed.notify_all()
                if self._closed and self._workspace is not None:
                    self._workspace.close()

    def _readback(self, response, contract, *, mode="native"):
        """Use initialized Core repository seams, never quiescent DB export."""
        if (response.request_id != contract.request_id or response.session_id != contract.session_id
                or any(getattr(response, key, None) is not None for key in (
                    "operation_result", "operation_dispatch", "adapter_grant",
                    "adapter_grant_claim", "action_confirmation_claim",
                    "action_confirmation_challenge"))):
            _reject()
        query, final = contract.content, _text(response.response_text, MAX_RESPONSE_CHARACTERS)
        intent = response.intent
        decision = response.governance_decision.decision.value
        decisions = {'allow', 'block', 'defer_for_validation'}
        if mode in {'conversation', 'dialogue', 'dialogue_tools'}:
            decisions.add('allow_with_conditions')
        if (type(intent) is not str or not _INTENT.fullmatch(intent)
                or decision not in decisions):
            _reject()
        record = response.memory_record
        if (record.record_type != "interaction_turn" or record.source_service != "memory-service"
                or record.session_id != contract.session_id or record.mission_id is not None
                or record.user_id != contract.user_id
                or record.payload.get("request_content") != query
                or record.payload.get("response_text") != final
                or record.payload.get("intent") != intent
                or record.payload.get("governance_decision") != decision
                or not _MEMORY.fullmatch(record.memory_record_id)):
            _reject()
        recorded = _stamp(record.timestamp)
        turns = self._core.memory_service.repository.fetch_recent_turns(
            contract.session_id, MAX_TICKETS + 1,
        )
        if self._workspace is None and len(turns) > MAX_TICKETS:
            _reject()
        selected = [turn for turn in turns if turn.timestamp == record.timestamp]
        if len(selected) != 1:
            _reject()
        turn = selected[0]
        if (turn.session_id != contract.session_id or turn.user_id != contract.user_id
                or turn.mission_id is not None or turn.intent != intent
                or turn.request_content != query or turn.response_text != final):
            _reject()
        repository = self._core.observability_service.repository
        rows = {}
        for filters in ({"request_id": contract.request_id},
                        {"correlation_id": contract.request_id}):
            events = repository.list_events(limit=5, event_names=_NAMES, **filters)
            if len(events) > 4:
                _reject()
            for event in events:
                if event.event_id in rows and rows[event.event_id] != event:
                    _reject()
                rows[event.event_id] = event
        if len(rows) != 4 or {row.event_name for row in rows.values()} != set(_NAMES):
            _reject()
        envelopes = {row.event_name: row for row in rows.values()}
        for event in envelopes.values():
            if (event.request_id != contract.request_id
                    or event.correlation_id != contract.request_id
                    or event.session_id != contract.session_id or event.mission_id is not None
                    or event.source_service != "orchestrator-service"
                    or type(event.payload) is not dict):
                _reject()
        timeline = [_stamp(envelopes[name].timestamp) for name in _NAMES]
        if not timeline[0] <= timeline[1] <= timeline[2] <= recorded <= timeline[3]:
            _reject()
        payloads = {name: event.payload for name, event in envelopes.items()}
        received, synthesis = payloads["input_received"], payloads["response_synthesized"]
        if (received.get("content") != query
                or received.get("canonical_user_ref") != contract.user_id
                or received.get("operator_identity_ref") != contract.operator_identity_ref
                or received.get("surface_id") != contract.surface_id
                or received.get("surface_kind") != "web"
                or received.get("surface_session_id") != contract.session_id
                or received.get("surface_capability_scope") != []
                or received.get("requested_autonomy_level") != "assist_only"
                or received.get("max_autonomy_level") != "assist_only"
                or payloads["governance_checked"].get("decision") != decision
                or synthesis.get("intent") != intent):
            _reject()
        generation = {key: synthesis.get(key) for key in (
            "generative_status", "generative_error_code", "generative_evidence_mode",
            "generative_analysis_characters")}
        status, code, evidence, count = generation.values()
        if mode in {"native", "conversation", "dialogue", "dialogue_tools"}:
            if (status != "disabled" or code is not None or evidence is not None
                    or type(count) is not int or count != 0):
                _reject()
        else:
            if type(status) is not str or status not in {"accepted", "rejected", "withheld"}:
                _reject()
            if status == "accepted":
                if (decision != "allow" or code is not None
                        or type(evidence) is not str or evidence != self._profile_binding[2]
                        or type(count) is not int or not 1 <= count <= 4000):
                    _reject()
                _generative_block(final, count)
            elif (type(code) is not str or code not in GENERATIVE_ERROR_CODES
                    or (status == "withheld" and code not in {
                        "scope_denied", "reviewed_source_invalid"})
                    or type(count) is not int or count != 0 or evidence is not None
                    or GENERATIVE_ANALYSIS_MARKER.rstrip("\n") in final):
                _reject()
        memory = payloads["memory_recorded"]
        expected = {"schema_version": "jarvis-conversation-readback-v1",
                    "record_timestamp": record.timestamp,
                    "principal_sha256": _hash(contract.user_id),
                    "request_content_sha256": _hash(query), "response_text_sha256": _hash(final)}
        if (memory.get("memory_record_id") != record.memory_record_id
                or memory.get("record_type") != "interaction_turn"
                or memory.get("conversation_readback") != expected):
            _reject()
        if self._workspace is None:
            records = repository.list_events(
                limit=MAX_TICKETS + 1, event_names=("memory_recorded",),
            )
            if (len(records) > MAX_TICKETS
                    or any(type(event.payload) is not dict for event in records)
                    or sum(event.payload.get("memory_record_id") == record.memory_record_id
                           for event in records) != 1):
                _reject()
        else:
            from apps.jarvis_api.conversation_history import unique_memory_record
            if not unique_memory_record(self.runtime_dir / "events.db", record.memory_record_id):
                _reject()
        # Exactly the correlated persisted events must also be the events the
        # native call returned. A forged response cannot borrow a different trail.
        returned = [event for event in response.events if event.event_name in _NAMES]
        if len(returned) != 4 or any(event not in returned for event in envelopes.values()):
            _reject()
        result = {"query": query, "response_text": final, "intent": intent,
                "governance_decision": decision, "memory_record_ref": record.memory_record_id,
                "timestamp": record.timestamp, "evidence_mode": "core_local",
                  "generative_status": status, "authority": "none"}
        if mode == "generative":
            result.update(generation)
        elif mode == "dialogue_tools":
            from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_metadata

            self._conversation_fence()
            profile = self._conversation_profile
            metadata = dialogue_tools_metadata(
                final, synthesis, expected_evidence=profile.evidence_mode,
                resource_ids=profile.resource_ids,
            )
            if metadata["dialogue_tools_status"] == "completed" and decision != "allow":
                _reject()
            result.update(metadata)
        elif mode == "dialogue":
            from apps.jarvis_api.dialogue_projection import dialogue_metadata

            self._conversation_fence()
            metadata = dialogue_metadata(
                final, synthesis, expected_evidence=self._conversation_profile.evidence_mode,
            )
            if metadata['dialogue_status'] == 'completed' and (
                decision != 'allow' or intent != 'general_assistance'
            ):
                _reject()
            result.update(metadata)
        elif mode == 'conversation':
            from apps.jarvis_api.conversation_projection import conversation_metadata
            self._conversation_fence()
            profile = self._conversation_profile
            metadata = conversation_metadata(
                final, synthesis, expected_evidence=profile.evidence_mode,
                resource_ids=profile.resource_ids,
            )
            if metadata['conversation_status'] == 'completed' and decision != 'allow':
                _reject()
            result.update(metadata)
        return result

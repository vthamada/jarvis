"""Single-flight local Core composition with ephemeral, server-owned tickets.

Revocation/expiry fences delivery, not a rollback of an already-running Core
commit. A failed outcome may have been persisted and is never rerun. Injected
factories are a test seam, not a promoted provider or execution capability.
"""

from __future__ import annotations

import re
import secrets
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
    ADAPTIVE_DIALOGUE_SCHEMA,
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
from shared.group_chat import LOCAL_AGENT_REF, NATIVE_AGENT_REF, STUDIO_AGENT_REF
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
    # None means legacy. An empty tuple is a host-selected open adaptive turn.
    required_reports: tuple[str, ...] | None = None
    all_reports: bool = False

    def __setattr__(self, name, value):
        if (name in {"mode", "canonical_identity", "agent_binding",
                    "required_reports", "all_reports"}
                and name in self.__dict__):
            raise AttributeError("ticket_mode_immutable")
        super().__setattr__(name, value)


class AnalysisService:
    """One active Core call globally, with bounded in-memory ticket history."""

    def __init__(self, runtime_dir: Path, *, core_factory=None, clock=time.monotonic,
                 generative_profile=None, conversation_profile=None, conversation_workspace=None,
                 enable_agent_profiles=False, adaptive_dialogue=False, local_agent_profile=None,
                 studio_agent_profile=None, adaptive_agents=False, native_agent_profile=None,
                 enable_native_accounts=False, adaptive_groups=False):
        if type(adaptive_groups) is not bool or adaptive_groups and adaptive_agents is not True:
            _reject("agent_profiles_refused")
        self._adaptive_groups = adaptive_groups
        if (type(adaptive_agents) is not bool or adaptive_agents and (
                enable_agent_profiles is not True or adaptive_dialogue is not True)):
            _reject("agent_profiles_refused")
        self._adaptive_agents = adaptive_agents
        self._native_agent_route = None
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
        # One host profile, one budget. Matching model names never establish
        # that the principal and its agents share the same authorized route.
        self._studio_dialogue = (studio_agent_profile is not None
                                 and conversation_profile is studio_agent_profile)
        self._local_agent_route = None
        self._studio_agent_route = None
        if local_agent_profile is not None:
            from apps.jarvis_api.local_conversation_profile import LocalConversationProfile

            if (not enable_agent_profiles
                    or type(local_agent_profile) is not LocalConversationProfile
                    or local_agent_profile.model_ref != LOCAL_AGENT_REF
                    or conversation_profile is None
                    or (type(conversation_profile) is LocalConversationProfile
                        and not self._studio_dialogue
                        and conversation_profile is not local_agent_profile)):
                _reject("agent_profiles_refused")
            self._local_agent_route = (local_agent_profile, local_agent_profile._snapshot())
            self._agent_profile(LOCAL_AGENT_REF)
        if conversation_profile is not None:
            from apps.jarvis_api.local_conversation_profile import LocalConversationProfile
            from apps.jarvis_api.native_conversation_profile import NativeConversationProfile
            if (type(conversation_profile) not in (NativeConversationProfile,
                                                   LocalConversationProfile)
                    or (type(conversation_profile) is NativeConversationProfile
                        and conversation_profile.model_ref != "default")
                    or (type(conversation_profile) is LocalConversationProfile
                        and (adaptive_dialogue is not True
                             or conversation_profile.model_ref != (
                                 STUDIO_AGENT_REF if self._studio_dialogue else LOCAL_AGENT_REF)
                             or enable_agent_profiles and not self._studio_dialogue
                             and local_agent_profile is None))
                    or generative_profile is not None):
                _reject('conversation_unavailable')
            self._conversation_binding = conversation_profile._snapshot()
            self._conversation_fence()
            if (local_agent_profile is not None and conversation_profile.interaction_scope
                    not in {"dialogue", "dialogue_tools"}):
                _reject("conversation_unavailable")
        if studio_agent_profile is not None:
            from apps.jarvis_api.local_conversation_profile import LocalConversationProfile
            if (not enable_agent_profiles or conversation_profile is None
                    or type(studio_agent_profile) is not LocalConversationProfile
                    or studio_agent_profile.model_ref != STUDIO_AGENT_REF
                    or conversation_profile.interaction_scope
                    not in {"dialogue", "dialogue_tools"}):
                _reject("agent_profiles_refused")
            self._studio_agent_route = (studio_agent_profile, studio_agent_profile._snapshot())
            self._agent_profile(STUDIO_AGENT_REF)
        if native_agent_profile is not None:
            from apps.jarvis_api.native_conversation_profile import NativeConversationProfile
            if (not enable_agent_profiles or conversation_profile is None
                    or type(native_agent_profile) is not NativeConversationProfile
                    or native_agent_profile.model_ref != NATIVE_AGENT_REF
                    or conversation_profile.interaction_scope not in {"dialogue", "dialogue_tools"}
                    or not native_agent_profile.separate_from(conversation_profile)):
                _reject("agent_profiles_refused")
            self._native_agent_route = (native_agent_profile, native_agent_profile._snapshot())
            self._agent_profile(NATIVE_AGENT_REF)
        if type(enable_native_accounts) is not bool:
            _reject("agent_profiles_refused")
        if enable_native_accounts:
            from apps.jarvis_api.native_conversation_profile import NativeConversationProfile
            slots = [p for p in (conversation_profile, native_agent_profile)
                     if type(p) is NativeConversationProfile]
            if (not enable_agent_profiles or not slots
                    or any(p.evidence_mode != "live" or p.interaction_scope not in
                           {"dialogue", "dialogue_tools"} for p in slots)):
                _reject("agent_profiles_refused")
        self._native_accounts = enable_native_accounts
        self._login_challenge = None
        if (type(adaptive_dialogue) is not bool or adaptive_dialogue and (
                conversation_profile is None
                or conversation_profile.interaction_scope != "dialogue_tools")):
            _reject("conversation_unavailable")
        self._adaptive_dialogue = adaptive_dialogue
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
        self._web_session = None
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

    @property
    def native_accounts_enabled(self):
        return self._native_accounts

    @property
    def adaptive_dialogue_enabled(self):
        return self._adaptive_dialogue

    @property
    def adaptive_agents_enabled(self):
        return self._adaptive_agents

    @property
    def adaptive_groups_enabled(self):
        return self._adaptive_groups

    @property
    def local_dialogue_enabled(self):
        from apps.jarvis_api.local_conversation_profile import LocalConversationProfile
        return type(self._conversation_profile) is LocalConversationProfile

    @property
    def studio_dialogue_enabled(self):
        return self._studio_dialogue

    def configured_modes(self, identity):
        """Describe the current selection, not a grant, login or budget reservation."""
        with self._lock:
            self._bound(identity)
            disabled = {"generative": False, "conversation": False, "dialogue": False}
            try:
                selected = self._history(identity).selected_id() if self.history_enabled else None
                binding = self._agent_binding(
                    identity, self._workspace.identity(selected),
                ) if selected else None
                if binding is None and self._generative_profile is not None:
                    if selected:
                        self._personal_fence(selected, "generative")
                    self._profile_fence()
                    return {**disabled, "generative": True}
                if binding is None and self._conversation_profile is None:
                    return disabled
                profile = self._turn_profile(binding[3] if binding else None)
                scope = profile.interaction_scope
                if selected and binding is None:
                    self._personal_fence(selected, "conversation" if scope == "reports" else scope)
                return {
                    "generative": False,
                    "conversation": binding is None and scope == "reports",
                    "dialogue": scope in {"dialogue", "dialogue_tools"},
                }
            except LocalWebRejected:
                # An unavailable selected agent never falls back to the personal profile.
                return disabled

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
            self._agents = AgentProfiles(
                self._ensure_core(), authorized=True,
                local_agents=self._local_agent_route is not None,
                local_only=self.local_dialogue_enabled,
                native_agent=self._native_agent_route is not None,
                studio_model=(self._agent_profile(STUDIO_AGENT_REF).model
                              if self._studio_agent_route is not None else None),
            )
        return self._agents

    def agent_profiles(self, identity, *, include_destinations=False):
        with self._lock:
            snapshot = self._profiles(identity).snapshot()
            if include_destinations is True:
                snapshot["destinations"] = [
                    self._destination_info(row["model_ref"]) for row in snapshot["models"]
                ]
            return snapshot

    def _destination_info(self, ref):
        # This is a hint for the paired operator, never an authorization or
        # subscription check. No credentials, account IDs or paths on the wire.
        kind = {"default": "codex_native", NATIVE_AGENT_REF: "codex_native",
                LOCAL_AGENT_REF: "ollama", STUDIO_AGENT_REF: "lmstudio"}[ref]
        state, remaining, test = "unavailable", None, False
        if ref == "default" and self._conversation_profile is None:
            kind = "unconfigured"
        else:
            try:
                profile = self._agent_profile(ref)
                test = profile.evidence_mode == "injected_transport"
                state, remaining = profile.agent_availability()
            except (ValueError, LocalWebRejected):
                # A changed binding must not inherit the old destination's balance.
                pass
        return {"model_ref": ref, "kind": kind, "state": state, "remaining": remaining,
                "test_transport": test}

    def _group_chat(self, identity):
        self._history(identity)
        if not self.agent_profiles_enabled:
            _reject("group_chat_disabled")
        if self._groups is None:
            from apps.jarvis_api.group_chat_service import GroupChatService
            self._groups = GroupChatService(self, self._profiles(identity))
        return self._groups

    def group_chat(self, identity, group_id, *, before=None, include_interruptions=False):
        with self._lock:
            return self._group_call(identity, "read", group_id, before=before,
                                    include_interruptions=include_interruptions)

    def group_interruptions(self, identity, group_id, *, before=None):
        with self._lock:
            return self._group_call(identity, "interruptions", group_id, before=before)

    def group_send(self, identity, group_id, **values):
        with self._lock:
            return self._group_call(identity, "start", group_id, **values)

    def group_resume_plan(self, identity, group_id, run_id):
        with self._lock:
            return self._group_call(identity, "resume_plan", group_id, run_id)

    def group_resume(self, identity, group_id, run_id, **values):
        with self._lock:
            return self._group_call(identity, "resume", group_id, run_id, **values)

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
            destination = self._agent_destination(model_ref)
            agent = profiles.create_agent(name=name, role=role, model_ref=model_ref)
            if destination is not None:
                # Separate stores: a crash between writes leaves an unbound
                # profile. It can be read/paused but never adopted by a host.
                try:
                    self._workspace.bind_agent_destination(agent["agent_id"], destination)
                except Exception:
                    _reject("agent_profiles_unavailable")
            return profiles.snapshot()

    def _agent_destination(self, model_ref):
        if type(model_ref) is str and model_ref == NATIVE_AGENT_REF:
            return NATIVE_AGENT_REF + ":" + self._agent_profile(model_ref)._account
        if type(model_ref) is str and model_ref == STUDIO_AGENT_REF:
            if self._studio_agent_route is None:
                _reject("agent_profiles_refused")
            return STUDIO_AGENT_REF + ":" + self._agent_profile(model_ref).model
        if (type(model_ref) is str and model_ref == "default"
                and not self.local_dialogue_enabled):
            return self._personal_destination()
        return None

    def _require_agent_destination(self, agent):
        destination = self._agent_destination(agent["model_ref"])
        if destination is None:
            return
        try:
            if self._workspace.agent_destination_matches(agent["agent_id"], destination):
                return
        except Exception:
            pass
        _reject("agent_destination_unavailable")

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
            self._require_agent_destination(profiles.resolve_agent(agent_id))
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
        selected, current, agent_id = self._workspace.selected_binding()
        if selected is None or current != canonical:
            _reject("conversation_history_refused")
        return self._resolve_affinity(identity, agent_id)

    def _resolve_affinity(self, identity, agent_id):
        if agent_id is None:
            return None
        agent = self._profiles(identity, idle=False).resolve_agent(agent_id)
        self._require_agent_destination(agent)
        return tuple(agent[key] for key in ("agent_id", "name", "role", "model_ref", "revision"))

    def _agent_fence(self, job):
        if self._agent_binding(job.identity, job.canonical_identity) != job.agent_binding:
            _reject("agent_profiles_refused")
        if self._workspace is not None and job.agent_binding is None:
            self._personal_fence(self._workspace.selected_id(), job.mode)

    def _personal_destination(self):
        profile = self._conversation_profile
        if profile is None:
            return None
        self._conversation_fence()
        if self.studio_dialogue_enabled:
            self._agent_profile_fence(STUDIO_AGENT_REF, profile)
            return self._agent_destination(STUDIO_AGENT_REF)
        if self.local_dialogue_enabled:
            return LOCAL_AGENT_REF
        return "codex-native:" + profile._account

    def _personal_fence(self, selected, mode):
        if mode not in {"conversation", "dialogue", "dialogue_tools", "generative"}:
            return
        try:
            if self._workspace.matches_destination(
                selected, self._personal_destination(),
                # Never adopt an unknown transcript just because a second
                # provider went offline. Legacy analysis is not a chat engine.
                allow_legacy=mode == "generative" and self._conversation_profile is None,
            ):
                return
        except Exception:
            pass
        _reject("conversation_unavailable")

    def native_account(self, identity, *, model_ref, action, consent, challenge=None):
        """Single-use confirmation scoped to this pairing and exact native profile."""
        from apps.jarvis_console.native_account import check_profile

        with self._lock:
            self._history(identity)
            if (self._native_accounts is not True or self._web_session is None
                    or type(model_ref) is not str or model_ref not in ("default", NATIVE_AGENT_REF)
                    or action not in ("status", "login") or consent is not True
                    or action == "status" and challenge is not None):
                _reject("agent_profiles_refused")
            self._selection_idle()
            profile = self._agent_consent(consent, model_ref)
            if profile.evidence_mode != "live":
                _reject("agent_profiles_refused")
            signal = self._new_cancellation(identity)
            pending, self._login_challenge = self._login_challenge, None
            if action == "login" and (
                pending is None or pending[0] != identity or pending[1] is not profile
                or self._now() >= pending[2] or type(challenge) is not str
                or not re.fullmatch("[0-9a-f]{32}", challenge)
                or not secrets.compare_digest(challenge, pending[3])
            ):
                _reject("agent_profiles_refused")
            operation = self._active = object()

        def guard():
            with self._lock:
                self._bound(identity)
                if signal.is_set() or self._active is not operation or not self._native_accounts:
                    _reject("agent_profiles_refused")
                self._agent_profile_fence(model_ref, profile)

        # Never hold the service lock during account RPC or browser interaction.
        try:
            guard()
            try:
                result = check_profile(action, profile, guard=guard)
            except Exception:
                result = "refused"
            with self._lock:
                guard()
                if type(result) is str:
                    if result == "login_required" and action == "status":
                        key = secrets.token_hex(16)
                        self._login_challenge = (identity, profile, self._now() + 120, key)
                        return {"status": result, "challenge": key}
                    if result == "authenticated":
                        return {"status": result}
                return {"status": "refused"}
        finally:
            with self._lock:
                if self._active is operation:
                    self._active = None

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
            if self._active is not None:
                _reject("analysis_busy")
            try:
                page = workspace.list_page(before)
                pairs = [
                    (row["conversation_id"], workspace.identity(row["conversation_id"]))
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
                selected = workspace.create(destination=self._personal_destination())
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

    def bind_web_session(self, identity, cancellation_factory):
        """One pairing per local launch, including sessions that only use groups."""
        with self._lock:
            identity = self._bound(identity)
            if self._web_session is not None or not callable(cancellation_factory):
                _reject("analysis_ticket_refused")
            self._web_session = identity, cancellation_factory
            self._identities[identity.session_ref] = identity

    def _new_cancellation(self, identity):
        if self._web_session is None:
            return Event()  # Standalone service without an HTTP pairing.
        owner, factory = self._web_session
        if owner != identity:
            _reject("analysis_ticket_refused")
        try:
            signal = factory(identity)
            if isinstance(signal, Event) and signal.is_set() is False:
                return signal
        except Exception:
            pass
        _reject("analysis_ticket_refused")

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
            job.status, job.error, job.result = "failed", "analysis_expired", None
            job.phase = "failed"
            self._state_changed.notify_all()

    @staticmethod
    def _envelope(job):
        schema = {'native': ANALYSIS_SCHEMA, 'generative': ANALYSIS_GENERATIVE_SCHEMA,
                  'conversation': CONVERSATION_SCHEMA, 'dialogue': DIALOGUE_SCHEMA,
                  'dialogue_tools': DIALOGUE_TOOLS_SCHEMA}[job.mode]
        if job.required_reports is not None:
            schema = ADAPTIVE_DIALOGUE_SCHEMA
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
            if (not self.local_dialogue_enabled and type(profile) is not NativeConversationProfile
                    or profile._snapshot() != self._conversation_binding):
                _reject('conversation_unavailable')
            profile._fence()
        except Exception:
            _reject('conversation_unavailable')

    def _agent_profile(self, model_ref):
        """Resolve a persisted identity, never an endpoint sent with a message."""
        if type(model_ref) is not str:
            _reject("conversation_unavailable")
        route = {LOCAL_AGENT_REF: self._local_agent_route,
                 NATIVE_AGENT_REF: self._native_agent_route,
                 STUDIO_AGENT_REF: self._studio_agent_route}.get(model_ref)
        if route is not None:
            from apps.jarvis_api.local_conversation_profile import LocalConversationProfile
            from apps.jarvis_api.native_conversation_profile import NativeConversationProfile
            expected = (NativeConversationProfile if model_ref == NATIVE_AGENT_REF
                        else LocalConversationProfile)
            profile, binding = route
            try:
                if (type(profile) is expected and profile.model_ref == model_ref
                        and profile._snapshot() == binding):
                    profile._fence()
                    return profile
            except Exception:
                pass
        elif model_ref == "default" and not self.local_dialogue_enabled:
            self._conversation_fence()
            return self._conversation_profile
        _reject("conversation_unavailable")

    def _agent_profile_fence(self, model_ref, profile):
        if self._agent_profile(model_ref) is not profile:
            _reject("conversation_unavailable")

    def _turn_profile(self, model_ref):
        if model_ref is not None:
            return self._agent_profile(model_ref)
        self._conversation_fence()
        return self._conversation_profile

    def _agent_consent(self, consent, model_ref):
        if type(model_ref) is not str:
            _reject("conversation_unavailable")
        return self._conversation_consent(consent, scope="dialogue", agent_model_ref=model_ref)

    def _conversation_consent(self, consent, *, scope="reports", agent_model_ref=None):
        if consent is not True:
            _reject('analysis_invalid')
        # Never wait for the profile's inference lock while holding the service
        # lock: disconnect/expiry must still be able to cancel the active job.
        if self._active is not None:
            _reject('analysis_busy')
        profile = self._turn_profile(agent_model_ref)
        allowed_scopes = {scope} | ({"dialogue_tools"} if scope == "dialogue" else set())
        if profile.interaction_scope not in allowed_scopes:
            _reject('conversation_unavailable')
        try:
            profile.ensure_available()
        except Exception:
            _reject('conversation_unavailable')
        return profile

    def issue_conversation_ticket(self, identity: SessionIdentity, *, consent=False):
        with self._lock:
            self._conversation_consent(consent)
            return self._issue(identity, 'conversation')

    def issue_dialogue_ticket(self, identity: SessionIdentity, *, consent=False,
                              required_reports=(), all_reports=False):
        with self._lock:
            if consent is not True:
                _reject("analysis_invalid")
            if self._active is not None:
                _reject("analysis_busy")
            binding = None
            if self.agent_profiles_enabled:
                workspace = self._history(identity)
                selected, _, agent_id = workspace.selected_binding()
                if selected:
                    binding = self._resolve_affinity(identity, agent_id)
            profile = self._conversation_consent(
                consent, scope="dialogue", agent_model_ref=binding[3] if binding else None,
            )
            # The browser can request coverage, never supply names or grant access.
            if type(all_reports) is not bool:
                _reject()
            if all_reports:
                if (not self._adaptive_dialogue or type(required_reports) is not tuple
                        or required_reports):
                    _reject("analysis_invalid")
                required_reports = profile.resource_ids
                if not required_reports:
                    _reject("conversation_unavailable")
            if (type(required_reports) is not tuple or len(required_reports) > 3
                    or any(type(key) is not str or not re.fullmatch(
                        r"[A-Za-z0-9_-]{1,64}", key,
                    ) for key in required_reports)
                    or len(set(required_reports)) != len(required_reports)
                    or required_reports and not self._adaptive_dialogue):
                _reject()
            return self._issue(identity, profile.interaction_scope, required_reports,
                               all_reports=all_reports, expected_agent=binding)

    def _lookup(self, identity, ticket):
        identity = self._bound(identity)
        if type(ticket) is not str or not TICKET_PATTERN.fullmatch(ticket):
            _reject("analysis_ticket_refused")
        job = self._tickets.get(ticket)
        if job is None or job.identity != identity:
            _reject("analysis_ticket_refused")
        if self._workspace is not None:
            try:
                selected = self._workspace.selected_identity()
            except Exception:
                _reject("conversation_history_unavailable")
            if selected is None or selected != job.canonical_identity:
                _reject("analysis_ticket_refused")
        self._expire(job, self._now())
        return job

    def issue_ticket(self, identity: SessionIdentity):
        return self._issue(identity, "native")

    def issue_bound_ticket(self, identity, mode, *, expected_conversation_id, consent=False,
                           all_reports=False):
        """Atomic selection fence; uncertain navigation must not retarget a question."""
        with self._lock:
            workspace = self._history(identity)
            if (expected_conversation_id is not None
                    and (type(expected_conversation_id) is not str or not re.fullmatch(
                        r"conversation-[a-f0-9]{32}", expected_conversation_id))):
                _reject("conversation_history_refused")
            if workspace.selected_id() != expected_conversation_id:
                _reject("conversation_history_refused")
            if all_reports is not False and mode != "dialogue":
                _reject("analysis_invalid")
            if mode == "native":
                return self.issue_ticket(identity)
            if mode == "generative":
                return self.issue_generative_ticket(identity, consent=consent)
            if mode == "conversation":
                return self.issue_conversation_ticket(identity, consent=consent)
            if mode == "dialogue":
                return self.issue_dialogue_ticket(identity, consent=consent,
                                                  all_reports=all_reports)
            _reject("analysis_invalid")

    def issue_generative_ticket(self, identity: SessionIdentity, *, consent=False):
        with self._lock:
            self._consent(consent)
            return self._issue(identity, "generative")

    def _issue(self, identity, mode, required_reports=(), *, all_reports=False,
               expected_agent=None):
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
            signal = self._new_cancellation(identity)
            canonical = None
            agent_binding = None
            if self._workspace is not None:
                # Re-read after consent; never share a snapshot across requests or effects.
                workspace = self._workspace
                try:
                    selected, canonical, agent_id = workspace.selected_binding()
                except ValueError:
                    _reject("conversation_history_unavailable")
                if selected is None:
                    created = workspace.create(destination=self._personal_destination())
                    selected, canonical, agent_id = workspace.selected_binding()
                    if selected != created:
                        _reject("conversation_history_refused")
                agent_binding = self._resolve_affinity(identity, agent_id)
            if agent_binding is not None and mode not in {"dialogue", "dialogue_tools"}:
                _reject("conversation_unavailable")
            if agent_binding != expected_agent:
                _reject("agent_profiles_refused")
            if self._workspace is not None and agent_binding is None:
                self._personal_fence(selected, mode)
            adaptive = (self._adaptive_dialogue and mode == "dialogue_tools"
                        and (agent_binding is None or self._adaptive_agents))
            if required_reports and not adaptive:
                _reject("conversation_unavailable")
            job = _Ticket(identity, ticket, now + TICKET_SECONDS, signal, mode,
                          required_reports=required_reports if adaptive else None,
                          all_reports=all_reports,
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

    def submit_dialogue(self, identity: SessionIdentity, ticket, query, *, consent=False,
                        all_reports=False):
        with self._lock:
            if consent is not True:
                _reject("analysis_invalid")
            job = self._lookup(identity, ticket)
            profile = self._conversation_consent(
                consent, scope="dialogue",
                agent_model_ref=job.agent_binding[3] if job.agent_binding else None,
            )
            return self._submit(identity, ticket, query, profile.interaction_scope,
                                all_reports=all_reports)

    def _submit(self, identity, ticket, query, mode, *, all_reports=False):
        with self._lock:
            job = self._lookup(identity, ticket)
            if job.mode != mode or job.all_reports is not all_reports:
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
            signal = job.status in {"issued", "running"}
            if signal:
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
                "cancel_signalled": signal,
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
            self._login_challenge = None
            if self._groups is not None:
                self._groups.revoke(identity)
            self._current.pop(identity.session_ref, None)
            for job in self._tickets.values():
                if job.identity == identity:
                    job.cancelled.set()
                    job.status, job.error, job.result = "failed", "analysis_outcome_unknown", None
            self._state_changed.notify_all()

    def close(self):
        with self._lock:
            self._closed = True
            self._login_challenge = None
            if self._groups is not None:
                self._groups.revoke()
            for job in self._tickets.values():
                job.cancelled.set()
                job.status, job.error, job.result = "failed", "analysis_outcome_unknown", None
            self._state_changed.notify_all()
            worker = self._worker
        if worker is not None and worker.is_alive():
            worker.join(timeout=0.2)
        if self._workspace is not None and (worker is None or not worker.is_alive()):
            self._workspace.close()

    def _run(self, job, query):
        result = None
        agent_ref = job.agent_binding[3] if job.agent_binding else None
        original_engine, composed = None, False
        original_loop, loop_composed, turns_before = None, False, None
        original_dialogue, dialogue_composed = None, False
        try:
            with self._lock:
                self._expire(job, self._now())
                if job.cancelled.is_set() or self._closed:
                    return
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
                profile = self._turn_profile(agent_ref)
                original_loop = self._core.model_tool_loop
                original_dialogue = self._core.model_dialogue
                if original_loop is not None or original_dialogue is not None:
                    _reject('conversation_unavailable')
                turns_before = profile.application_turns_reserved
                config = profile.config_for(job.cancelled)
                if job.required_reports is not None:
                    from orchestrator_service.model_dialogue import with_adaptive_turn
                    config = with_adaptive_turn(
                        config, contract, required_reports=job.required_reports,
                    )
                if job.agent_binding is not None:
                    from shared.model_tool_loop import ToolAgentContext
                    config = replace(config, agent_context=ToolAgentContext(
                        agent_id=job.agent_binding[0], role=job.agent_binding[2],
                        constraints="Profile display name: " + job.agent_binding[1],
                        expecting="", peer_context="",
                    ))
                if self._turn_profile(agent_ref) is not profile:
                    _reject("conversation_unavailable")
                if job.mode in {"dialogue", "dialogue_tools"}:
                    self._core.model_dialogue = config
                    dialogue_composed = True
                else:
                    self._core.model_tool_loop = config
                    loop_composed = True
            # Configuration may have yielded while a cancellation or expiry arrived.
            with self._lock:
                self._expire(job, self._now())
                if job.cancelled.is_set() or self._closed:
                    return
            response = self._core.handle_input(contract)
            if job.mode == "generative":
                self._profile_fence()
            elif job.mode in {'conversation', 'dialogue', 'dialogue_tools'}:
                if self._turn_profile(agent_ref) is not profile:
                    _reject("conversation_unavailable")
            with self._lock:
                job.phase = "verifying_readback"
                self._state_changed.notify_all()
            result = self._readback(
                response, contract, mode=job.mode, required_reports=job.required_reports,
                agent_model_ref=agent_ref,
            )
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
                    and profile.application_turns_reserved > turns_before
                    and (result is None or result.get(status_key) != 'completed')):
                profile.stop()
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

    def _readback(self, response, contract, *, mode="native", required_reports=None,
                  agent_model_ref=None):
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

            profile = self._turn_profile(agent_model_ref)
            if required_reports is not None:
                from apps.jarvis_api.conversation_history import adaptive_readback
                metadata = adaptive_readback(
                    self.runtime_dir / "events.db", contract, final, synthesis,
                    expected_evidence=profile.evidence_mode, resource_ids=profile.resource_ids,
                    required_reports=required_reports,
                )
            else:
                metadata = dialogue_tools_metadata(
                    final, synthesis, expected_evidence=profile.evidence_mode,
                    resource_ids=profile.resource_ids,
                )
            if (metadata["dialogue_tools_status"] in {"completed", "partial"}
                    and decision != "allow"):
                _reject()
            result.update(metadata)
        elif mode == "dialogue":
            from apps.jarvis_api.dialogue_projection import dialogue_metadata

            profile = self._turn_profile(agent_model_ref)
            metadata = dialogue_metadata(
                final, synthesis, expected_evidence=profile.evidence_mode,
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

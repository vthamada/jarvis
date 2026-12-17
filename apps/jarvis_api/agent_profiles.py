"""Bounded Web metadata over the governed, canonical collaboration repository.

Pairing is authority over one explicitly chosen local workspace, not proof of a
human identity. Profiles are data: they grant neither tools nor model access.
Only the host's approved model aliases are selectable; no endpoint or credential
can be supplied through this surface. This module does not run agent tasks.
"""

from __future__ import annotations

import re
import unicodedata
from contextlib import contextmanager
from threading import RLock
from types import MappingProxyType
from uuid import uuid4

from memory_service.collaboration import CollaborationRefused

from apps.jarvis_api.contracts import LocalWebRejected
from shared.group_chat import CHAT_MODEL_REFS, LOCAL_AGENT_REF, NATIVE_AGENT_REF, STUDIO_AGENT_REF

_OWNER = "operator://local-workspace"
_SCHEMA = "jarvis-agent-profiles-v1"
_AGENT = re.compile(r"agent-[0-9a-f]{32}\Z", re.ASCII)
_GROUP = re.compile(r"group-[0-9a-f]{32}\Z", re.ASCII)
_MAXIMUM = 32
_MODEL = {"model_ref": "default", "label": "Modelo autorizado do host"}
_CODEX = {"model_ref": "default", "label": "Codex · ChatGPT remoto"}
_LOCAL = {"model_ref": LOCAL_AGENT_REF, "label": "Qwen 4B · Ollama local"}


def _refuse():
    raise LocalWebRejected("agent_profiles_refused")


def _text(value, maximum):
    if (type(value) is not str or not 1 <= len(value) <= maximum or not value.strip()
            or any(unicodedata.category(char) in {"Cc", "Cf", "Cs", "Zl", "Zp"}
                   and char not in "\r\n\t" for char in value)):
        _refuse()
    value.encode("utf-8", errors="strict")
    return value


def _identifier(value, pattern):
    if type(value) is not str or pattern.fullmatch(value) is None:
        _refuse()
    return value


def _agent(row):
    if type(row) is not dict:
        _refuse()
    result = {
        "agent_id": _identifier(row.get("agent_id"), _AGENT),
        "name": _text(row.get("name"), 80),
        "role": _text(row.get("role"), 2000),
        "model_ref": row.get("model_ref"),
        "status": row.get("status"),
    }
    if (type(result["model_ref"]) is not str or result["model_ref"] not in CHAT_MODEL_REFS
            or type(result["status"]) is not str
            or result["status"] not in {"active", "paused"}):
        _refuse()
    return result


def _members(values):
    if type(values) not in {list, tuple} or not 2 <= len(values) <= 8:
        _refuse()
    result = tuple(_identifier(value, _AGENT) for value in values)
    if len(set(result)) != len(result):
        _refuse()
    return result


def _group(row):
    if type(row) is not dict:
        _refuse()
    return {
        "group_id": _identifier(row.get("group_id"), _GROUP),
        "title": _text(row.get("title"), 120),
        "agent_ids": list(_members(row.get("agent_ids"))),
    }


class AgentProfiles:
    """Host-owned metadata; callers retain auth, workspace and Core-flight fences.

    One service instance serializes its metadata mutations and caps. The host's
    workspace lifetime lock prevents competing processes; it must also serialize
    metadata access against any running Core invocation. No browser owner ref or
    executor binding is accepted. Returned data never exposes repository rows.
    """

    def __init__(self, core, *, authorized=False, local_agents=False, local_only=False,
                 studio_model=None, native_agent=False):
        if (authorized is not True or type(local_agents) is not bool
                or type(native_agent) is not bool
                or type(local_only) is not bool
                or local_only and not local_agents and studio_model is None):
            _refuse()
        if local_only:
            self._models = (_LOCAL,) if local_agents else ()
        else:
            self._models = ((_CODEX, _LOCAL) if local_agents else
                            (_CODEX,) if studio_model is not None or native_agent else (_MODEL,))
        if studio_model is not None:
            from apps.jarvis_api.local_conversation_profile import studio_label
            self._models += ({"model_ref": STUDIO_AGENT_REF, "label": studio_label(studio_model)},)
        if native_agent:
            self._models += ({"model_ref": NATIVE_AGENT_REF,
                              "label": "Codex · ChatGPT remoto · perfil do agente"},)
        self._lock = RLock()
        try:
            self._coordinator = core.collaboration_for(_OWNER, authorized=True)
        except Exception:
            raise LocalWebRejected("agent_profiles_unavailable") from None

    @contextmanager
    def _guard(self):
        with self._lock:
            try:
                yield
            except LocalWebRejected:
                raise
            except CollaborationRefused:
                raise LocalWebRejected("agent_profiles_refused") from None
            except Exception:
                raise LocalWebRejected("agent_profiles_unavailable") from None

    def _agents(self):
        rows = self._coordinator.list_agents()
        if type(rows) is not list or len(rows) > _MAXIMUM:
            _refuse()
        return rows

    def _groups(self):
        rows = self._coordinator.list_groups()
        if type(rows) is not list or len(rows) > _MAXIMUM:
            _refuse()
        return rows

    def snapshot(self):
        with self._guard():
            return {
                "schema_version": _SCHEMA,
                "agents": [_agent(row) for row in self._agents()],
                "groups": [_group(row) for row in self._groups()],
                "models": [dict(model) for model in self._models],
            }

    def create_agent(self, *, name, role, model_ref):
        with self._guard():
            _text(name, 80)
            _text(role, 2000)
            if type(model_ref) is not str or not any(
                    model_ref == model["model_ref"] for model in self._models):
                _refuse()
            if len(self._agents()) >= _MAXIMUM:
                _refuse()
            return _agent(self._coordinator.create_agent(
                agent_id="agent-" + uuid4().hex, name=name, role=role, model_ref=model_ref,
            ))

    def set_agent_status(self, *, agent_id, status):
        with self._guard():
            _identifier(agent_id, _AGENT)
            if type(status) is not str or status not in {"active", "paused"}:
                _refuse()
            return _agent(self._coordinator.set_agent_status(agent_id=agent_id, status=status))

    def create_group(self, *, title, agent_ids):
        with self._guard():
            _text(title, 120)
            members = _members(agent_ids)
            if len(self._groups()) >= _MAXIMUM:
                _refuse()
            return _group(self._coordinator.create_group(
                group_id="group-" + uuid4().hex, title=title, agent_ids=members,
            ))

    def resolve_agent(self, agent_id):
        """Immutable active profile plus epoch, for a host's per-turn binding."""
        with self._guard():
            _identifier(agent_id, _AGENT)
            rows = [row for row in self._agents() if row.get("agent_id") == agent_id]
            if len(rows) != 1:
                _refuse()
            result = _agent(rows[0])
            revision = rows[0].get("revision")
            if (not any(result["model_ref"] == model["model_ref"] for model in self._models)
                    or result["status"] != "active" or type(revision) is not int
                    or not 0 <= revision <= 2**63 - 1):
                _refuse()
            return MappingProxyType({**result, "revision": revision})

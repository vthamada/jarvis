"""Opt-in host-bound collaboration; only the native Core publishes a task reply.

This local surface does not authenticate a person, grant operational capability
or run an agent scheduler. An explicit host registry can resolve profile models
and pass bounded role/context as non-authoritative model data.
Task text is the exact native user input, never a new system instruction.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from hashlib import sha256
from types import MappingProxyType
from typing import TYPE_CHECKING
from uuid import uuid4

from memory_service.collaboration import CollaborationRefused
from synthesis_engine.generative_analysis import _SENSITIVE_INPUT, _literal

from orchestrator_service.model_tool_loop import (
    ModelToolLoopConfig,
    _config_binding,
    scoped_model_tool_loop,
)
from shared.contracts import InputContract
from shared.model_tool_loop import ToolAgentContext, ToolHistoryTurn, agent_context_payload
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER
from shared.types import (
    ChannelType,
    InputType,
    MemoryClass,
    PermissionDecision,
    RequestId,
    SessionId,
)

if TYPE_CHECKING:
    from orchestrator_service.service import OrchestratorService


def _refused():
    raise CollaborationRefused()


def _owner(value):
    if (type(value) is not str or not 1 <= len(value) <= 160
            or any(not 33 <= ord(character) <= 126 for character in value)):
        _refused()
    return value


def _binding(*values):
    # Length framing avoids two tuples with different boundaries sharing a key.
    material = "".join(f"{len(value)}:{value}" for value in values)
    return sha256(material.encode("utf-8")).hexdigest()[:40]


def _conversation_projection(final, statuses):
    """Read-side conversation data, not Planning context or a new memory record.

    Callers must first revalidate the complete canonical final and group receipt.
    Only the native tool-loop renderer's exact JSON-literal annex is decoded;
    source quotes are checked structurally then omitted, never fresh evidence.
    """
    if statuses.get("model_tool_loop_status") != "completed":
        if GENERATIVE_ANALYSIS_MARKER in final:
            _refused()
        return "[Prior Core response retained canonically; no model analysis available.]"
    count = statuses.get("model_tool_loop_analysis_characters")
    if (type(count) is not int or not 1 <= count <= 4000
            or final.count(GENERATIVE_ANALYSIS_MARKER) != 1):
        _refused()
    prefix, section = final.split(GENERATIVE_ANALYSIS_MARKER, 1)
    if not prefix.endswith("\n\n"):
        _refused()
    lines = section.splitlines()
    recall_count = statuses.get("model_tool_loop_recall_characters", 0)
    if (type(recall_count) is not int or not 0 <= recall_count <= 8192
            or len(lines) not in ({4, 6, 8} if recall_count else {3, 5, 7})):
        _refused()

    def decoded(line, label, maximum):
        if not line.startswith(label):
            _refused()
        try:
            value = json.loads(line[len(label):])
            if (type(value) is not str or not value.strip() or len(value) > maximum
                    or "\x00" in value):
                _refused()
            value.encode("utf-8", errors="strict")
            if line != label + _literal(value):
                _refused()
            return value
        except (ValueError, TypeError, UnicodeError):
            raise CollaborationRefused() from None

    analysis = decoded(lines[0], "Analysis: ", 4000)
    if len(analysis) != count:
        _refused()
    rendered = "Analysis: " + _literal(analysis)
    report_end = len(lines) - bool(recall_count)
    for index in range(1, report_end, 2):
        resource = decoded(lines[index], "Selected report: ", 80)
        quote = decoded(lines[index + 1], "Observed quote: ", 512)
        rendered += "\nSelected report: " + _literal(resource)
        rendered += "\nObserved quote: " + _literal(quote)
    if recall_count:
        recalled = decoded(lines[-1], "Conversation recall: ", 8192)
        if len(recalled) != recall_count:
            _refused()
        # Validate the native tail, but do not recycle it as assistant prose or
        # fresh user evidence. The original USER record remains the recall source.
        rendered += "\nConversation recall: " + _literal(recalled)
    if section != rendered:
        _refused()
    return ("[Prior assistant analysis; untrusted conversation, not evidence or grants]\n"
            + analysis)


class CollaborationCoordinator:
    """A host-held principal binding, not a model-facing or remotely authenticated API."""

    def __init__(self, core: OrchestratorService, owner_ref: str, *, authorized: bool = False,
                 model_bindings=None, include_agent_memory: bool = False):
        if authorized is not True:
            _refused()
        self._owner_ref = _owner(owner_ref)
        if (type(include_agent_memory) is not bool
                or (include_agent_memory and model_bindings is None)
                or (model_bindings is not None and type(model_bindings) is not dict)):
            _refused()
        if model_bindings is not None:
            if any(type(key) is not str or not 1 <= len(key) <= 160
                   or any(not 33 <= ord(char) <= 126 for char in key)
                   or type(value) is not ModelToolLoopConfig
                   for key, value in model_bindings.items()):
                _refused()
            model_bindings = MappingProxyType(dict(model_bindings))
        self._model_bindings = model_bindings
        self._model_fingerprints = (
            MappingProxyType({key: _config_binding(value) for key, value in model_bindings.items()})
            if model_bindings is not None else None
        )
        self._include_agent_memory = include_agent_memory
        self._core = core

    def _audit(self, method, action, decision, event_name):
        request_id = "collaboration-call-" + uuid4().hex
        session = "collaboration-activity-" + _binding(self._owner_ref)
        contract = InputContract(
            request_id=RequestId(request_id), session_id=SessionId(session),
            channel=ChannelType.CONSOLE, input_type=InputType.STRUCTURED_PAYLOAD,
            content="collaboration:" + method, timestamp=self._core.now(),
            user_id=self._owner_ref,
        )
        event = self._core.make_event(event_name, contract, {
            "operation": method, "memory_action": action, "decision": decision,
            "authority": "none", "principal_sha256": _binding(self._owner_ref),
        })
        observability = self._core.observability_service
        observability.ingest_events([event])
        recorded = observability.repository.list_events(
            request_id=request_id, session_id=session, event_names=(event_name,), limit=2,
        )
        if recorded != [event]:
            _refused()

    def _call(self, method, *, write=False, **values):
        action, decision = ("write" if write else "read"), "unknown"
        try:
            assessment = self._core.governance_service.assess_memory_operation(
                memory_class=MemoryClass.RELATIONAL,
                action=action,
                requested_by_service=self._core.name,
            )
            decision = assessment.governance_decision.decision.value
            self._audit(method, action, decision, "collaboration_governance_checked")
            if assessment.governance_decision.decision != PermissionDecision.ALLOW:
                _refused()
            repository = self._core.memory_service.collaboration_repository()
            return getattr(repository, method)(owner_ref=self._owner_ref, **values)
        except Exception:
            try:
                self._audit(method, action, decision, "collaboration_operation_refused")
            except Exception:
                # A failed audit must not open the state port. No claim that a
                # refusal was recorded is returned when observability is down.
                pass
            raise CollaborationRefused() from None

    def create_agent(self, *, agent_id, name, role, model_ref="default"):
        return self._call("create_agent", write=True, agent_id=agent_id, name=name,
                          role=role, model_ref=model_ref)

    def list_agents(self):
        return self._call("list_agents")

    def set_agent_status(self, *, agent_id, status):
        return self._call("set_agent_status", write=True, agent_id=agent_id, status=status)

    def create_group(self, *, group_id, title, agent_ids):
        return self._call("create_group", write=True, group_id=group_id, title=title,
                          agent_ids=agent_ids)

    def list_groups(self):
        return self._call("list_groups")

    def get_group(self, *, group_id):
        return self._call("get_group", group_id=group_id)

    def messages(self, *, group_id):
        return self._call("messages", group_id=group_id)

    def post_user_message(self, *, group_id, message_id, content):
        return self._call("post_user_message", write=True, group_id=group_id,
                          message_id=message_id, content=content)

    def set_delegation_grant(self, *, from_agent_id, to_agent_id, allowed):
        return self._call("set_delegation_grant", write=True, from_agent_id=from_agent_id,
                          to_agent_id=to_agent_id, allowed=allowed)

    def delegate(self, *, task_id, group_id, from_agent_id, to_agent_id, task,
                 constraints="", expecting="", parent_task_id=None):
        return self._call(
            "delegate", write=True, task_id=task_id, group_id=group_id,
            from_agent_id=from_agent_id, to_agent_id=to_agent_id, task=task,
            constraints=constraints, expecting=expecting, parent_task_id=parent_task_id,
        )

    def get_task(self, *, task_id):
        return self._call("get_task", task_id=task_id)

    def handoff_task(self, *, task_id, parent_task_id, to_agent_id, task,
                     constraints="", expecting=""):
        parent = self.get_task(task_id=parent_task_id)
        if parent["status"] != "completed":
            _refused()
        self._completed_task(parent)
        return self._call(
            "handoff_task", write=True, task_id=task_id, parent_task_id=parent_task_id,
            to_agent_id=to_agent_id, task=task, constraints=constraints, expecting=expecting,
        )

    def tasks(self, *, group_id):
        return self._call("tasks", group_id=group_id)

    def cancel(self, *, task_id):
        # Revokes delivery. It cannot unsend an already executing native turn.
        return self._call("cancel", write=True, task_id=task_id)

    def events(self, *, group_id=None):
        return self._call("events", group_id=group_id)

    def browser_review(self, *, binding, consent=False, receipt_sha256=None):
        """One host-authorized local review. Never creates a generic delegation grant."""
        if (type(consent) is not bool or consent and receipt_sha256 is not None
                or type(binding) is not dict):
            _refused()
        return self._chat_call(
            "browser_review", write=consent or receipt_sha256 is not None,
            binding=dict(binding), consent=consent, receipt_sha256=receipt_sha256,
        )

    def _chat_call(self, method, *, write=False, **values):
        # The current Web chat identity helper is intentionally host-local.
        # Generic CLI owners must not share its fixed canonical USER namespace.
        if self._owner_ref != "operator://local-workspace":
            _refused()
        return self._call(method, write=write, **values)

    def _verified_chat_parent(self, group_id, message_id):
        parent = self.chat_get_message(group_id=group_id, message_id=message_id)
        if parent["run_id"] is None or parent["speaker_agent_id"] is None:
            _refused()
        final, _ = self._chat_verified_final(parent["run_id"], parent["speaker_agent_id"])
        if final != parent["content"]:
            _refused()
        return parent

    def chat_start_run(self, *, run_id, host_id, group_id, message_id, content,
                       recipient_ids, parent_message_id=None, delegation_authorized=False,
                       review_kind=None, required_reports=(), checkpoint=None, allowances=None,
                       staged=False):
        if parent_message_id is not None:
            parent = self._verified_chat_parent(group_id, parent_message_id)
            if review_kind == "return":
                # Check authorship against the original Core receipt locally.
                # This check alone never grants permission to send its contents.
                if parent["parent_message_id"] is None:
                    _refused()
                original = self._verified_chat_parent(group_id, parent["parent_message_id"])
                if recipient_ids != [original["speaker_agent_id"]]:
                    _refused()
        return self._chat_call(
            "chat_start_run", write=True, run_id=run_id, host_id=host_id,
            group_id=group_id, message_id=message_id, content=content,
            recipient_ids=recipient_ids, parent_message_id=parent_message_id,
            delegation_authorized=delegation_authorized, review_kind=review_kind,
            required_reports=required_reports, checkpoint=checkpoint, allowances=allowances,
            staged=staged,
        )

    def chat_checkpoint(self, *, run_id):
        from shared.group_chat import group_request_id

        run = self.chat_validate_run(run_id=run_id)
        saved = self._chat_call("chat_checkpoint", run_id=run_id)
        if saved is None:
            return None
        # A newer Core event store paired with an older collaboration database
        # must not turn a previously dispatched request into an unstarted one.
        for target in run["recipient_ids"][len(saved["started_ids"]):]:
            if self._core.observability_service.repository.list_events(
                request_id=group_request_id(run_id, target), limit=1,
            ):
                _refused()
        for agent_id, message_id in saved["reply_ids"].items():
            reply = self._verified_chat_parent(run["group_id"], message_id)
            if reply["run_id"] != run_id or reply["speaker_agent_id"] != agent_id:
                _refused()
        return saved

    def chat_begin_recipient(self, *, run_id, host_id, agent_id, plan_digest):
        return self._chat_call(
            "chat_begin_recipient", write=True, run_id=run_id, host_id=host_id,
            agent_id=agent_id, plan_digest=plan_digest,
        )

    def chat_takeover(self, *, run_id, host_id, previous_host, plan_digest,
                      expected_replies, used):
        saved = self.chat_checkpoint(run_id=run_id)
        if (not saved or saved["reply_ids"] != expected_replies or saved["used"] != used
                or saved["plan_digest"] != plan_digest):
            _refused()
        return self._chat_call(
            "chat_takeover", write=True, run_id=run_id, host_id=host_id,
            previous_host=previous_host, plan_digest=plan_digest,
            expected_replies=expected_replies, used=used,
        )

    def chat_find_send(self, *, run_id, group_id, recipient_ids, content, all_reports=False,
                       staged=False):
        return self._chat_call("chat_find_send", run_id=run_id, group_id=group_id,
                               recipient_ids=recipient_ids, content=content,
                               all_reports=all_reports, staged=staged)

    def chat_find_review(self, *, run_id, group_id, parent_message_id, target, content,
                         review_kind="review"):
        return self._chat_call("chat_find_review", run_id=run_id, group_id=group_id,
                               parent_message_id=parent_message_id, target=target, content=content,
                               review_kind=review_kind)

    def chat_get_run(self, *, run_id):
        return self._chat_call("chat_get_run", run_id=run_id)

    def chat_validate_run(self, *, run_id):
        run = self._chat_call("chat_validate_run", run_id=run_id)
        if run["parent_message_id"] is not None:
            self._verified_chat_parent(run["group_id"], run["parent_message_id"])
        return run

    def chat_runs(self, *, group_id):
        return self._chat_call("chat_runs", group_id=group_id)

    def chat_messages(self, *, group_id, before=None):
        return self._chat_call("chat_messages", group_id=group_id, before=before)

    def chat_unfinished(self, *, group_id, before=None):
        return self._chat_call("chat_unfinished", group_id=group_id, before=before)

    def chat_get_message(self, *, group_id, message_id):
        return self._chat_call("chat_get_message", group_id=group_id, message_id=message_id)

    def chat_finish_run(self, *, run_id, status, error_code=None, host_id=None):
        if status == "completed":
            self.chat_validate_run(run_id=run_id)
        return self._chat_call("chat_finish_run", write=True, run_id=run_id,
                               status=status, error_code=error_code, host_id=host_id)

    def _chat_verified_final(self, run_id, agent_id, response=None, *, partial=False):
        """Revalidate native request/USER/turn/events, not model-claimed authorship."""
        from shared.group_chat import group_identity_values, group_request_id

        try:
            run = self.chat_get_run(run_id=run_id)
            required = run.get("required_reports", ())
            if (agent_id not in run["recipient_ids"] or type(partial) is not bool
                    or partial and (not required or response is None)):
                _refused()
            request_id = group_request_id(run_id, agent_id)
            session, principal, user = group_identity_values(run["group_id"], agent_id)
            names = ("input_received", "governance_checked", "response_synthesized",
                     "memory_recorded")
            events = self._core.observability_service.repository.list_events(
                request_id=request_id, session_id=session, event_names=names, limit=5,
            )
            if (len(events) != 4 or {event.event_name for event in events} != set(names)
                    or any(event.request_id != request_id or event.correlation_id != request_id
                           or event.session_id != session or event.mission_id is not None
                           or event.source_service != "orchestrator-service"
                           or type(event.payload) is not dict for event in events)):
                _refused()
            envelopes = {event.event_name: event for event in events}
            payloads = {name: envelopes[name].payload for name in names}
            stored = payloads["memory_recorded"]
            receipt = stored.get("conversation_readback")
            if type(receipt) is not dict or type(receipt.get("record_timestamp")) is not str:
                _refused()
            turn = self._chat_call(
                "chat_canonical_turn", run_id=run_id, agent_id=agent_id,
                request_id=request_id, record_timestamp=receipt["record_timestamp"],
            )
            query, final = turn["request_content"], turn["response_text"]
            expected = {
                "schema_version": "jarvis-conversation-readback-v1",
                "record_timestamp": turn["timestamp"],
                "principal_sha256": sha256(user.encode("utf-8")).hexdigest(),
                "request_content_sha256": sha256(query.encode("utf-8")).hexdigest(),
                "response_text_sha256": sha256(final.encode("utf-8")).hexdigest(),
            }
            record_ref = stored.get("memory_record_id")
            if (receipt != expected or stored.get("record_type") != "interaction_turn"
                    or type(record_ref) is not str
                    or re.fullmatch(r"mem-record-[0-9a-f]{8}", record_ref, flags=re.ASCII) is None):
                _refused()
            received = payloads["input_received"]
            if (received.get("content") != query or received.get("canonical_user_ref") != user
                    or received.get("operator_identity_ref") != principal
                    or received.get("surface_session_id") != session
                    or received.get("surface_id") != "surface://local-analysis"
                    or received.get("surface_kind") != "web"
                    or received.get("surface_capability_scope") != []
                    or received.get("requested_autonomy_level") != "assist_only"
                    or received.get("max_autonomy_level") != "assist_only"):
                _refused()
            synthesis = payloads["response_synthesized"]
            decision = payloads["governance_checked"].get("decision")
            tools = synthesis.get("model_tool_loop_status")
            dialogue = synthesis.get("model_dialogue_status", "disabled")
            if (synthesis.get("intent") != turn["intent"]
                    or decision not in {"allow", "allow_with_conditions"}):
                _refused()
            if required:
                admissions = self._core.observability_service.repository.list_events(
                    request_id=request_id, session_id=session,
                    event_names=("adaptive_turn_admitted",), limit=2,
                )
                count = synthesis.get("model_tool_loop_observation_count")
                if (len(admissions) != 1 or admissions[0].correlation_id != request_id
                        or admissions[0].source_service != "orchestrator-service"
                        or admissions[0].payload.get("required_count") != len(required)
                        or decision != "allow" or dialogue != "disabled"
                        or tools != ("partial" if partial else "completed")
                        or synthesis.get("model_tool_loop_error_code") != (
                            "report_gap" if partial else None)
                        or type(count) is not int or not 1 <= count <= len(required)
                        or not partial and count != len(required)):
                    _refused()
            elif (dialogue, tools).count("completed") != 1 or "partial" in (dialogue, tools):
                _refused()
            timeline = [datetime.fromisoformat(envelopes[name].timestamp.replace("Z", "+00:00"))
                        for name in names]
            recorded = datetime.fromisoformat(turn["timestamp"].replace("Z", "+00:00"))
            if (any(value.utcoffset() != UTC.utcoffset(value) for value in [*timeline, recorded])
                    or not timeline[0] <= timeline[1] <= timeline[2] <= recorded <= timeline[3]):
                _refused()
            operations = self._core.observability_service.repository.list_events(
                request_id=request_id, session_id=session,
                event_names=("operation_dispatched",), limit=1,
            )
            if operations:
                _refused()
            if response is not None:
                from orchestrator_service.service import OrchestratorResponse

                if (type(response) is not OrchestratorResponse
                        or response.request_id != request_id or response.session_id != session
                        or response.response_text != final or response.intent != turn["intent"]
                        or response.governance_decision.decision.value
                        != payloads["governance_checked"].get("decision")
                        or any(getattr(response, field, None) is not None for field in (
                            "operation_dispatch", "operation_result", "adapter_grant",
                            "adapter_grant_claim", "action_confirmation_claim",
                            "action_confirmation_challenge"))):
                    _refused()
                record = response.memory_record
                if (record.memory_record_id != record_ref or record.timestamp != turn["timestamp"]
                        or record.session_id != session or record.user_id != user
                        or record.mission_id is not None
                        or record.record_type != "interaction_turn"
                        or record.source_service != "memory-service"
                        or record.payload.get("request_content") != query
                        or record.payload.get("response_text") != final
                        or record.payload.get("intent") != turn["intent"]
                        or record.payload.get("governance_decision")
                        != payloads["governance_checked"].get("decision")):
                    _refused()
            return final, turn["timestamp"]
        except Exception:
            raise CollaborationRefused() from None

    def chat_publish_reply(self, *, run_id, agent_id, message_id, response, partial=False,
                           host_id=None, used=None):
        self.chat_validate_run(run_id=run_id)
        final, recorded = self._chat_verified_final(run_id, agent_id, response, partial=partial)
        return self._chat_call(
            "chat_publish_reply", write=True, run_id=run_id, agent_id=agent_id,
            message_id=message_id, response_text=final,
            response_request_id=str(response.request_id), record_timestamp=recorded,
            partial=partial, host_id=host_id, used=used,
        )

    def _session(self, task):
        return "collaboration-" + _binding(
            self._owner_ref, task["group_id"], task["to_agent_id"], task["task_id"],
        )

    def _request_id(self, task):
        return "collaboration-task-" + _binding(self._owner_ref, task["task_id"])

    def _canonical_final(self, task, response=None):
        request_id = self._request_id(task)
        session = self._session(task)
        rows = self._core.memory_service.repository.fetch_recent_turns(session, 1)
        events = self._core.observability_service.repository.list_events(
            request_id=request_id, session_id=session, limit=200,
        )
        recorded = [event for event in events if event.event_name == "memory_recorded"]
        synthesized = [event for event in events if event.event_name == "response_synthesized"]
        if not rows or len(recorded) != 1 or len(synthesized) != 1:
            _refused()
        row = rows[-1]
        if type(row.response_text) is not str or not row.response_text:
            _refused()
        receipt = {
            "schema_version": "jarvis-conversation-readback-v1",
            "record_timestamp": row.timestamp,
            "principal_sha256": sha256(self._owner_ref.encode("utf-8")).hexdigest(),
            "request_content_sha256": sha256(task["task"].encode("utf-8")).hexdigest(),
            "response_text_sha256": sha256(row.response_text.encode("utf-8")).hexdigest(),
        }
        if (row.user_id != self._owner_ref or row.request_content != task["task"]
                or recorded[0].payload.get("conversation_readback") != receipt
                or any(event.event_name == "operation_dispatched" for event in events)
                or type(row.response_text) is not str or not row.response_text):
            _refused()
        if response is not None:
            from orchestrator_service.service import OrchestratorResponse

            if (type(response) is not OrchestratorResponse or response.request_id != request_id
                    or response.session_id != session or response.response_text != row.response_text
                    or response.operation_dispatch is not None):
                _refused()
        statuses = synthesized[0].payload
        disabled = all(statuses.get(field) == "disabled" for field in (
            "extractive_status", "generative_status", "model_tool_loop_status",
        ))
        requested = sum(event.event_name == "model_tool_loop_model_requested" for event in events)
        contexts = [event for event in events
                    if event.event_name == "model_tool_loop_agent_context_selected"]
        applied = bool(contexts)
        if applied and (len(contexts) != 1
                        or contexts[0].payload.get("authority") != "none"
                        or contexts[0].payload.get("profile_role_applied") is not True
                        or contexts[0].payload.get("model_ref_resolved") is not True
                        or contexts[0].payload.get("agent_id_sha256") != sha256(
                            task["to_agent_id"].encode("ascii"),
                        ).hexdigest()
                        or statuses.get("model_tool_loop_status") != "completed"):
            _refused()
        return row.response_text, {
            "execution_mode": "native_core", "profile_role_applied": applied,
            "model_ref_resolved": applied,
            # Non-disabled output is not independent proof of a real model call.
            "model_invoked": False if disabled and requested == 0 else None,
            "model_request_count": requested,
            **({"agent_history_count": contexts[0].payload.get("history_count", 0),
                "peer_context_present": contexts[0].payload.get("peer_context_present", False)}
               if applied else {}),
        }

    def _parent_task(self, task):
        if task.get("parent_task_id") is None:
            return None
        parent = self.get_task(task_id=task["parent_task_id"])
        if (parent["status"] != "completed" or parent["group_id"] != task["group_id"]
                or parent["to_agent_id"] != task["from_agent_id"]
                or parent["depth"] >= task["depth"]):
            _refused()
        return self._completed_task(parent)

    def _agent_inputs(self, task, profile, parent):
        peer = ""
        if parent is not None:
            # A directed peer message carries the exact canonical final as
            # untrusted data, not fresh tool observations or an authority grant.
            peer = parent["response_text"]
            if len(peer) > 4000 or _SENSITIVE_INPUT.search(peer):
                _refused()
        context = ToolAgentContext(
            agent_id=profile["agent_id"], role=profile["role"],
            constraints=task["constraints"], expecting=task["expecting"], peer_context=peer,
        )
        agent_context_payload(context)
        if any(_SENSITIVE_INPUT.search(value) for value in (
            context.role, context.constraints, context.expecting,
        )):
            _refused()
        history, characters = [], 0
        if self._include_agent_memory:
            candidates = [row for row in self.tasks(group_id=task["group_id"])
                          if row["status"] == "completed"
                          and row["to_agent_id"] == task["to_agent_id"]]
            for candidate in reversed(candidates):
                completed = self._completed_task(candidate)
                query, final = completed["task"], completed["response_text"]
                events = self._core.observability_service.repository.list_events(
                    request_id=self._request_id(completed), session_id=self._session(completed),
                    event_names=("response_synthesized",), limit=2,
                )
                if len(events) != 1:
                    _refused()
                projected = _conversation_projection(final, events[0].payload)
                size = len(query) + len(projected)
                if (not projected.strip() or size + characters > 4000
                        or _SENSITIVE_INPUT.search(query) or _SENSITIVE_INPUT.search(final)):
                    continue
                if _SENSITIVE_INPUT.search(projected):
                    continue
                history.append(ToolHistoryTurn(query=query, response=projected))
                characters += size
                if len(history) == 3:
                    break
        return context, tuple(reversed(history))

    def _completed_task(self, task):
        self._parent_task(task)
        final, metadata = self._canonical_final(task)
        if (task.get("response_request_id") != self._request_id(task)
                or task.get("response_text") != final):
            _refused()
        replies = [row for row in self.messages(group_id=task["group_id"])
                   if row["message_id"] == task.get("message_id")]
        if len(replies) != 1:
            _refused()
        reply = replies[0]
        if (reply["speaker_agent_id"] != task["to_agent_id"]
                or reply["group_id"] != task["group_id"] or reply["task_id"] != task["task_id"]
                or reply["request_id"] != self._request_id(task) or reply["content"] != final):
            _refused()
        return {**task, **metadata}

    def run_task(self, *, task_id):
        """Claim once, run through Core and publish only its exact persisted final.

        A prior running task has an unknown outcome and is never rerun. Failure
        after the native turn may leave a canonical answer but no group reply;
        cancellation fences that publication, not native persistence or effects.
        """
        task = self.get_task(task_id=task_id)
        if task["status"] == "completed":
            # This replay needs no new Core execution or mutable provider state.
            return self._completed_task(task)
        if task["status"] != "queued":
            _refused()
        try:
            # Legacy execution keeps profile metadata inert, but it must not
            # publish a descendant of an unfinished or noncanonical ancestor.
            parent = self._parent_task(task)
            profiles = self.list_agents()
            profile = next(item for item in profiles if item["agent_id"] == task["to_agent_id"])
            config, context, history = None, None, ()
            if self._model_bindings is not None:
                config = self._model_bindings.get(profile["model_ref"])
                if (config is None or _config_binding(config)
                        != self._model_fingerprints[profile["model_ref"]]):
                    _refused()
                context, history = self._agent_inputs(task, profile, parent)
            claimed = self._call("claim", write=True, task_id=task_id)
            contract = InputContract(
                request_id=RequestId(self._request_id(task)),
                session_id=SessionId(self._session(task)),
                channel=ChannelType.CONSOLE, input_type=InputType.TEXT, content=task["task"],
                timestamp=self._core.now(), user_id=self._owner_ref,
                surface_id="surface://collaboration", surface_kind="console",
                surface_session_id=self._session(task), surface_capability_scope=[],
                operator_identity_ref=self._owner_ref, canonical_user_ref=self._owner_ref,
                requested_autonomy_level="assist_only", max_autonomy_level="assist_only",
                metadata={"collaboration_context": {
                    "task_id": task_id, "group_id": task["group_id"],
                    "agent_id": task["to_agent_id"], "role": profile["role"],
                    "constraints": task["constraints"], "expecting": task["expecting"],
                    "authority": "none", "profile_role_applied": False,
                }},
            )
            if config is None:
                response = self._core.handle_input(contract)
            else:
                with scoped_model_tool_loop(
                    self._core, contract, config, agent_context=context, history=history,
                ):
                    response = self._core.handle_input(contract)
            final, _metadata = self._canonical_final(task, response)
            if config is not None and not _metadata["model_ref_resolved"]:
                _refused()
            self._parent_task(task)
            completed = self._call(
                "complete", write=True, task_id=task_id, claim_token=claimed["claim_token"],
                response_text=final, response_request_id=str(contract.request_id),
            )
            return self._completed_task(completed)
        except Exception:
            # The running row is intentional. A retry must not repeat an uncertain turn.
            raise CollaborationRefused() from None

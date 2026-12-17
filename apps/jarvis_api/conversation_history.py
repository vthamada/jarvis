"""Bounded read-only views of the existing canonical turn/event stores.

No transcript cache, backfill, ticket revival or model call. The caller supplies
one host-workspace identity and excludes in-flight Core writes. Fingerprints
establish correspondence, not authentication or cryptographic provenance.
"""

import json
import re
import sqlite3
import time
from contextlib import ExitStack, closing

from apps.jarvis_api.contracts import ADAPTIVE_DIALOGUE_SCHEMA, TICKET_PATTERN, LocalWebRejected
from apps.jarvis_console.conversation_export import (
    _digest,
    _generative,
    _payload,
    _stamp,
    _text,
)

_NAMES = ("input_received", "governance_checked", "response_synthesized", "memory_recorded")
_ADMITTED = "adaptive_turn_admitted"
_POLICY = "model_tool_loop_governance_checked"
_GRANT = "model_tool_loop_tool_authorized"
_OBSERVED = "model_tool_loop_tool_observed"
_MEMORY = re.compile(r"mem-record-[a-f0-9]{8}\Z")
_INTENT = re.compile(r"[a-z][a-z_]{0,63}\Z")
_RECORD_ID = "CASE WHEN json_valid(payload) THEN json_extract(payload, '$.memory_record_id') END"


def _open(path, stack, deadline):
    connection = stack.enter_context(closing(sqlite3.connect(
        path.as_uri() + "?mode=ro", uri=True, timeout=2,
    )))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only=ON")
    connection.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
    connection.execute("BEGIN")
    return connection


def unique_memory_record(path, record_ref):
    with ExitStack() as stack:
        events = _open(path, stack, time.monotonic() + 5)
        return events.execute(
            "SELECT count(*) FROM internal_events WHERE event_name='memory_recorded' AND "
            + _RECORD_ID + " = ?", (record_ref,),
        ).fetchone()[0] == 1


def _read_authorizations(events, request, session, required_reports):
    """One host admission; each observed digest must follow its policy and grant."""
    rows = events.execute(
        "SELECT event_name,request_id,correlation_id,session_id,mission_id,source_service,"
        "CASE WHEN length(CAST(payload AS BLOB))<=8192 THEN payload END AS payload "
        "FROM internal_events WHERE (request_id=? OR correlation_id=?) "
        "AND event_name IN (?,?,?,?) ORDER BY rowid LIMIT 11",
        (request, request, _ADMITTED, _POLICY, _GRANT, _OBSERVED),
    ).fetchall()
    if not 1 <= len(rows) <= 10 or rows[0]["event_name"] != _ADMITTED:
        raise ValueError()
    for row in rows:
        if (row["request_id"] != request or row["correlation_id"] != request
                or row["mission_id"] is not None or row["session_id"] != session
                or row["source_service"] != "orchestrator-service"):
            raise ValueError()
    admission = _payload(rows[0]["payload"])
    required = admission.get("required_count")
    if (type(required) is not int or not 0 <= required <= 3
            or required_reports is not None and required != len(required_reports)
            or admission != {"scope": "host_readonly", "authority": "none",
                             "required_count": required, "handoffs": []}):
        raise ValueError()
    policy, granted, observed = {}, set(), set()
    for row in rows[1:]:
        name, data = row["event_name"], _payload(row["payload"])
        key = data.get("call_fingerprint" if name == _POLICY else "fingerprint")
        if type(key) is not str or not re.fullmatch("[0-9a-f]{64}", key):
            raise ValueError()
        if name == _POLICY:
            if (key in policy or data.get("tool") != "read_local_report"
                    or data.get("authority") != "core_policy"):
                raise ValueError()
            policy[key] = data
        elif name == _GRANT:
            if key in granted or policy[key]["decision"] != "allow":
                raise ValueError()
            granted.add(key)
        elif name == _OBSERVED:
            if key not in granted or not re.fullmatch("[0-9a-f]{64}", data["text_sha256"]):
                raise ValueError()
            granted.remove(key)
            resource = policy[key]["resource_id_sha256"]
            if resource in observed or not re.fullmatch("[0-9a-f]{64}", resource):
                raise ValueError()
            observed.add(resource)
        else:
            raise ValueError()
    return required, observed


def _adaptive_metadata(events, request, session, final, synthesis, *, required_reports=None,
                       expected_evidence=None, resource_ids=None, group_reports=None):
    from apps.jarvis_api.conversation_projection import _canonical_sections
    from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_metadata

    contract = group_reports if group_reports is not None else required_reports
    required, observed = _read_authorizations(events, request, session, contract)
    status = synthesis["model_tool_loop_status"]
    # A room can mandate the whole original roster, never a fresh profile on reopen.
    if group_reports and (status not in {"completed", "partial"} or not observed
                          or not observed <= {_digest(key) for key in group_reports}):
        raise ValueError()
    cited = set()
    if status in {"completed", "partial"}:
        _, _, cited = _canonical_sections(final, partial=status == "partial")
        if (len(observed) != synthesis["model_tool_loop_observation_count"]
                or not {_digest(key) for key in cited}.issubset(observed)
                or status == "completed" and (
                    len(cited) < required or not set(contract or ()).issubset(cited))):
            raise ValueError()
    if synthesis.get("model_dialogue_status") == "completed" and (required or observed):
        raise ValueError()
    if required_reports is None:
        # Historical projection never opens files or derives new permissions.
        expected_evidence = (synthesis.get("model_tool_loop_evidence_mode")
                             or synthesis.get("model_dialogue_evidence_mode") or "live")
        resource_ids = cited or {"archived"}
    return dialogue_tools_metadata(final, synthesis, expected_evidence=expected_evidence,
                                   resource_ids=resource_ids, adaptive=True)


def adaptive_readback(path, contract, final, synthesis, **options):
    with ExitStack() as stack:
        events = _open(path, stack, time.monotonic() + 5)
        return _adaptive_metadata(events, contract.request_id, contract.session_id,
                                  final, synthesis, **options)


def _entry(memory, events, row, identity, *, group_reports=None):
    query, final = _text(row["request_content"], 4000), _text(row["response_text"], 131072)
    if row["user_id"] != identity.canonical_user_ref or row["mission_id"] is not None:
        raise ValueError()
    matching = events.execute(
        "SELECT request_id FROM internal_events WHERE session_id=? AND "
        "event_name='memory_recorded' AND CASE WHEN json_valid(payload) THEN "
        "json_extract(payload, '$.conversation_readback.record_timestamp') END = ? LIMIT 2",
        (identity.session_ref, row["timestamp"]),
    ).fetchall()
    if len(matching) != 1 or not TICKET_PATTERN.fullmatch(matching[0]["request_id"] or ""):
        raise ValueError()
    request = matching[0]["request_id"]
    records = events.execute(
        "SELECT event_name,timestamp,source_service,request_id,correlation_id,session_id,"
        "mission_id,CASE WHEN length(CAST(payload AS BLOB))<=1048576 THEN payload END AS payload "
        "FROM internal_events WHERE (request_id=? OR correlation_id=?) "
        "AND event_name IN (?,?,?,?,?) LIMIT 6", (request, request, *_NAMES, _ADMITTED),
    ).fetchall()
    names = {r["event_name"] for r in records}
    adaptive = _ADMITTED in names
    if len(records) != len(names) or names - {_ADMITTED} != set(_NAMES):
        raise ValueError()
    if any(r["request_id"] != request or r["correlation_id"] != request
           or r["session_id"] != identity.session_ref or r["mission_id"] is not None
           or r["source_service"] != "orchestrator-service" for r in records):
        raise ValueError()
    envelopes = {r["event_name"]: r for r in records}
    payloads = {name: _payload(envelopes[name]["payload"]) for name in _NAMES}
    stored, received, synthesis = (payloads[name] for name in
                                   ("memory_recorded", "input_received", "response_synthesized"))
    expected = {"schema_version": "jarvis-conversation-readback-v1",
                "record_timestamp": row["timestamp"],
                "principal_sha256": _digest(identity.canonical_user_ref),
                "request_content_sha256": _digest(query), "response_text_sha256": _digest(final)}
    ref = stored.get("memory_record_id")
    if (stored.get("conversation_readback") != expected
            or stored.get("record_type") != "interaction_turn"
            or type(ref) is not str or not _MEMORY.fullmatch(ref)):
        raise ValueError()
    if events.execute("SELECT count(*) FROM internal_events WHERE event_name='memory_recorded' "
                      "AND " + _RECORD_ID + "=?", (ref,)).fetchone()[0] != 1:
        raise ValueError()
    timeline = [_stamp(envelopes[name]["timestamp"]) for name in _NAMES]
    if not timeline[0] <= timeline[1] <= timeline[2] <= _stamp(row["timestamp"]) <= timeline[3]:
        raise ValueError()
    if (received.get("content") != query
            or received.get("canonical_user_ref") != identity.canonical_user_ref
            or received.get("operator_identity_ref") != identity.principal_ref
            or received.get("surface_session_id") != identity.session_ref
            or received.get("surface_id") != "surface://local-analysis"
            or received.get("surface_kind") != "web"
            or received.get("surface_capability_scope") != []
            or received.get("requested_autonomy_level") != "assist_only"
            or received.get("max_autonomy_level") != "assist_only"):
        raise ValueError()
    intent, decision = row["intent"], payloads["governance_checked"].get("decision")
    if (not _INTENT.fullmatch(intent or "") or synthesis.get("intent") != intent
            or decision not in {"allow", "block", "defer_for_validation", "allow_with_conditions"}):
        raise ValueError()
    generation = _generative(synthesis, decision)
    tool_status = synthesis.get("model_tool_loop_status", "disabled")
    dialogue_status = synthesis.get("model_dialogue_status", "disabled")
    if ((tool_status != "disabled" and dialogue_status != "disabled")
            or ((tool_status != "disabled" or dialogue_status != "disabled")
                and generation["generative_status"] != "disabled")
            or (tool_status in {"completed", "partial"} and (
                decision != "allow"
                or intent != ("general_assistance" if adaptive else "analysis")))
            or (dialogue_status == "completed" and
                (decision != "allow" or intent != "general_assistance"))):
        raise ValueError()
    result = {"query": query, "response_text": final, "intent": intent,
              "governance_decision": decision, "memory_record_ref": ref,
              "timestamp": row["timestamp"], "evidence_mode": "core_local",
              "generative_status": generation["generative_status"], "authority": "none"}
    schema = "jarvis-local-analysis-v1"
    if group_reports and not adaptive:
        raise ValueError()
    if adaptive:
        result.update(_adaptive_metadata(events, request, identity.session_ref, final, synthesis,
                                         group_reports=group_reports))
        schema = ADAPTIVE_DIALOGUE_SCHEMA
    elif synthesis.get("model_tool_loop_status", "disabled") != "disabled":
        from apps.jarvis_api.conversation_projection import (
            _canonical_sections,
            conversation_metadata,
        )
        resources = (_canonical_sections(final)[2]
                     if synthesis["model_tool_loop_status"] == "completed" else {"archived"})
        result.update(conversation_metadata(
            final, synthesis, expected_evidence=synthesis.get("model_tool_loop_evidence_mode")
            or "live", resource_ids=resources,
        ))
        schema = "jarvis-local-conversation-v1"
    elif synthesis.get("model_dialogue_status", "disabled") != "disabled":
        from apps.jarvis_api.dialogue_projection import dialogue_metadata
        result.update(dialogue_metadata(
            final, synthesis,
            expected_evidence=synthesis.get("model_dialogue_evidence_mode") or "live",
        ))
        schema = "jarvis-local-dialogue-v1"
    elif generation["generative_status"] != "disabled":
        result.update(generation)
        schema = "jarvis-local-analysis-v2"
    # A historical request reference is not admitted to the active ticket ledger.
    return {"request_ref": request, "schema_version": schema, "result": result}


_TURN_COLUMNS = (
    "SELECT rowid AS turn_row_id,session_id,user_id,mission_id,intent,timestamp,"
    "CASE WHEN length(request_content)<=4000 THEN request_content END request_content,"
    "CASE WHEN length(response_text)<=131072 THEN response_text END response_text "
    "FROM interaction_turns WHERE session_id=? "
)


def read_previews(runtime, conversations):
    """Optional titles use the same ownership and evidence checks as turn readback."""
    memory_path, events_path = runtime / "memory.db", runtime / "events.db"
    if not conversations or not memory_path.exists() or not events_path.exists():
        return {}
    previews = {}
    deadline = time.monotonic() + 2
    try:
        with ExitStack() as stack:
            memory, events = (_open(path, stack, deadline) for path in (memory_path, events_path))
            for conversation_id, identity in conversations[:20]:
                if time.monotonic() >= deadline:
                    break
                row = memory.execute(
                    _TURN_COLUMNS + "ORDER BY rowid ASC LIMIT 1",
                    (identity.session_ref,),
                ).fetchone()
                if row is None:
                    continue
                try:
                    query = _entry(memory, events, row, identity)["result"]["query"]
                except (ValueError, TypeError, KeyError, LocalWebRejected):
                    continue
                title = " ".join(query.split())
                if title:
                    previews[conversation_id] = (
                        title if len(title) <= 72 else title[:71].rstrip() + "…"
                    )
    except sqlite3.Error:
        return {}
    return previews


def read_turns(runtime, identity, conversation_id, before=None):
    try:
        if before is not None and (type(before) is not str
                or not re.fullmatch(r"[1-9][0-9]{0,19}", before)
                or int(before) > 9223372036854775807):
            raise ValueError()
        page = {"schema_version": "jarvis-local-conversation-turns-v1",
                "conversation_id": conversation_id, "turns": [], "next_cursor": None}
        memory_path, events_path = runtime / "memory.db", runtime / "events.db"
        if not memory_path.exists() and not events_path.exists():
            return page
        with ExitStack() as stack:
            deadline = time.monotonic() + 5
            memory, events = (_open(path, stack, deadline) for path in (memory_path, events_path))
            rows = memory.execute(
                _TURN_COLUMNS + "AND (? IS NULL OR rowid<?) "
                "ORDER BY rowid DESC LIMIT 5",
                (identity.session_ref, before, int(before) if before is not None else None),
            ).fetchall()
            selected = []
            for row in rows[:4]:
                entry = _entry(memory, events, row, identity)
                page["turns"].insert(0, entry)
                if len(json.dumps(page, ensure_ascii=True).encode("ascii")) > 1900000:
                    page["turns"].pop(0)
                    if not selected:
                        raise ValueError()
                    break
                selected.append(row)
            if len(rows) > len(selected):
                page["next_cursor"] = str(selected[-1]["turn_row_id"])
            return page
    except Exception:
        raise LocalWebRejected("conversation_history_unavailable") from None

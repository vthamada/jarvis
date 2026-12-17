"""Exact read-only group replies; no transcript cache or generation on browse."""

import json
import time
from contextlib import ExitStack, contextmanager

from apps.jarvis_api.contracts import LocalWebRejected, SessionIdentity
from apps.jarvis_api.conversation_history import _entry, _open
from apps.jarvis_console.conversation_export import _payload, _stamp
from shared.group_chat import group_identity_values, group_request_id


def public_reply_text(result, *, adaptive=False):
    """Validated public reply only, not sovereign boilerplate or USER evidence."""
    from apps.jarvis_api.conversation_projection import _canonical_sections, conversation_narration
    from apps.jarvis_api.dialogue_projection import dialogue_narration
    from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration

    value = None
    if type(result) is dict:
        if "dialogue_tools_status" in result:
            value = dialogue_tools_narration(result, adaptive=adaptive)
        elif "dialogue_status" in result:
            value = dialogue_narration(result)
        elif "conversation_status" in result and conversation_narration(result) is not None:
            value = _canonical_sections(result["response_text"])[0]
    if type(value) is not str or not value.strip() or len(value) > 4000:
        raise LocalWebRejected("group_chat_unavailable")
    return value


def author_return_context(source, review, resources, evidence_mode):
    """Whitelist the prior analysis, exact report excerpts and editorial opinion only."""
    from apps.jarvis_api.contracts import ADAPTIVE_DIALOGUE_SCHEMA
    from apps.jarvis_api.conversation_projection import _canonical_details
    from apps.jarvis_api.group_chat_execution import _text

    try:
        original = source["projection"]
        result = original["result"]
        if (original["schema_version"] != ADAPTIVE_DIALOGUE_SCHEMA
                or result.get("dialogue_tools_reply_kind") != "report_analysis"
                or result.get("dialogue_tools_evidence_mode") != evidence_mode):
            raise ValueError
        analysis = public_reply_text(result, adaptive=True)
        _, _, citations = _canonical_details(result["response_text"])
        if {key for key, _ in citations} != set(resources):
            raise ValueError
        packet = {
            "speaker_agent_id": review["speaker_agent_id"],
            "content": public_reply_text(review["projection"]["result"]),
            "author_analysis": analysis,
            "author_citations": [{"resource_id": key, "quote": quote} for key, quote in citations],
        }
        return _text(json.dumps([packet], ensure_ascii=False, allow_nan=False), 4000)
    except (LocalWebRejected, KeyError, TypeError, ValueError):
        raise LocalWebRejected("group_author_evidence_unavailable") from None


def read_group_reply(runtime, group_id, agent_id, request_id, *, run_id,
                     required_reports=(), report_gap=False):
    """Revalidate one exact run/author against the canonical memory/event stores."""
    with group_reply_page(runtime) as read:
        return read(group_id, agent_id, request_id, run_id=run_id,
                    required_reports=required_reports, report_gap=report_gap)


@contextmanager
def group_reply_page(runtime):
    """Lazily open one read-only pair per page, never across requests or writes."""
    with ExitStack() as stack:
        stores = None

        def read(group_id, agent_id, request_id, *, run_id, required_reports=(), report_gap=False):
            nonlocal stores
            try:
                if request_id != group_request_id(run_id, agent_id):
                    raise ValueError
                identity = SessionIdentity(*group_identity_values(group_id, agent_id))
                if stores is None:
                    deadline = time.monotonic() + 5
                    stores = tuple(_open(runtime / name, stack, deadline)
                                   for name in ("memory.db", "events.db"))
                return _project(*stores, identity, request_id, required_reports, report_gap)
            except Exception:
                raise LocalWebRejected("group_chat_unavailable") from None

        yield read


def _project(memory, events, identity, request_id, required_reports, report_gap):
    records = events.execute(
        "SELECT session_id,CASE WHEN length(CAST(payload AS BLOB))<=1048576 "
        "THEN payload END payload FROM internal_events "
        "WHERE request_id=? AND event_name='memory_recorded' LIMIT 2", (request_id,),
    ).fetchall()
    if len(records) != 1 or records[0]["session_id"] != identity.session_ref:
        raise ValueError
    stored = _payload(records[0]["payload"])
    stamp = stored["conversation_readback"]["record_timestamp"]
    _stamp(stamp)
    rows = memory.execute(
        "SELECT session_id,user_id,mission_id,intent,timestamp,"
        "CASE WHEN length(request_content)<=4000 THEN request_content END request_content,"
        "CASE WHEN length(response_text)<=131072 THEN response_text END response_text "
        "FROM interaction_turns WHERE session_id=? AND timestamp=? LIMIT 2",
        (identity.session_ref, stamp),
    ).fetchall()
    if len(rows) != 1:
        raise ValueError
    result = _entry(memory, events, rows[0], identity, group_reports=required_reports)
    partial = result["result"].get("dialogue_tools_status") == "partial"
    if (result["request_ref"] != request_id or partial != report_gap
            or partial and not required_reports):
        raise ValueError
    return result

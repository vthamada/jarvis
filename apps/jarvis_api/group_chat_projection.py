"""Exact read-only group replies; no transcript cache or generation on browse."""

import time
from contextlib import ExitStack

from apps.jarvis_api.contracts import LocalWebRejected, SessionIdentity
from apps.jarvis_api.conversation_history import _entry, _open
from apps.jarvis_console.conversation_export import _payload, _stamp
from shared.group_chat import group_identity_values, group_request_id


def public_reply_text(result):
    """Validated public reply only, not sovereign boilerplate or USER evidence."""
    from apps.jarvis_api.conversation_projection import _canonical_sections, conversation_narration
    from apps.jarvis_api.dialogue_projection import dialogue_narration
    from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration

    value = None
    if type(result) is dict:
        if "dialogue_tools_status" in result:
            value = dialogue_tools_narration(result)
        elif "dialogue_status" in result:
            value = dialogue_narration(result)
        elif "conversation_status" in result and conversation_narration(result) is not None:
            value = _canonical_sections(result["response_text"])[0]
    if type(value) is not str or not value.strip() or len(value) > 4000:
        raise LocalWebRejected("group_chat_unavailable")
    return value


def read_group_reply(runtime, group_id, agent_id, request_id, *, run_id):
    """Revalidate one exact run/author against the canonical memory/event stores."""
    try:
        if request_id != group_request_id(run_id, agent_id):
            raise ValueError
        identity = SessionIdentity(*group_identity_values(group_id, agent_id))
        with ExitStack() as stack:
            deadline = time.monotonic() + 5
            memory, events = (_open(runtime / name, stack, deadline)
                              for name in ("memory.db", "events.db"))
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
            result = _entry(memory, events, rows[0], identity)
            if result["request_ref"] != request_id:
                raise ValueError
            return result
    except Exception:
        raise LocalWebRejected("group_chat_unavailable") from None

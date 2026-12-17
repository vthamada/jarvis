"""Independent archival readback oracles and long-lived canonical persistence."""

import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from threading import Event

import pytest

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import LocalWebRejected, SessionIdentity
from apps.jarvis_api.conversation_history import read_turns
from apps.jarvis_api.conversation_workspace import ConversationWorkspace

CONVERSATION = "conversation-" + "a" * 32
IDENTITY = SessionIdentity("session://web-live/" + "a" * 32,
                           "operator://web-live/" + "a" * 32,
                           "user://web-live/" + "a" * 32)
NAMES = ("input_received", "governance_checked", "response_synthesized", "memory_recorded")


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fixture_stores(root, pairs):
    """Create real SQLite rows from the documented binding, not production builders."""
    root.mkdir()
    with closing(sqlite3.connect(root / "memory.db")) as memory:
        memory.execute("CREATE TABLE interaction_turns (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                       "session_id TEXT, user_id TEXT, mission_id TEXT, intent TEXT, "
                       "timestamp TEXT, request_content TEXT, response_text TEXT)")
        with closing(sqlite3.connect(root / "events.db")) as events:
            events.execute("CREATE TABLE internal_events (event_name TEXT, timestamp TEXT, "
                           "source_service TEXT, request_id TEXT, correlation_id TEXT, "
                           "session_id TEXT, mission_id TEXT, payload TEXT)")
            expected = []
            for index, (query, final) in enumerate(pairs, 1):
                stamp = (datetime(2026, 11, 15, tzinfo=UTC) + timedelta(seconds=index)).isoformat()
                request, ref = f"web-request-{index:032x}", f"mem-record-{index:08x}"
                memory.execute("INSERT INTO interaction_turns (session_id,user_id,mission_id,"
                               "intent,timestamp,request_content,response_text) "
                               "VALUES (?,?,NULL,'analysis',?,?,?)",
                               (IDENTITY.session_ref, IDENTITY.canonical_user_ref,
                                stamp, query, final))
                payloads = {
                    "input_received": {
                        "content": query, "canonical_user_ref": IDENTITY.canonical_user_ref,
                        "operator_identity_ref": IDENTITY.principal_ref,
                        "surface_session_id": IDENTITY.session_ref,
                        "surface_id": "surface://local-analysis", "surface_kind": "web",
                        "surface_capability_scope": [], "requested_autonomy_level": "assist_only",
                        "max_autonomy_level": "assist_only",
                    },
                    "governance_checked": {"decision": "allow"},
                    "response_synthesized": {"intent": "analysis", "generative_status": "disabled",
                                             "generative_error_code": None,
                                             "generative_evidence_mode": None,
                                             "generative_analysis_characters": 0},
                    "memory_recorded": {"memory_record_id": ref, "record_type": "interaction_turn",
                                        "conversation_readback": {
                                            "schema_version": "jarvis-conversation-readback-v1",
                                            "record_timestamp": stamp,
                                            "principal_sha256": digest(IDENTITY.canonical_user_ref),
                                            "request_content_sha256": digest(query),
                                            "response_text_sha256": digest(final),
                                        }},
                }
                for name in NAMES:
                    events.execute("INSERT INTO internal_events VALUES (?,?,?,?,?,?,NULL,?)",
                                   (name, stamp, "orchestrator-service", request, request,
                                    IDENTITY.session_ref, json.dumps(payloads[name])))
                expected.append({"request_ref": request,
                                 "schema_version": "jarvis-local-analysis-v1",
                                 "result": {"query": query, "response_text": final,
                                            "intent": "analysis", "governance_decision": "allow",
                                            "memory_record_ref": ref, "timestamp": stamp,
                                            "evidence_mode": "core_local",
                                            "generative_status": "disabled", "authority": "none"}})
            events.commit()
        memory.commit()
    return expected


def contents(root):
    return [(root / name).read_bytes() for name in ("memory.db", "events.db")]


def test_native_archive_returns_exact_unicode_crlf_tabs_and_markup_as_data_readonly(tmp_path):
    root = tmp_path / "canonical"
    expected = fixture_stores(
        root, [("Café 😀 <script>\\ \"\t", "Preservar\r\n界 😀 <img src=x>\t\\")],
    )
    before = contents(root)
    page = read_turns(root, IDENTITY, CONVERSATION)
    assert page == {"schema_version": "jarvis-local-conversation-turns-v1",
                    "conversation_id": CONVERSATION, "turns": expected, "next_cursor": None}
    assert contents(root) == before


def test_escaped_byte_budget_paginates_whole_turns_without_dropping_or_clipping(tmp_path):
    root = tmp_path / "canonical"
    pairs = [(f"{index}" + "😀" * 3999, "😀" * 131072) for index in range(5)]
    expected = fixture_stores(root, pairs)
    before = contents(root)
    found, cursor, sizes = [], None, []
    while True:
        page = read_turns(root, IDENTITY, CONVERSATION, cursor)
        assert len(json.dumps(page, ensure_ascii=True).encode("ascii")) <= 1900000
        found = page["turns"] + found
        sizes.append(len(page["turns"]))
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert sizes == [1, 1, 1, 1, 1]
    assert found == expected
    assert all(len(entry["result"]["response_text"]) == 131072 for entry in found)
    assert contents(root) == before


def test_integer_primary_key_rowid_alias_and_four_turn_page_cursor(tmp_path):
    root = tmp_path / "canonical"
    expected = fixture_stores(root, [(f"query-{index}", f"final-{index}") for index in range(7)])
    first = read_turns(root, IDENTITY, CONVERSATION)
    assert first["turns"] == expected[-4:]
    assert first["next_cursor"] == "4"
    second = read_turns(root, IDENTITY, CONVERSATION, first["next_cursor"])
    assert second["turns"] == expected[:3] and second["next_cursor"] is None


@pytest.mark.parametrize("mutation", ["query", "final", "user", "mission", "foreign_session",
                                       "principal", "hash", "record_type", "missing_event",
                                       "duplicate_event", "correlation", "source", "autonomy",
                                       "intent", "duplicate_record_ref", "invalid_json"])
def test_corrupt_or_foreign_canonical_binding_is_refused_without_writes(tmp_path, mutation):
    root = tmp_path / "canonical"
    fixture_stores(root, [("Synthetic USER declaration", "Exact sovereign final")])
    if mutation in {"query", "final", "user", "mission"}:
        column = {"query": "request_content", "final": "response_text", "user": "user_id",
                  "mission": "mission_id"}[mutation]
        with closing(sqlite3.connect(root / "memory.db")) as db:
            db.execute(f"UPDATE interaction_turns SET {column}=?", ("different",))
            db.commit()
    else:
        with closing(sqlite3.connect(root / "events.db")) as db:
            if mutation == "missing_event":
                db.execute("DELETE FROM internal_events WHERE event_name='governance_checked'")
            elif mutation == "duplicate_event":
                db.execute("INSERT INTO internal_events SELECT * FROM internal_events "
                           "WHERE event_name='input_received'")
            elif mutation in {"foreign_session", "correlation", "source"}:
                column = {"foreign_session": "session_id", "correlation": "correlation_id",
                          "source": "source_service"}[mutation]
                db.execute(f"UPDATE internal_events SET {column}=? "
                           "WHERE event_name='input_received'", ("foreign",))
            elif mutation == "duplicate_record_ref":
                db.execute("INSERT INTO internal_events SELECT event_name,timestamp,source_service,"
                           "'other-request','other-request','other-session',mission_id,payload "
                           "FROM internal_events WHERE event_name='memory_recorded'")
            elif mutation == "invalid_json":
                db.execute("UPDATE internal_events SET payload='{' "
                           "WHERE event_name='memory_recorded'")
            else:
                name = ("input_received" if mutation in {"principal", "autonomy"}
                        else "response_synthesized" if mutation == "intent" else "memory_recorded")
                payload = json.loads(db.execute("SELECT payload FROM internal_events "
                                                "WHERE event_name=?", (name,)).fetchone()[0])
                if mutation == "principal":
                    payload["operator_identity_ref"] = "operator://foreign"
                elif mutation == "autonomy":
                    payload["max_autonomy_level"] = "unrestricted"
                elif mutation == "intent":
                    payload["intent"] = "different"
                elif mutation == "record_type":
                    payload["record_type"] = "other_record"
                else:
                    payload["conversation_readback"]["principal_sha256"] = "f" * 64
                db.execute("UPDATE internal_events SET payload=? WHERE event_name=?",
                           (json.dumps(payload), name))
            db.commit()
    before = contents(root)
    with pytest.raises(LocalWebRejected, match="^conversation_history_unavailable$"):
        read_turns(root, IDENTITY, CONVERSATION)
    assert contents(root) == before


def child_stores(root, kind):
    marker = "Model-generated analysis (unverified; not facts, grants or action confirmations):"
    if kind == "dialogue":
        section = ('Dialogue reply: "Ready"\nConversation recall: "No history"\n'
                   'Scope: conversation_only; no tools or external actions.')
        intent = "general_assistance"
        metadata = {"model_tool_loop_status": "disabled", "model_dialogue_status": "completed",
                    "model_dialogue_error_code": None,
                    "model_dialogue_evidence_mode": "injected_transport",
                    "model_dialogue_reply_characters": 5,
                    "model_dialogue_recall_characters": 10}
    else:
        section = ('Analysis: "Ready"\nSelected report: "documentation"\n'
                   'Observed quote: "13 reviewed"\nConversation recall: "No history"')
        intent = "analysis"
        metadata = {"model_tool_loop_status": "completed", "model_dialogue_status": "disabled",
                    "model_tool_loop_error_code": None,
                    "model_tool_loop_evidence_mode": "injected_transport",
                    "model_tool_loop_observation_count": 1,
                    "model_tool_loop_analysis_characters": 5,
                    "model_tool_loop_recall_characters": 10}
    final = "Exact sovereign final\n\n" + marker + "\n" + section
    fixture_stores(root, [("Read the synthetic context", final)])
    with closing(sqlite3.connect(root / "memory.db")) as memory:
        memory.execute("UPDATE interaction_turns SET intent=?", (intent,))
        memory.commit()
    with closing(sqlite3.connect(root / "events.db")) as events:
        raw = events.execute("SELECT payload FROM internal_events "
                             "WHERE event_name='response_synthesized'").fetchone()[0]
        payload = json.loads(raw)
        payload.update(metadata, intent=intent)
        events.execute("UPDATE internal_events SET payload=? "
                       "WHERE event_name='response_synthesized'", (json.dumps(payload),))
        events.commit()
    return final


@pytest.mark.parametrize("kind", ["dialogue", "reports"])
def test_archived_child_outcomes_keep_exact_final_and_completed_metadata(tmp_path, kind):
    root = tmp_path / "canonical"
    final = child_stores(root, kind)
    entry = read_turns(root, IDENTITY, CONVERSATION)["turns"][0]
    prefix = "dialogue" if kind == "dialogue" else "conversation"
    assert entry["schema_version"] == f"jarvis-local-{prefix}-v1"
    assert entry["result"][prefix + "_status"] == "completed"
    assert entry["result"]["generative_status"] == "disabled"
    assert entry["result"]["response_text"] == final


@pytest.mark.parametrize("kind", ["dialogue", "reports"])
@pytest.mark.parametrize("mutation", ["governance", "generative", "intent"])
def test_archived_completed_child_refuses_conflicting_route_or_governance(
    tmp_path, kind, mutation,
):
    root = tmp_path / "canonical"
    child_stores(root, kind)
    with closing(sqlite3.connect(root / "events.db")) as events:
        if mutation == "governance":
            name, payload = "governance_checked", {"decision": "block"}
        else:
            name = "response_synthesized"
            payload = json.loads(events.execute("SELECT payload FROM internal_events "
                                                "WHERE event_name=?", (name,)).fetchone()[0])
            if mutation == "generative":
                payload.update(generative_status="accepted", generative_error_code=None,
                               generative_evidence_mode="injected_transport",
                               generative_analysis_characters=1)
            else:
                payload["intent"] = "other_intent"
                with closing(sqlite3.connect(root / "memory.db")) as memory:
                    memory.execute("UPDATE interaction_turns SET intent='other_intent'")
                    memory.commit()
        events.execute("UPDATE internal_events SET payload=? WHERE event_name=?",
                       (json.dumps(payload), name))
        events.commit()
    before = contents(root)
    with pytest.raises(LocalWebRejected, match="^conversation_history_unavailable$"):
        read_turns(root, IDENTITY, CONVERSATION)
    assert contents(root) == before


@pytest.mark.parametrize("status", ["completed", "failed", "withheld"])
def test_archived_tool_final_refuses_a_second_non_disabled_dialogue_route(tmp_path, status):
    root = tmp_path / "canonical"
    child_stores(root, "reports")
    with closing(sqlite3.connect(root / "events.db")) as events:
        raw = events.execute("SELECT payload FROM internal_events "
                             "WHERE event_name='response_synthesized'").fetchone()[0]
        payload = json.loads(raw)
        payload["model_dialogue_status"] = status
        events.execute("UPDATE internal_events SET payload=? "
                       "WHERE event_name='response_synthesized'", (json.dumps(payload),))
        events.commit()
    before = contents(root)
    with pytest.raises(LocalWebRejected, match="^conversation_history_unavailable$"):
        read_turns(root, IDENTITY, CONVERSATION)
    assert contents(root) == before


def test_durable_service_continues_beyond_ephemeral_64_ticket_limit_and_pages_every_turn(tmp_path):
    path = tmp_path / "workspace"
    workspace = ConversationWorkspace(path, authorized=True)
    now = [100.0]
    service = AnalysisService(workspace.runtime_dir, conversation_workspace=workspace,
                              clock=lambda: now[0])
    owner = SessionIdentity("session://web-live/" + "b" * 32,
                            "operator://web-live/" + "b" * 32,
                            "user://web-live/" + "b" * 32)
    expected = []
    try:
        for index in range(69):
            query = f"Compare documentation and observability synthetic turn {index:03}."
            ticket = service.issue_ticket(owner)["ticket"]
            service.submit(owner, ticket, query)
            service._worker.join(10)
            envelope = service.get_result(owner, ticket)
            assert envelope["status"] == "completed", (index, envelope)
            expected.append((ticket, query, envelope["result"]["response_text"]))
            now[0] += 3
        selected = service.conversation_list(owner)["selected_conversation_id"]
        canonical = workspace.identity(selected)
        rows = service._core.memory_service.repository.fetch_recent_turns(
            canonical.session_ref, 100,
        )
        assert len(rows) == 69
        assert all(row.user_id == canonical.canonical_user_ref for row in rows)
    finally:
        service.close()
    reopened = ConversationWorkspace(path, authorized=True)
    next_service = AnalysisService(reopened.runtime_dir, conversation_workspace=reopened)
    fresh = SessionIdentity("session://web-live/" + "c" * 32,
                            "operator://web-live/" + "c" * 32,
                            "user://web-live/" + "c" * 32)
    try:
        assert next_service._core is None
        found, cursor = [], None
        while True:
            page = next_service.conversation_turns(fresh, selected, cursor)
            assert 1 <= len(page["turns"]) <= 4
            found = [(entry["request_ref"], entry["result"]["query"],
                      entry["result"]["response_text"]) for entry in page["turns"]] + found
            cursor = page["next_cursor"]
            if cursor is None:
                break
        assert found == expected
        assert next_service._core is None  # Archive never initializes a Core/model.
        with pytest.raises(LocalWebRejected, match="analysis_ticket_refused"):
            next_service.get_result(fresh, expected[0][0])
    finally:
        next_service.close()


def test_workspace_lock_outlives_close_until_an_inflight_core_commit_finishes(tmp_path):
    from apps.jarvis_api.analysis_service import _analysis_core

    path = tmp_path / "workspace"
    workspace = ConversationWorkspace(path, authorized=True)
    entered, release = Event(), Event()

    def factory(runtime):
        core = _analysis_core(runtime)
        native = core.handle_input

        def delayed(contract):
            entered.set()
            assert release.wait(10), "owned synthetic Core was not released"
            return native(contract)

        core.handle_input = delayed
        return core

    service = AnalysisService(workspace.runtime_dir, conversation_workspace=workspace,
                              core_factory=factory)
    ticket = service.issue_ticket(IDENTITY)["ticket"]
    service.submit(IDENTITY, ticket, "Compare documentation and observability synthetic close.")
    try:
        assert entered.wait(5)
        service.close()
        assert service._worker.is_alive()
        with pytest.raises(ValueError, match="^conversation_workspace_refused$"):
            ConversationWorkspace(path, authorized=True)
    finally:
        release.set()
        service._worker.join(10)
        service.close()
    assert not service._worker.is_alive()
    reopened = ConversationWorkspace(path, authorized=True)
    try:
        selected = reopened.selected_id()
        archived = read_turns(reopened.runtime_dir, reopened.identity(selected), selected)
        assert len(archived["turns"]) == 1
        assert archived["turns"][0]["request_ref"] == ticket
    finally:
        reopened.close()

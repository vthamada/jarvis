"""Real HTTP/Core/SQLite restart; only the inference port is synthetic.

Browsing never initializes a model/Core or revives an expired application ticket.
Fresh local pairing authorizes the host-selected workspace, not human identity.
"""

import json
import sqlite3
import threading
import time
import traceback
from contextlib import closing

from test_local_dialogue_tools_web import FOLLOW, GREETING, QUERY, configured
from test_local_web_http import pair, request

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import CONVERSATION_SCHEMA, DIALOGUE_SCHEMA, DIALOGUE_TOOLS_SCHEMA
from apps.jarvis_api.conversation_projection import conversation_narration
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.dialogue_projection import dialogue_narration
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration
from apps.jarvis_api.local_server import LocalWebHandler, create_server


def start(path, profile, *, adaptive=False):
    workspace = ConversationWorkspace(path, authorized=True)
    service = server = thread = None
    try:
        service = AnalysisService(workspace.runtime_dir, conversation_workspace=workspace,
                                  conversation_profile=profile, adaptive_dialogue=adaptive)
        server = create_server(service)
        thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01),
                                  daemon=True)
        thread.start()
        return {"server": server, "service": service, "auth": server.auth,
                "workspace": workspace, "thread": thread,
                "origin": f"http://127.0.0.1:{server.server_port}"}
    except Exception:
        if server is not None:
            server.server_close()
        if service is not None:
            service.close()
        workspace.close()
        raise


def stop(ctx):
    ctx["server"].shutdown()
    ctx["service"].close()
    ctx["server"].server_close()
    ctx["thread"].join(2)
    assert not ctx["thread"].is_alive()
    worker = ctx["service"]._worker
    assert worker is None or not worker.is_alive()


def canonical_tables(runtime):
    tables = []
    for filename, table in (("memory.db", "interaction_turns"), ("events.db", "internal_events")):
        with closing(sqlite3.connect((runtime / filename).as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            tables.append(db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall())
    return tuple(tables)


def get(ctx, path):
    code, _, raw = request(ctx, "GET", path)
    assert code == 200, raw
    return json.loads(raw)


def select(ctx, conversation):
    code, _, raw = request(ctx, "POST", f"/api/conversations/{conversation}/select", {})
    assert code == 200, raw
    assert json.loads(raw) == {"schema_version": "jarvis-local-conversation-selection-v1",
                               "conversation_id": conversation}


def canonical_entry(entry, ticket, original):
    assert set(entry) == {"request_ref", "schema_version", "result"}
    assert entry["request_ref"] == ticket
    # Metadata is a validated read-time presentation, not a persisted UI DTO.
    # The canonical record fields and full text must still match byte-for-byte.
    assert entry["schema_version"] in {DIALOGUE_SCHEMA, CONVERSATION_SCHEMA}
    for key in ("query", "response_text", "intent", "governance_decision", "memory_record_ref",
                "timestamp", "evidence_mode", "generative_status", "authority"):
        assert entry["result"][key] == original[key], key


def turn(ctx, query):
    selected = get(ctx, "/api/conversations")["selected_conversation_id"]
    code, _, raw = request(ctx, "POST", "/api/dialogue-tickets", {"consent": True},
                           headers={"X-Jarvis-Conversation": selected or "none"})
    assert code == 201, (code, raw)
    ticket = json.loads(raw)["ticket"]
    code, _, raw = request(ctx, "POST", "/api/dialogue",
                           {"ticket": ticket, "query": query, "consent": True})
    assert code == 202, (code, raw)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        code, _, raw = request(ctx, "GET", "/api/results/" + ticket)
        if code != 200:
            raise AssertionError(f"HTTP {code}: {raw!r}\n" + "\n".join(ctx.get("diagnostics", [])))
        result = json.loads(raw)
        assert result["schema_version"] == DIALOGUE_TOOLS_SCHEMA
        if result["status"] != "running":
            assert result["status"] == "completed", result
            return ticket, result["result"]
        time.sleep(0.01)
    raise AssertionError("synthetic turn exceeded its bounded wait")


def test_restart_restores_canonical_history_then_tools_and_user_memory_without_replay(
    tmp_path, monkeypatch,
):
    # Both profiles are newly constructed synthetic test profiles. No old real
    # campaign/profile, account, OAuth session or application budget is reopened.
    unused, first_profile, first_peer, _ = configured(tmp_path / "first-profile", maximum=4)
    unused.close()
    diagnostics = []
    original_error = LocalWebHandler._error

    def diagnostic_error(self, status, code):
        if status == 503:
            diagnostics.append(traceback.format_exc())
        return original_error(self, status, code)

    monkeypatch.setattr(LocalWebHandler, "_error", diagnostic_error)
    path = tmp_path / "selected-workspace"
    before = after = None
    try:
        before = start(path, first_profile)
        before["diagnostics"] = diagnostics
        _, old_session = pair(before)
        greeting_ticket, greeting = turn(before, GREETING)
        report_ticket, reports = turn(before, QUERY)
        before["service"]._worker.join(2)
        assert reports["dialogue_tools_observation_count"] == 2
        assert "13 reviewed items" in dialogue_tools_narration(reports)
        assert "170ms" in dialogue_tools_narration(reports)
        assert first_profile.application_turns_reserved == len(first_peer.payloads) == 4

        listing = get(before, "/api/conversations")
        conversation = listing["selected_conversation_id"]
        assert len(listing["conversations"]) == 1 and listing["next_cursor"] is None
        original = get(before, f"/api/conversations/{conversation}/turns")
        assert set(original) == {"schema_version", "conversation_id", "next_cursor", "turns"}
        assert original["schema_version"] == "jarvis-local-conversation-turns-v1"
        assert original["conversation_id"] == conversation and original["next_cursor"] is None
        assert len(original["turns"]) == 2
        canonical_entry(original["turns"][0], greeting_ticket, greeting)
        canonical_entry(original["turns"][1], report_ticket, reports)
        historical_report = conversation_narration(original["turns"][1]["result"])
        assert historical_report is not None
        assert "13 reviewed items" in historical_report and "170ms" in historical_report
        canonical = canonical_tables(before["workspace"].runtime_dir)
        assert len(canonical[0]) == 2
        old_cookie, old_csrf = before["cookie"], before["csrf"]
        old_pairing = before["auth"].pairing_secret
        runtime = before["workspace"].runtime_dir
        stop(before)
        before = None
        assert canonical_tables(runtime) == canonical

        unused, second_profile, second_peer, _ = configured(tmp_path / "second-profile", maximum=2)
        unused.close()
        after = start(path, second_profile)
        after["diagnostics"] = diagnostics
        after.update(cookie=old_cookie, csrf=old_csrf)
        assert request(after, "GET", "/api/conversations")[0] == 401
        del after["cookie"], after["csrf"]
        assert request(after, "POST", "/api/pair", {"secret": old_pairing})[0] == 403
        _, fresh_session = pair(after)
        assert fresh_session["session_ref"] != old_session["session_ref"]
        assert fresh_session["last_ticket"] is None and fresh_session["expires_in_seconds"] == 900
        assert after["service"]._core is None
        assert request(after, "GET", "/api/results/" + report_ticket)[0] == 403
        assert get(after, "/api/conversations") == listing
        assert get(after, f"/api/conversations/{conversation}/turns") == original
        assert after["service"]._core is None  # Readback never recreates a model turn.
        assert second_profile.application_turns_reserved == 0 and second_peer.payloads == []
        assert canonical_tables(runtime) == canonical

        remembered_ticket, remembered = turn(after, FOLLOW)
        after["service"]._worker.join(2)
        assert GREETING in dialogue_tools_narration(remembered)
        assert second_profile.application_turns_reserved == len(second_peer.payloads) == 1
        resumed = get(after, f"/api/conversations/{conversation}/turns")
        assert resumed["turns"][:2] == original["turns"] and len(resumed["turns"]) == 3
        canonical_entry(resumed["turns"][2], remembered_ticket, remembered)
        historical_memory = dialogue_narration(resumed["turns"][2]["result"])
        assert historical_memory is not None and GREETING in historical_memory
        appended = canonical_tables(runtime)
        assert len(appended[0]) == 3 and appended[0][:2] == canonical[0]
        assert appended[1][:len(canonical[1])] == canonical[1]

        # A separate conversation cannot inherit the resumed conversation's USER facts.
        code, _, raw = request(after, "POST", "/api/conversations", {})
        assert code == 201, raw
        other = json.loads(raw)["conversation_id"]
        assert other != conversation
        _, hidden = turn(after, FOLLOW)
        after["service"]._worker.join(2)
        assert dialogue_tools_narration(hidden).startswith("Não sei")
        assert second_peer.payloads[-1]["conversation_recall"]["records"] == []
        assert second_profile.application_turns_reserved == len(second_peer.payloads) == 2
        assert request(after, "GET", f"/api/conversations/{conversation}/turns")[0] == 403
        select(after, conversation)
        assert get(after, f"/api/conversations/{conversation}/turns") == resumed
        assert len(get(after, "/api/conversations")["conversations"]) == 2
        # Budget exhaustion blocks inference, not readonly historical navigation.
        assert second_profile.application_turns_reserved == len(second_peer.payloads) == 2
        # Selection can commit even when its reply is lost. A browser still
        # confirming the former conversation must not silently create a ticket
        # under the newly selected one, even in non-generative mode.
        select(after, other)
        ticket_count = len(after["service"]._tickets)
        code, _, raw = request(after, "POST", "/api/tickets", {},
                               headers={"X-Jarvis-Conversation": conversation})
        assert code == 403 and json.loads(raw) == {"error_code": "conversation_history_refused"}
        assert len(after["service"]._tickets) == ticket_count
        assert second_profile.application_turns_reserved == len(second_peer.payloads) == 2
        final = canonical_tables(runtime)
        assert len(final[0]) == 4 and final[0][:3] == appended[0]
        assert final[1][:len(appended[1])] == appended[1]
    finally:
        if before is not None:
            stop(before)
        if after is not None:
            stop(after)

from __future__ import annotations

import json
from http.client import HTTPConnection
from pathlib import Path

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.local_auth import LocalAuth
from apps.jarvis_api.local_server import create_server


def test_capabilities_endpoint_requires_paired_session_and_csrf_and_serves_live_schema(
    tmp_path: Path,
) -> None:
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir()
    service = AnalysisService(runtime_dir)
    auth = LocalAuth()
    secret = auth.pairing_secret
    server = create_server(service, port=0, auth=auth)
    host, port = server.server_address
    import threading

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = HTTPConnection(host, port, timeout=5)
        # Shared schema asset is allowlisted with strict JS MIME.
        conn.request("GET", "/live-schema.mjs", headers={"Host": f"{host}:{port}"})
        asset_res = conn.getresponse()
        body = asset_res.read()
        assert asset_res.status == 200
        assert asset_res.getheader("Content-Type") == "text/javascript; charset=utf-8"
        assert b"exactRecord" in body and b"adaptivePollDelay" in body

        # Unauthenticated capabilities request fails closed (401).
        conn.request(
            "GET",
            "/api/capabilities",
            headers={
                "Host": f"{host}:{port}",
                "Origin": f"http://{host}:{port}",
                "X-Jarvis-Client": "local-web-v1",
            },
        )
        unauth = conn.getresponse()
        unauth.read()
        assert unauth.status == 401

        # Pair session.
        conn.request(
            "POST",
            "/api/pair",
            body=json.dumps({"secret": secret}),
            headers={
                "Host": f"{host}:{port}",
                "Origin": f"http://{host}:{port}",
                "X-Jarvis-Client": "local-web-v1",
                "Content-Type": "application/json",
            },
        )
        pair_res = conn.getresponse()
        cookie = pair_res.getheader("Set-Cookie").split(";", 1)[0]
        session_data = json.loads(pair_res.read())
        assert pair_res.status == 200
        csrf = session_data["csrf_token"]

        # Paired without CSRF fails closed (403).
        conn.request(
            "GET",
            "/api/capabilities",
            headers={
                "Host": f"{host}:{port}",
                "Origin": f"http://{host}:{port}",
                "X-Jarvis-Client": "local-web-v1",
                "Cookie": cookie,
            },
        )
        no_csrf = conn.getresponse()
        no_csrf.read()
        assert no_csrf.status == 403

        # Paired with CSRF returns strict boolean capabilities only.
        conn.request(
            "GET",
            "/api/capabilities",
            headers={
                "Host": f"{host}:{port}",
                "Origin": f"http://{host}:{port}",
                "X-Jarvis-Client": "local-web-v1",
                "Cookie": cookie,
                "X-Jarvis-CSRF": csrf,
            },
        )
        cap_res = conn.getresponse()
        caps = json.loads(cap_res.read())
        assert cap_res.status == 200
        assert caps == {
            "schema_version": "jarvis-local-capabilities-v1",
            "generative": False,
            "conversation": False,
            "dialogue": False,
            "job_activity": False,
            "voice": False,
            "history": False,
            "agent_profiles": False,
        }

        # Root HTML injects capability flags and serves allowlisted /app-shell.css.
        conn.request("GET", "/", headers={"Host": f"{host}:{port}"})
        root_res = conn.getresponse()
        root_html = root_res.read().decode("utf-8")
        assert root_res.status == 200
        assert 'data-capabilities-known="true"' in root_html
        assert 'data-generative-enabled="false"' in root_html
        assert 'href="/app-shell.css"' in root_html

        conn.request("GET", "/app-shell.css", headers={"Host": f"{host}:{port}"})
        shell_css_res = conn.getresponse()
        shell_css = shell_css_res.read()
        assert shell_css_res.status == 200
        assert shell_css_res.getheader("Content-Type") == "text/css; charset=utf-8"
        assert b".app-shell-enabled" in shell_css

        # Cooperative cancel & SSE stream on an issued ticket.
        conn.request(
            "POST",
            "/api/tickets",
            body="{}",
            headers={
                "Host": f"{host}:{port}",
                "Origin": f"http://{host}:{port}",
                "X-Jarvis-Client": "local-web-v1",
                "Content-Type": "application/json",
                "Cookie": cookie,
                "X-Jarvis-CSRF": csrf,
            },
        )
        ticket_res = conn.getresponse()
        ticket_body = json.loads(ticket_res.read())
        assert ticket_res.status == 201
        ticket = ticket_body["ticket"]

        conn.request(
            "POST",
            f"/api/results/{ticket}/cancel",
            body="{}",
            headers={
                "Host": f"{host}:{port}",
                "Origin": f"http://{host}:{port}",
                "X-Jarvis-Client": "local-web-v1",
                "Content-Type": "application/json",
                "Cookie": cookie,
                "X-Jarvis-CSRF": csrf,
            },
        )
        cancel_res = conn.getresponse()
        cancel_data = json.loads(cancel_res.read())
        assert cancel_res.status == 200
        assert cancel_data["schema_version"] == "jarvis-local-cancel-v1"
        assert cancel_data["ticket"] == ticket
        assert cancel_data["cancel_signalled"] is True

        # SSE endpoint emits terminal done event for finalized ticket.
        conn.request(
            "GET",
            f"/api/results/{ticket}/events",
            headers={
                "Host": f"{host}:{port}",
                "Origin": f"http://{host}:{port}",
                "X-Jarvis-Client": "local-web-v1",
                "Cookie": cookie,
                "X-Jarvis-CSRF": csrf,
            },
        )
        sse_res = conn.getresponse()
        sse_body = sse_res.read().decode("utf-8")
        assert sse_res.status == 200
        assert sse_res.getheader("Content-Type") == "text/event-stream; charset=utf-8"
        assert "event: done" in sse_body
        assert ticket in sse_body
        conn.close()
    finally:
        server.shutdown()
        server.server_close()
        service.close()


def test_conversation_previews_endpoint_reads_first_turn_titles_safely(tmp_path: Path) -> None:
    import sqlite3
    import threading

    from apps.jarvis_api.conversation_workspace import ConversationWorkspace

    ws_dir = tmp_path / "workspace"
    workspace = ConversationWorkspace(ws_dir, authorized=True)
    service = AnalysisService(workspace.runtime_dir, conversation_workspace=workspace)
    auth = LocalAuth()
    server = create_server(service, port=0, auth=auth)
    host, port = server.server_address
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = HTTPConnection(host, port, timeout=5)
        conn.request(
            "POST",
            "/api/pair",
            body=json.dumps({"secret": auth.pairing_secret}),
            headers={
                "Host": f"{host}:{port}",
                "Origin": f"http://{host}:{port}",
                "X-Jarvis-Client": "local-web-v1",
                "Content-Type": "application/json",
            },
        )
        pair_res = conn.getresponse()
        cookie = pair_res.getheader("Set-Cookie").split(";", 1)[0]
        csrf = json.loads(pair_res.read())["csrf_token"]

        conn.request(
            "POST",
            "/api/conversations",
            body="{}",
            headers={
                "Host": f"{host}:{port}",
                "Origin": f"http://{host}:{port}",
                "X-Jarvis-Client": "local-web-v1",
                "Content-Type": "application/json",
                "Cookie": cookie,
                "X-Jarvis-CSRF": csrf,
            },
        )
        conv_res = conn.getresponse()
        conv_id = json.loads(conv_res.read())["conversation_id"]
        assert conv_res.status == 201

        # Empty memory.db yields clean empty previews map.
        conn.request(
            "GET",
            "/api/conversations/previews",
            headers={
                "Host": f"{host}:{port}",
                "Origin": f"http://{host}:{port}",
                "X-Jarvis-Client": "local-web-v1",
                "Cookie": cookie,
                "X-Jarvis-CSRF": csrf,
            },
        )
        empty_res = conn.getresponse()
        assert empty_res.status == 200
        assert json.loads(empty_res.read()) == {
            "schema_version": "jarvis-local-conversation-previews-v1",
            "previews": {},
        }

        # Populate a turn in memory.db and verify read-only preview extraction.
        from contextlib import closing

        session_ref = workspace.identity(conv_id).session_ref
        for db_name in ("memory.db", "events.db"):
            with closing(sqlite3.connect(workspace.runtime_dir / db_name)) as db:
                if db_name == "memory.db":
                    db.execute(
                        "CREATE TABLE interaction_turns ("
                        "session_id TEXT, request_content TEXT, response_text TEXT)"
                    )
                    db.execute(
                        "INSERT INTO interaction_turns VALUES (?, ?, ?)",
                        (session_ref, "Comparar   métricas de latência do piloto", "ok"),
                    )
                else:
                    db.execute("CREATE TABLE internal_events (event_name TEXT)")
                db.commit()
        conn.request(
            "GET",
            "/api/conversations/previews",
            headers={
                "Host": f"{host}:{port}",
                "Origin": f"http://{host}:{port}",
                "X-Jarvis-Client": "local-web-v1",
                "Cookie": cookie,
                "X-Jarvis-CSRF": csrf,
            },
        )
        filled_res = conn.getresponse()
        payload = json.loads(filled_res.read())
        assert filled_res.status == 200
        assert payload == {
            "schema_version": "jarvis-local-conversation-previews-v1",
            "previews": {conv_id: "Comparar métricas de latência do piloto"},
        }
        conn.close()
    finally:
        server.shutdown()
        server.server_close()
        service.close()

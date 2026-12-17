"""An HTTP session must still be live when a private agent asks for a tool."""

import json
from threading import Event, Thread

import pytest
from operational_service.adapters.local_report_reader import LocalReportReader
from test_local_web_http import Clock, pair, request
from test_private_agent_adaptive_history import QUESTION, QUOTE, create, host

from apps.jarvis_api.contracts import ADAPTIVE_DIALOGUE_SCHEMA, SESSION_SECONDS
from apps.jarvis_api.local_auth import LocalAuth
from apps.jarvis_api.local_server import create_server


@pytest.fixture
def private_chat(tmp_path):
    (tmp_path / "notes.txt").write_text(QUOTE, encoding="utf-8")
    (tmp_path / "missing.txt").write_text("Medição sintética: 7.", encoding="utf-8")
    clock = Clock()
    service, peer, local, studio = host(tmp_path, adaptive_agents=True, clock=clock)
    auth = LocalAuth(clock=clock)
    server = create_server(service, auth=auth)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    try:
        ctx = {"server": server, "auth": auth, "origin": f"http://127.0.0.1:{server.server_port}"}
        pair(ctx)
        owner = auth.authenticate(ctx["cookie"].split("=", 1)[1])
        selected = create(service, owner, "Lia")
        yield ctx, selected, clock, service, peer, local, studio
    finally:
        server.shutdown()
        server.server_close()
        service.close()
        thread.join(timeout=2)
        assert not thread.is_alive()


@pytest.mark.parametrize("case", ["normal", "expiry_get", "expiry_no_poll", "disconnect"])
def test_private_agent_stops_before_read_even_without_polling(private_chat, monkeypatch, case):
    ctx, selected, clock, service, peer, local, studio = private_chat
    started, release, failed = Event(), Event(), Event()
    reads = []
    read = LocalReportReader.read

    def observe(reader, resource, **options):
        reads.append(resource)
        return read(reader, resource, **options)

    def hold_first_call(payload, proposal):
        if not started.is_set():
            if proposal.get("kind") != "tool_call" or payload["observations"]:
                failed.set()
            started.set()
            if not release.wait(timeout=8):
                failed.set()

    peer.after = hold_first_call
    monkeypatch.setattr(LocalReportReader, "read", observe)
    clock.value += SESSION_SECONDS - 1
    consent = {"consent": True, "coverage": "all_authorized"}
    status, _, raw = request(ctx, "POST", "/api/dialogue-tickets", consent,
                             headers={"X-Jarvis-Conversation": selected})
    assert status == 201
    issued = json.loads(raw)
    assert issued["schema_version"] == ADAPTIVE_DIALOGUE_SCHEMA
    path = "/api/results/" + issued["ticket"]
    submit = consent | {"ticket": issued["ticket"], "query": QUESTION}
    try:
        assert request(ctx, "POST", "/api/dialogue", submit)[0] == 202
        assert started.wait(timeout=12) and not failed.is_set()
        assert not reads and len(peer.payloads) == 1
        if case == "disconnect":
            assert request(ctx, "POST", "/api/disconnect", {})[0] == 200
        elif case != "normal":
            clock.value += 2  # Session expired, ticket only two seconds old.
            if case == "expiry_get":
                assert request(ctx, "GET", path)[0] == 401
    finally:
        release.set()
    service._worker.join(timeout=20)
    assert not service._worker.is_alive() and not failed.is_set()
    assert local.application_turns_reserved == 0
    assert studio.application_turns_reserved == len(peer.payloads)
    status, _, raw = request(ctx, "GET", path)
    if case == "normal":
        assert status == 200 and json.loads(raw)["result"]["dialogue_tools_status"] == "completed"
        assert reads == ["documentation", "observability"] and len(peer.payloads) == 3
    else:
        assert status == 401 and json.loads(raw) == {"error_code": "session_refused"}
        assert not reads and len(peer.payloads) == 1

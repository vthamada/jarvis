"""Restricted review from paired HTTP to real Core and durable group receipt."""

import http.client
import json

import pytest
from test_group_chat_http import AGENT, GROUP, MESSAGE, OTHER, GroupService
from test_group_chat_review_once import REVIEW
from test_local_dialogue_tools_web import QUERY
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_web_group_chat_flow import open_service, replies

from apps.jarvis_api.group_chat_projection import public_reply_text
from apps.jarvis_api.local_server import LocalWebHandler

# Cross-client vector: first 16 bytes of SHA-256("jarvis-review-v1:" + KEY).
KEY = "d" * 32
RUN = "group-run-054c4a5bba709979fb4ce948027126fd"


def review(target=AGENT, parent=MESSAGE):
    return dict(content=REVIEW, recipient_ids=[target], consent=True,
                parent_message_id=parent, delegation_consent=True, review_key=KEY)


def test_only_group_message_route_accepts_exact_review_contract(running):
    service = GroupService()
    running["server"].analysis_service = service
    pair(running)
    service.calls.clear()
    path = f"/api/groups/{GROUP}/messages"
    body = review()
    assert request(running, "POST", path, body)[0] == 202
    assert service.calls[0][1][1:] == (GROUP, body)
    service.calls.clear()
    changes = [{"review_key": key} for key in (
        None, False, True, 1, [], {}, "", "d" * 31, "d" * 33, "D" * 32, "z" * 32, KEY + "\n",
    )] + [
        {"review_only": True}, {"coverage": "all_authorized"}, {"consent": 1},
        {"delegation_consent": False}, {"recipient_ids": []}, {"recipient_ids": [AGENT, OTHER]},
        {"recipient_ids": ["foreign"]}, {"recipient_ids": "not-a-list"},
        {"parent_message_id": None}, {"parent_message_id": "not-a-parent"},
    ]
    for change in changes:
        code, _, raw = request(running, "POST", path, body | change)
        assert code == 400 and json.loads(raw) == {"error_code": "request_invalid"}, change
    for field in body.keys() - {"review_key"}:
        missing = {k: v for k, v in body.items() if k != field}
        assert request(running, "POST", path, missing)[0] == 400
    assert request(running, "POST", path, body, headers={"X-Jarvis-CSRF": "0" * 64})[0] == 403
    assert request(running, "POST", "/api/tickets", {"review_key": KEY})[0] == 400
    assert not service.calls


def _http(ctx, method, url, body=None, status=200):
    code, headers, raw = request(ctx, method, url, body)
    assert code == status, raw
    assert headers["Cache-Control"] == "no-store"
    assert KEY.encode() not in raw
    return json.loads(raw)


def _join(service):
    service._worker.join(15)
    assert not service._worker.is_alive()


def test_lost_review_ack_get_and_post_recover_one_bound_receipt_after_restart(
    running, tmp_path, monkeypatch,
):
    root = tmp_path / "owned"
    service, profile, peer = open_service(root, maximum=5)
    running["server"].analysis_service = service
    try:
        pair(running)
        for name in ("Lia", "Raul"):
            agents = _http(running, "POST", "/api/agents", {
                "name": name, "role": "Review carefully.", "model_ref": "default",
            }, 201)["agents"]
        ids = {agent["name"]: agent["agent_id"] for agent in agents}
        group = _http(running, "POST", "/api/groups", {
            "title": "Restricted review", "agent_ids": list(ids.values()),
        }, 201)["groups"][0]["group_id"]
        chat = f"/api/groups/{group}/chat"
        post = f"/api/groups/{group}/messages"
        run_url = "/api/group-runs/" + RUN
        for content in (QUERY, "Minha cor favorita é turquesa."):
            issued = _http(running, "POST", post, dict(
                content=content, recipient_ids=[ids["Lia"]], consent=True,
                parent_message_id=None, delegation_consent=False,
            ), 202)
            _join(service)
            status = _http(running, "GET", "/api/group-runs/" + issued["run_id"])
            assert status["status"] == "completed"
        first, other = replies(_http(running, "GET", chat))
        body = review(ids["Raul"], first["message_id"])
        assert len(peer.payloads) == 4

        # Drop the actual HTTP response after server-side acceptance. The
        # browser has never received the run ID and must derive it from KEY.
        original = LocalWebHandler._reply

        def drop_ack(handler, status, *args, **kwargs):
            if handler.path == post and status == 202:
                handler.close_connection = True
                return
            return original(handler, status, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(LocalWebHandler, "_reply", drop_ack)
            with pytest.raises(http.client.RemoteDisconnected):
                request(running, "POST", post, body)
        _join(service)
        receipt = _http(running, "GET", run_url)
        assert receipt["status"] == "completed" and receipt["run_id"] == RUN
        assert receipt["recipient_ids"] == [ids["Raul"]]
        assert receipt["parent_message_id"] == first["message_id"]
        assert _http(running, "POST", post, body, 202) == receipt
        value = peer.payloads[-1]
        assert value["tools"] == [] and "history" not in value
        assert value["conversation_recall"]["records"] == []
        assert "turquesa" not in json.dumps(value)
        assert json.loads(value["agent_context"]["peer_context"]) == [
            {"speaker_agent_id": ids["Lia"],
             "content": public_reply_text(first["projection"]["result"])}
        ]
        page = _http(running, "GET", chat)
        assert len(replies(page)) == 3
        assert replies(page)[-1]["speaker_agent_id"] == ids["Raul"]
        for change in ({"content": "Revise novamente."}, {"recipient_ids": [ids["Lia"]]},
                       {"parent_message_id": other["message_id"]}):
            assert _http(running, "POST", post, body | change, 403) == {
                "error_code": "group_chat_refused",
            }
        assert _http(running, "GET", chat) == page
        assert len(peer.payloads) == profile.application_turns_reserved == 5
    finally:
        service.close()
    reopened, fresh, other_peer = open_service(root)
    running["server"].analysis_service = reopened
    try:
        assert _http(running, "GET", run_url) == receipt
        assert _http(running, "POST", post, body, 202) == receipt
        assert _http(running, "GET", chat) == page
        assert fresh.application_turns_reserved == 0 and not other_peer.payloads
    finally:
        reopened.close()

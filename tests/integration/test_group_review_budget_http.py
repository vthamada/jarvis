"""Only a fresh, pre-admission budget refusal can dismiss the pending review."""

import pytest
from test_group_review_http_receipt import RUN, _http, _join, review
from test_local_web_http import pair
from test_local_web_http import running as running
from test_web_group_chat_flow import open_service, replies, roster, send

from apps.jarvis_api.contracts import LocalWebRejected


def _setup(ctx, service):
    ctx["server"].analysis_service = service
    pair(ctx)
    owner = ctx["auth"].authenticate(ctx["cookie"].split("=", 1)[1])
    author, reviewer, group = roster(service, owner)
    _, page = send(service, owner, group, "@Pesquisador olá")
    parent, = replies(page)
    path = f"/api/groups/{group['group_id']}"
    return path, review(reviewer["agent_id"], parent["message_id"]), author["agent_id"]


def test_new_review_is_distinguished_from_stopped_profile_and_ordinary_chat(running, tmp_path):
    service, profile, peer = open_service(tmp_path / "owned", maximum=1)
    try:
        path, body, _ = _setup(running, service)
        before = _http(running, "GET", path + "/chat")
        post = path + "/messages"
        assert _http(running, "POST", post, body, 409) == {
            "error_code": "group_profile_unavailable",
        }
        ordinary = {key: value for key, value in body.items() if key != "review_key"}
        assert _http(running, "POST", post, ordinary, 409) == {
            "error_code": "conversation_unavailable",
        }
        profile.stop()
        assert _http(running, "POST", post, body, 409) == {
            "error_code": "conversation_unavailable",
        }
        assert _http(running, "GET", path + "/chat") == before
        assert len(peer.payloads) == profile.application_turns_reserved == 1
    finally:
        service.close()


def test_replay_beats_exhaustion_and_return_is_not_admitted(running, tmp_path):
    service, profile, peer = open_service(tmp_path / "owned", maximum=2)
    try:
        path, body, author = _setup(running, service)
        post = path + "/messages"
        _http(running, "POST", post, body, 202)
        _join(service)
        receipt = _http(running, "GET", "/api/group-runs/" + RUN)
        assert receipt["status"] == "completed"
        assert _http(running, "POST", post, body, 202) == receipt
        assert _http(running, "POST", post, body | {"content": "Outro."}, 403) == {
            "error_code": "group_chat_refused",
        }
        before = _http(running, "GET", path + "/chat")
        _, parent = replies(before)
        final = review(author, parent["message_id"]) | {
            "review_key": "1" * 32, "return_review": True,
        }
        assert _http(running, "POST", post, final, 409) == {
            "error_code": "group_profile_unavailable",
        }
        assert _http(running, "GET", path + "/chat") == before
        assert profile.application_turns_reserved == len(peer.payloads) == 2
    finally:
        service.close()


@pytest.mark.parametrize("stage", ["lookup", "after_admission"])
def test_uncertain_failure_is_never_reported_as_a_budget_refusal(
    running, tmp_path, monkeypatch, stage,
):
    service, profile, peer = open_service(tmp_path / "owned", maximum=1 if stage == "lookup" else 2)
    try:
        path, body, _ = _setup(running, service)

        def unavailable(*args, **kwargs):
            raise LocalWebRejected("conversation_unavailable")

        with monkeypatch.context() as patch:
            if stage == "lookup":
                patch.setattr(service._groups.coordinator, "chat_find_review", unavailable)
            else:
                patch.setattr(service._groups, "read", unavailable)
            assert _http(running, "POST", path + "/messages", body, 409) == {
                "error_code": "conversation_unavailable",
            }
        if stage == "after_admission":
            receipt = _http(running, "GET", "/api/group-runs/" + RUN)
            assert _http(running, "POST", path + "/messages", body, 202) == receipt
        assert profile.application_turns_reserved == len(peer.payloads) == 1
    finally:
        service.close()

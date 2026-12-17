"""HTTP admission, one scoped grant, and durable group coverage."""

import json

from test_adaptive_group_dialogue import OPEN, _host
from test_group_initial_send_http import KEY, RUN
from test_group_review_http_receipt import _http, _join
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_web_group_chat_flow import replies, roster


def test_group_report_switch_admits_only_one_explicit_profile(tmp_path, running):
    with _host(tmp_path) as (service, profile, peer):
        running["server"].analysis_service = service
        pair(running)
        owner = running["auth"].authenticate(running["cookie"].split("=", 1)[1])
        first, other, group = roster(service, owner)
        path = f"/api/groups/{group['group_id']}"
        post = path + "/messages"
        body = dict(content=OPEN, recipient_ids=[first["agent_id"]], consent=True,
                    parent_message_id=None, delegation_consent=False, send_key=KEY,
                    coverage="all_authorized")
        for change in ({"coverage": None}, {"coverage": ["documentation"]}, {"coverage": True},
                       {"coverage": "all"}, {"required_reports": ["documentation"]},
                       {"model": "other"}, {"recipient_ids": []}, {"recipient_ids": [
                           first["agent_id"], other["agent_id"]]}):
            assert request(running, "POST", post, body | change)[0] == 400
        unkeyed = {k: v for k, v in body.items() if k != "send_key"}
        assert request(running, "POST", post, unkeyed)[0] == 400
        assert not peer.payloads and not profile.application_turns_reserved
        assert not _http(running, "GET", path + "/chat")["messages"]
        code, _, raw = request(running, "POST", post, body)
        assert code == 202 and json.loads(raw)["run_id"] == RUN
        _join(service)
        receipt = _http(running, "GET", "/api/group-runs/" + RUN)
        assert receipt["status"] == "completed"
        assert _http(running, "POST", post, body, 202) == receipt
        reply, = replies(_http(running, "GET", path + "/chat"))
        assert reply["projection"]["result"]["dialogue_tools_observation_count"] == 2
        assert set(peer.payloads[0]["continuation"]["required_unread_resource_ids"]) == {
            "documentation", "observability",
        }
        assert len(peer.payloads) == profile.application_turns_reserved == 3
        assert request(running, path="/")[2].count(b'data-adaptive-groups="true"') == 1

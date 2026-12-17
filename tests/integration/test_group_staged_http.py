"""Stage selection is explicit and cannot widen the original admission."""

from test_group_chat_http import AGENT, GROUP, OTHER, SEND, GroupService
from test_local_web_http import pair, request
from test_local_web_http import running as running


def test_only_a_keyed_adaptive_multi_send_can_request_stages(running):
    service = GroupService()
    running["server"].analysis_service = service
    pair(running)
    service.calls.clear()
    url = f"/api/groups/{GROUP}/messages"
    staged = {**SEND, "content": "Uma opinião de cada vez.",
              "recipient_ids": [AGENT, OTHER], "send_key": "b" * 32, "staged": True}
    assert request(running, "POST", url, staged)[0] == 400
    service.adaptive_groups_enabled = True
    service.adaptive_dialogue_enabled = True
    for bad in (
        {"recipient_ids": []}, {"recipient_ids": [AGENT]}, {"recipient_ids": [AGENT, OTHER] * 2},
        {"staged": 1}, {"staged": False}, {"staged": None}, {"send_key": None},
        {"coverage": "all_authorized"}, {"review_key": "a" * 32}, {"consent": False},
        {"hours": 48}, {"paused": True}, {"delegation_consent": True},
    ):
        assert request(running, "POST", url, staged | bad)[0] == 400
    unkeyed = {k: v for k, v in staged.items() if k != "send_key"}
    assert request(running, "POST", url, unkeyed)[0] == 400
    assert not service.calls
    assert request(running, "POST", url, staged)[0] == 202
    assert len(service.calls) == 1
    assert service.calls[0][1][1:] == (GROUP, staged)

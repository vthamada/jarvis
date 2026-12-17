"""Protocol checks: no model accounts and no caller-controlled replacement messages."""

from test_group_chat_http import AGENT, GROUP, OTHER, RUN, GroupService
from test_local_web_http import pair, request
from test_local_web_http import running as running

URL = f"/api/groups/{GROUP}/runs/{RUN}/resume"
BODY = {"recipient_ids": [OTHER], "proof": "a" * 64, "consent": True}


class Plans(GroupService):
    adaptive_groups_enabled = True

    def group_resume_plan(self, identity, group_id, run_id):
        self._call("plan", identity, group_id, run_id)
        return {"proof": BODY["proof"]}

    def group_resume(self, identity, group_id, run_id, **body):
        self._call("resume", identity, group_id, run_id, body)
        return self.run_envelope()


def test_resume_requires_explicit_consent_session_csrf_and_exact_contract(running):
    api = Plans()
    running["server"].analysis_service = api
    pair(running)
    api.calls.clear()
    for method, body in (("GET", None), ("POST", BODY)):
        assert request(running, method, URL, body, headers={"X-Jarvis-CSRF": "0" * 64})[0] == 403
    for change in (
        {"proof": "A" * 64}, {"proof": "0" * 63}, {"proof": None}, {"consent": 1},
        {"consent": False}, {"content": "other"}, {"model": "other"}, {"recipient_ids": []},
        {"recipient_ids": [OTHER, OTHER]}, {"recipient_ids": [OTHER, AGENT, GROUP]},
        {"recipient_ids": [None]}, {"recipient_ids": OTHER}, {"max_calls": 12},
    ):
        assert request(running, "POST", URL, BODY | change)[0] == 400
    assert not api.calls
    assert request(running, "GET", URL)[0] == 200
    assert request(running, "POST", URL, BODY)[0] == 202
    assert [args[1:] for _, args in api.calls] == [(GROUP, RUN), (GROUP, RUN, BODY)]

"""A real process loss between two agents, then one explicit HTTP continuation."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from test_adaptive_group_dialogue import GREETING, _host
from test_group_review_http_receipt import _join
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_web_group_chat_flow import replies


def _crash():
    from test_durable_conversation_service import identity
    from test_group_send_once import root_message
    from test_web_group_chat_flow import roster

    with _host(Path(sys.argv[2]), maximum=2) as (service, profile, peer):
        user = identity("a")
        first, second, group = roster(service, user)
        agents = [first["agent_id"], second["agent_id"]]
        coordinator = service._group_chat(user).coordinator
        original = coordinator.chat_begin_recipient

        def dispatch(**kwargs):
            if kwargs["agent_id"] == agents[1]:
                assert len(peer.payloads) == profile.application_turns_reserved == 1
                print(json.dumps([group["group_id"], kwargs["run_id"], agents]), flush=True)
                # Only this dedicated fixture process exits. No explicit database cleanup.
                os._exit(73)
            return original(**kwargs)

        coordinator.chat_begin_recipient = dispatch
        service.group_send(user, **dict(root_message(group, agents), content=GREETING))
        _join(service)
        raise AssertionError("fixture did not reach the second recipient")


def test_reopen_actual_process_loss_and_resume_by_http(tmp_path, running):
    root = Path(__file__).resolve().parents[2]
    # The gate may use a base interpreter with dependencies supplied by
    # PYTHONPATH. Forward the actual test installation, not ambient paths.
    dependencies = Path(pytest.__file__).resolve().parents[1]
    worker = subprocess.run(
        [sys.executable, "-B", "-c",
         "import conftest,runpy; runpy.run_path('tests/integration/test_group_resume_crash.py',"
         "run_name='__main__')", "--checkpoint-child", str(tmp_path)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
             "PYTHONPATH": os.pathsep.join(map(str, (root / "tests/integration", root,
                                                     dependencies)))},
        cwd=root, capture_output=True, text=True, timeout=45, check=False,
    )
    assert worker.returncode == 73, worker.stderr[-600:]
    group_id, run_id, targets = json.loads(worker.stdout.splitlines()[-1])
    room = "/api/groups/" + group_id
    path = room + "/runs/" + run_id + "/resume"
    with _host(tmp_path, maximum=12) as (service, profile, peer):
        running["server"].analysis_service = service
        pair(running)
        code, headers, raw = request(running, "GET", path)
        assert code == 200 and headers["Cache-Control"] == "no-store"
        plan = json.loads(raw)
        assert plan["completed_ids"] == targets[:1] and plan["pending_ids"] == targets[1:]
        assert plan["remaining_calls"] == 1  # A new profile cannot reset this run.
        assert not peer.payloads
        body = {"recipient_ids": targets[1:], "proof": plan["proof"], "consent": True}
        assert request(running, "POST", path, body)[0] == 202
        _join(service)
        rejected = request(running, "POST", path, body)[0]
        assert rejected == 403
        code, _, raw = request(running, "GET", room + "/chat")
        assert code == 200
        page = json.loads(raw)
        receipt, = page["runs"]
        assert receipt["status"] == "completed" and receipt["run_id"] == run_id
        assert [row["speaker_agent_id"] for row in replies(page)] == targets
        assert len(peer.payloads) == profile.application_turns_reserved == 1
        assert peer.payloads[0]["agent_context"]["agent_id"] == targets[1]
        assert peer.payloads[0]["agent_context"]["peer_context"] == ""


if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--checkpoint-child":
    _crash()

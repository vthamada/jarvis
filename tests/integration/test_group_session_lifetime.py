"""Expiry between group recipients must stop the handoff without an HTTP poll."""

import json
from threading import Event

import pytest
from test_durable_conversation_service import identity
from test_group_provider_routing import dispatch, mixed, roster
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_web_group_chat_flow import replies

from apps.jarvis_api.contracts import SESSION_SECONDS, LocalWebRejected


def test_expiry_during_profile_selection_precedes_group_admission(tmp_path, running, monkeypatch):
    service, native, remote, local, peer = mixed(tmp_path)
    running["server"].analysis_service = service
    try:
        pair(running)
        owner = running["auth"].authenticate(running["cookie"].split("=", 1)[1])
        first, second, group = roster(service, owner)
        original = service._agent_consent

        def during_lookup(consent, ref):
            selected = original(consent, ref)
            if ref == second["model_ref"]:
                running["clock"].value += SESSION_SECONDS
            return selected

        monkeypatch.setattr(service, "_agent_consent", during_lookup)
        body = dispatch(group, [first["agent_id"], second["agent_id"]], "@Local @Remote olá")
        with pytest.raises(LocalWebRejected):
            service.group_send(owner, **body)
        assert service.group_chat(owner, group["group_id"])["messages"] == []
        assert not service._groups.jobs and not service._active
        assert native.application_turns_reserved == local.application_turns_reserved == 0
        assert not remote.payloads and not peer.payloads
    finally:
        service.close()


@pytest.mark.parametrize("expire", [False, True], ids=["valid", "expiry_no_poll"])
def test_group_session_fences_next_provider_and_persists_receipt(tmp_path, running, expire):
    service, native, remote, local, peer = mixed(tmp_path)
    running["server"].analysis_service = service
    entered, release, timed_out = Event(), Event(), Event()

    def hold_local_reply(_payload, _proposal):
        entered.set()
        if not release.wait(timeout=8):
            timed_out.set()

    peer.after = hold_local_reply
    try:
        pair(running)
        owner = running["auth"].authenticate(running["cookie"].split("=", 1)[1])
        first, second, group = roster(service, owner)
        recipients = [first["agent_id"], second["agent_id"]]
        body = dispatch(group, recipients, "@Local @Remote olá")
        group_id = body.pop("group_id")
        running["clock"].value += SESSION_SECONDS - 1
        status, _, raw = request(running, "POST", f"/api/groups/{group_id}/messages", body)
        assert status == 202
        run_id = json.loads(raw)["run_id"]
        assert entered.wait(timeout=12) and len(peer.payloads) == 1 and not remote.payloads
        if expire:
            running["clock"].value += 2
        # No request or explicit cancellation until the worker has exited.
        release.set()
        service._worker.join(timeout=20)
        assert not service._worker.is_alive() and not timed_out.is_set()
        assert local.application_turns_reserved == len(peer.payloads) == 1
        assert native.application_turns_reserved == len(remote.payloads) == (0 if expire else 1)
        code, _, raw = request(running, "GET", "/api/group-runs/" + run_id)
        if expire:
            assert code == 401 and json.loads(raw) == {"error_code": "session_refused"}
        else:
            assert code == 200 and json.loads(raw)["status"] == "completed"
    finally:
        release.set()
        service.close()

    # A different host must see a terminal SQLite receipt, never an orphan or retry.
    restored, native, remote, local, peer = mixed(tmp_path)
    try:
        fresh = identity("b")
        receipt = restored.group_run(fresh, run_id)
        assert receipt["recipient_ids"] == recipients
        expected = ("cancelled", "group_chat_cancelled") if expire else ("completed", None)
        assert (receipt["status"], receipt["error_code"]) == expected
        page = restored.group_chat(fresh, group_id)
        assert [row["speaker_agent_id"] for row in replies(page)] == ([] if expire else recipients)
        assert local.application_turns_reserved == native.application_turns_reserved == 0
        assert not peer.payloads and not remote.payloads
    finally:
        restored.close()

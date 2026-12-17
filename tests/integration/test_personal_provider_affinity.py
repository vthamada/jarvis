"""An unselected provider must never receive a different personal transcript."""
import pytest
from test_agent_provider_routes import service_at
from test_durable_conversation_service import ask, identity
from test_local_dialogue_tools_web import FOLLOW, GREETING

from apps.jarvis_api.contracts import LocalWebRejected


@pytest.mark.parametrize("first_remote", [True, False])
def test_switching_host_preserves_readback_but_not_permission_to_export(tmp_path, first_remote):
    owner = identity("f")
    first, _, _ = service_at(tmp_path, remote=first_remote)
    try:
        ask(first, owner, GREETING)
        key = first.conversation_list(owner)["selected_conversation_id"]
    finally:
        first.close()

    other, cloud, peer = service_at(tmp_path, remote=not first_remote)
    try:
        assert other.conversation_turns(owner, key)["turns"][0]["result"]["query"] == GREETING
        with pytest.raises(LocalWebRejected, match="conversation_unavailable"):
            other.issue_dialogue_ticket(owner, consent=True)
        assert not peer.payloads and not cloud.payloads
        assert other.conversation_create(owner)["conversation_id"] != key
        ask(other, owner, FOLLOW)
        # This fixture always reads the one offered source in adaptive personal
        # mode, unlike the legacy native dialogue fixture which replies directly.
        assert (len(peer.payloads), len(cloud.payloads)) == ((2, 0) if first_remote else (0, 1))
        assert not (peer.payloads or cloud.payloads)[0]["conversation_recall"]["records"]
    finally:
        other.close()

    restored, cloud, peer = service_at(tmp_path, remote=first_remote)
    try:
        restored.conversation_select(owner, key)
        ask(restored, owner, FOLLOW)
        assert (len(peer.payloads), len(cloud.payloads)) == ((0, 1) if first_remote else (2, 0))
        records = (peer.payloads or cloud.payloads)[0]["conversation_recall"]["records"]
        assert any(row["content"] == GREETING for row in records)
    finally:
        restored.close()


def test_mixed_host_never_adopts_personal_history_without_a_destination(tmp_path):
    service, cloud, peer = service_at(tmp_path)
    try:
        unbound = service._workspace.create()
        owner = identity("e")
        with pytest.raises(LocalWebRejected, match="conversation_unavailable"):
            service.issue_dialogue_ticket(owner, consent=True)
        assert service.conversation_list(owner)["selected_conversation_id"] == unbound
        assert not peer.payloads and not cloud.payloads
    finally:
        service.close()


def test_bound_native_personal_chat_refuses_another_account(tmp_path):
    service, cloud, peer = service_at(tmp_path)
    try:
        owner = identity("e")
        service._workspace.create(destination="codex-native:" + "b" * 64)
        with pytest.raises(LocalWebRejected, match="conversation_unavailable"):
            service.issue_dialogue_ticket(owner, consent=True)
        assert not peer.payloads and not cloud.payloads
    finally:
        service.close()

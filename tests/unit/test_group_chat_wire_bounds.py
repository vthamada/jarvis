"""Read DTOs retain one canonical copy and refuse phantom running jobs."""

import json
from types import SimpleNamespace

from apps.jarvis_api.group_chat_service import GroupChatService, _Run


def test_projected_large_unicode_frame_retains_one_full_canonical_copy():
    service = GroupChatService.__new__(GroupChatService)
    canonical = "😀" * 131072
    row = {"message_id": "chat-message-" + "a" * 32, "speaker_agent_id": "agent-" + "b" * 32,
           "content": canonical, "created_at": "2026-11-15T12:00:00+00:00",
           "request_id": "web-request-" + "c" * 32,
           "run_id": "group-run-" + "d" * 32, "parent_message_id": None}
    projection = {"result": {"response_text": canonical}}
    frame = service._frame(row, projection=projection)
    assert frame["content"] is None
    page = {"messages": [frame], "next_cursor": None}
    service._bounded_page(page, ["1"])
    encoded = json.dumps(page, ensure_ascii=True).encode("ascii")
    assert len(encoded) < 1900000
    assert frame["projection"]["result"]["response_text"] == canonical
    assert len(canonical) == 131072  # No string slicing or normalized replacement.


def test_orphan_run_never_claims_an_active_worker():
    service = GroupChatService.__new__(GroupChatService)
    service.host_id = "group-host-a"
    service.analysis = SimpleNamespace(_active=None)
    row = {"run_id": "group-run-" + "a" * 32, "host_id": service.host_id,
           "status": "running", "error_code": None, "recipient_ids": [],
           "parent_message_id": None}
    service.jobs = {row["run_id"]: _Run(None, row, (), "", 0, {})}
    assert service._view_run(row)["status"] == "unknown"
    service.analysis._active = row["run_id"]
    assert service._view_run(row)["status"] == "running"

"""Host-supplied obligations are visible only within the authorized catalog."""

import json

import pytest
from test_adaptive_harness import BOTH, DOC, OBS, _reopen, _turn


@pytest.mark.parametrize("required", [(), (DOC,), (OBS, DOC)])
def test_same_request_distinguishes_optional_and_required_second_read(tmp_path, required):
    core, req, peer, reads = _turn(tmp_path, required=required, query="Faça uma síntese.")
    response = core.handle_input(req)
    meta, count = _reopen(tmp_path, response)
    assert meta["model_tool_loop_status"] == "completed"
    assert count == 2 and reads == list(BOTH)
    first, second, last = [p["continuation"] for p in peer.payloads]
    assert first["required_unread_resource_ids"] == [k for k in BOTH if k in required]
    if OBS in required:
        assert second["required_unread_resource_ids"] == [OBS]
        assert second["allowed_response_kinds"] == ["tool_call"]
        assert second["suggested_next_action"] == "read_unread_report"
    else:
        assert not second["required_unread_resource_ids"]
        assert second["allowed_response_kinds"] == ["tool_call", "final"]
    assert last["required_unread_resource_ids"] == []
    assert last["allowed_response_kinds"] == ["final"]


def test_missing_authority_does_not_disclose_identifier_or_consume_optional_read(tmp_path):
    core, req, peer, reads = _turn(tmp_path, required=(DOC, "secret-other-file"))
    response = core.handle_input(req)
    meta, count = _reopen(tmp_path, response)
    assert meta["model_tool_loop_status"] == "partial"
    assert count == 1 and reads == [DOC]
    assert "secret-other-file" not in json.dumps(peer.payloads) + response.response_text
    assert len(peer.payloads) == 1
    assert "13 reviewed items" in response.response_text


def test_no_required_source_visible_never_spends_an_optional_read(tmp_path):
    core, req, peer, reads = _turn(tmp_path, required=("restricted-report",))
    response = core.handle_input(req)
    meta, count = _reopen(tmp_path, response)
    assert meta["model_tool_loop_status"] == "refused"
    assert meta["model_tool_loop_error_code"] == "observation_required"
    assert not reads and not peer.payloads and count == 0
    assert "restricted-report" not in response.response_text

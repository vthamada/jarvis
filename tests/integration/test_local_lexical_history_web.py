"""HTTP consent -> same Core/store -> lexical recall -> tools -> empty control."""

import json

from test_local_dialogue_tools_web import configured, turn
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_query_aware_dialogue_history import FACT, QUERY, seed

from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration
from apps.jarvis_console.voice_pilot import _isolated_core


def test_http_distant_memory_tools_followup_get_and_no_history_control(running, tmp_path):
    root = tmp_path / "shared-core"
    core = _isolated_core(root)
    service, profile, peer, factories = configured(
        tmp_path / "lexical", core=core, maximum=5, lexical=True,
    )
    running["server"].analysis_service = service
    _, identity = pair(running)
    control = None
    try:
        # Canonical subject identity is host-private, not exposed by pairing.
        turn(running, "Olá, JARVIS!")
        first = core.memory_service.repository.fetch_recent_turns(identity["session_ref"], 1)[0]
        originals = seed(core.memory_service.repository, subject=first.user_id,
                         session=identity["session_ref"])
        _, report = turn(running,
                         "Compare documentation and observability pilot reports for Aurora.")
        assert report["dialogue_tools_reply_kind"] == "report_analysis"
        assert report["dialogue_tools_observation_count"] == 2
        assert "Safira" in report["response_text"]
        ticket, recalled = turn(running, QUERY)
        assert recalled["dialogue_tools_reply_kind"] == "dialogue"
        assert "Safira" in dialogue_tools_narration(recalled)
        assert profile.application_turns_reserved == len(peer.payloads) == 5
        assert factories == [True]
        code, _, raw = request(running, "GET", "/api/results/" + ticket)
        assert code == 200 and json.loads(raw)["result"] == recalled
        assert len(peer.payloads) == 5  # Recovering a ticket does not infer again.
        service._worker.join(timeout=2)
        control, native, other, _ = configured(
            tmp_path / "control", core=core, history=False, maximum=1,
        )
        running["server"].analysis_service = control
        _, empty = turn(running, QUERY)
        assert "Safira" not in dialogue_tools_narration(empty)
        assert native.application_turns_reserved == len(other.payloads) == 1
        assert other.payloads[0]["conversation_recall"]["records"] == []
        assert FACT not in json.dumps(other.payloads[0], ensure_ascii=False)
        assert control._core is service._core is core
        rows = core.memory_service.repository.fetch_recent_turns(identity["session_ref"], 100)
        assert len(rows) == 16 and rows[:12] == originals
        restarted = _isolated_core(root)
        assert restarted.memory_service.repository.fetch_recent_turns(
            identity["session_ref"], 100,
        ) == rows
    finally:
        service.close()
        if control is not None:
            control.close()


def test_browser_cannot_enable_wider_history_in_ticket_payload(running, tmp_path):
    service, profile, peer, factories = configured(tmp_path)
    running["server"].analysis_service = service
    pair(running)
    try:
        code, _, _ = request(running, "POST", "/api/dialogue-tickets",
                             {"consent": True, "include_lexical_history": True})
        assert code == 400
        assert profile.application_turns_reserved == 0
        assert peer.payloads == factories == []
    finally:
        service.close()

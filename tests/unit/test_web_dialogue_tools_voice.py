"""Speech remains ticket-owned for either natural reply branch."""

import pytest
from test_dialogue_tools_projection import ANALYSIS, REPLY, case
from test_web_voice_service import IDENTITY, TICKET, Analysis, finish, pcm_wav
from test_web_voice_service import voice_factory as voice_factory

from apps.jarvis_api.contracts import DIALOGUE_TOOLS_SCHEMA, LocalWebRejected


def analysis(kind="report_analysis"):
    value = Analysis()
    value.result["schema_version"] = DIALOGUE_TOOLS_SCHEMA
    value.result["result"] = case(kind)[0]
    return value


@pytest.mark.parametrize("kind,text", [("dialogue", REPLY), ("report_analysis", ANALYSIS)])
def test_exact_ticket_reply_without_technical_prefix(voice_factory, kind, text):
    spoken = []
    source = analysis(kind)
    service, _ = voice_factory(
        analysis=source, synthesizer=lambda value, _cancelled: spoken.append(value) or pcm_wav(),
    )
    finished = finish(service, service.start_speech(IDENTITY, TICKET, consent=True))
    assert finished["status"] == "completed"
    assert spoken == [text] and len(source.lookups) == 1
    assert [row[2] for row in source.events] == ["requested", "finished"]


@pytest.mark.parametrize("change", [
    {"dialogue_tools_status": "not_completed"}, {"dialogue_tools_reply_kind": "dialogue"},
    {"dialogue_tools_observation_count": True}, {"dialogue_tools_reply_characters": 0},
    {"governance_decision": "allow_with_conditions"}, {"extra": True},
])
def test_invalid_tool_dialogue_never_falls_back_to_full_final(voice_factory, change):
    source, spoken = analysis(), []
    source.result["result"].update(change)
    service, _ = voice_factory(
        analysis=source, synthesizer=lambda value, _cancelled: spoken.append(value) or pcm_wav(),
    )
    with pytest.raises(LocalWebRejected, match="voice_ticket_refused"):
        service.start_speech(IDENTITY, TICKET, consent=True)
    assert spoken == [] and source.events == []

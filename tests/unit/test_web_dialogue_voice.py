"""Dialogue narration uses the persisted server result, never browser text."""

import pytest
from synthesis_engine.generative_analysis import _literal
from test_web_voice_service import IDENTITY, TICKET, Analysis, finish, pcm_wav
from test_web_voice_service import voice_factory as voice_factory

from apps.jarvis_api.contracts import DIALOGUE_SCHEMA, LocalWebRejected
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER

REPLY = "Estou aqui para conversar. Café e planejamento, sem pressa."
RECALL = "Não identifiquei uma declaração sua para responder a essa parte; não sei."


def dialogue_result():
    analysis = Analysis()
    analysis.result["schema_version"] = DIALOGUE_SCHEMA
    analysis.result["result"].update(
        intent="general_assistance",
        response_text="Final soberana.\n\n"
        + GENERATIVE_ANALYSIS_MARKER
        + "Dialogue reply: "
        + _literal(REPLY)
        + "\nConversation recall: "
        + _literal(RECALL)
        + "\nScope: conversation_only; no tools or external actions.",
        dialogue_status="completed",
        dialogue_error_code=None,
        dialogue_evidence_mode="injected_transport",
        dialogue_reply_characters=len(REPLY),
        dialogue_recall_characters=len(RECALL),
    )
    return analysis


def test_speech_reads_only_exact_dialogue_reply(voice_factory):
    analysis, spoken = dialogue_result(), []
    service, _ = voice_factory(
        analysis=analysis, synthesizer=lambda text, _cancelled: spoken.append(text) or pcm_wav()
    )
    job = service.start_speech(IDENTITY, TICKET, consent=True)
    assert finish(service, job)["status"] == "completed"
    assert spoken == [REPLY]
    assert len(analysis.lookups) == 1
    assert [event[2] for event in analysis.events] == ["requested", "finished"]


@pytest.mark.parametrize(
    "change",
    [
        {"dialogue_status": "not_completed"},
        {"dialogue_reply_characters": 1},
        {"dialogue_evidence_mode": "fixture"},
        {"intent": "analysis"},
        {"response_text": "A final has no validated dialogue."},
        {"extra": True},
        {"dialogue_error_code": "private"},
        {"governance_decision": "allow_with_conditions"},
    ],
)
def test_invalid_dialogue_never_falls_back_to_technical_narration(voice_factory, change):
    analysis, spoken = dialogue_result(), []
    analysis.result["result"].update(change)
    service, _ = voice_factory(
        analysis=analysis, synthesizer=lambda text, _cancelled: spoken.append(text) or pcm_wav()
    )
    with pytest.raises(LocalWebRejected) as error:
        service.start_speech(IDENTITY, TICKET, consent=True)
    assert error.value.code == "voice_ticket_refused"
    assert spoken == [] and analysis.events == []


def test_long_canonical_prefix_does_not_expand_spoken_reply(voice_factory):
    analysis, spoken = dialogue_result(), []
    analysis.result["result"]["response_text"] = (
        "Contexto. " * 800 + analysis.result["result"]["response_text"]
    )
    service, _ = voice_factory(
        analysis=analysis, synthesizer=lambda text, _cancelled: spoken.append(text) or pcm_wav()
    )
    assert (
        finish(service, service.start_speech(IDENTITY, TICKET, consent=True))["status"]
        == "completed"
    )
    assert spoken == [REPLY]

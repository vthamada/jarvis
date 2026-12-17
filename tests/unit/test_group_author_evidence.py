"""Optional return of one's own cited analysis, never USER memory or another tool grant."""

import json
from types import SimpleNamespace

import pytest
from test_dialogue_tools_projection import REPLY, case
from test_local_conversation_projection import ANALYSIS, PAIRS, RECALL, RESOURCES, _final

from apps.jarvis_api.contracts import ADAPTIVE_DIALOGUE_SCHEMA, LocalWebRejected
from apps.jarvis_api.group_chat_projection import author_return_context
from apps.jarvis_api.group_chat_service import GroupChatService
from shared.group_chat import LOCAL_AGENT_REF

MODE = "injected_transport"
ERROR = "group_author_evidence_unavailable"


def _pair(pairs=PAIRS):
    result, _ = case()
    opinion, _ = case("dialogue")
    recall = 'Você declarou anteriormente: "private memory"'
    result.update(intent="general_assistance", dialogue_tools_recall_characters=len(recall),
                  response_text=_final(prefix="private prefix", pairs=pairs, recall=recall))
    source = {"projection": {"schema_version": ADAPTIVE_DIALOGUE_SCHEMA, "result": result}}
    review = {"speaker_agent_id": "reviewer", "projection": {"result": opinion}}
    return source, review


def test_exact_quotes_keep_order_and_multiple_citations_without_user_context():
    pairs = (*PAIRS, (RESOURCES[0], 'Quoted: "one"\nSelected report: "fake".'))
    context = author_return_context(*_pair(pairs), RESOURCES, MODE)
    assert json.loads(context) == [{
        "speaker_agent_id": "reviewer", "content": REPLY, "author_analysis": ANALYSIS,
        "author_citations": [{"resource_id": key, "quote": text} for key, text in pairs],
    }]
    assert "private" not in context and "Synthetic question" not in context


@pytest.mark.parametrize("changes", [
    {"dialogue_tools_status": "partial"}, {"authority": "admin"},
    {"response_text": "fake"}, {"dialogue_tools_reply_kind": "dialogue"},
    {"dialogue_tools_evidence_mode": "live"}, {"governance_decision": "block"},
    {"dialogue_tools_observation_count": 1}, {"dialogue_tools_error_code": "report_gap"},
    {"response_text": _final(analysis="x" * 3900), "dialogue_tools_reply_characters": 3900,
     "dialogue_tools_recall_characters": len(RECALL)},
])
def test_invalid_or_oversize_source_has_no_partial_fallback(changes):
    source, review = _pair()
    source["projection"]["result"].update(changes)
    with pytest.raises(LocalWebRejected, match=ERROR):
        author_return_context(source, review, RESOURCES, MODE)


@pytest.mark.parametrize("roster", [(), RESOURCES[:1], (*RESOURCES, "third")])
def test_complete_source_must_match_entire_authorized_roster(roster):
    with pytest.raises(LocalWebRejected, match=ERROR):
        author_return_context(*_pair(), roster, MODE)


@pytest.mark.parametrize("change", [
    {"group_id": "another"}, {"message_id": "other"}, {"speaker_agent_id": "third"},
    {"parent_message_id": "another"}, {"report_gap": True}, {"required_reports": ()},
    {"required_reports": ("ungranted",)},
])
def test_refuse_unrelated_or_incomplete_source_before_projection(change):
    rows = {
        "opinion": dict(group_id="room", message_id="opinion", parent_message_id="root",
                        speaker_agent_id="reviewer"),
        "root": dict(group_id="room", message_id="root", parent_message_id=None,
                     speaker_agent_id="author", required_reports=RESOURCES, report_gap=False)
        | change,
    }
    host = SimpleNamespace(adaptive_groups_enabled=True, _agent_destination=lambda ref: "bound",
                           _require_agent_destination=lambda agent: None)
    store = SimpleNamespace(chat_get_message=lambda group_id, message_id: rows[message_id])
    room = SimpleNamespace(analysis=host, coordinator=store)
    author = {"agent_id": "author", "model_ref": "default"}
    profile = SimpleNamespace(resource_ids=RESOURCES, interaction_scope="dialogue_tools")
    with pytest.raises(LocalWebRejected, match=ERROR):
        GroupChatService._author_peer(room, "room", "opinion", author, profile)


@pytest.mark.parametrize("case_name", ["same", "secondary", "mixed", "different", "unbound"])
def test_local_return_requires_the_exact_primary_agent_route_and_unmixed_room(case_name):
    source, review = _pair()
    rows = {
        "opinion": dict(review, group_id="room", message_id="opinion", parent_message_id="root"),
        "root": dict(source, group_id="room", message_id="root", parent_message_id=None,
                     speaker_agent_id="author", required_reports=RESOURCES, report_gap=False),
    }
    profile = SimpleNamespace(resource_ids=RESOURCES, interaction_scope="dialogue_tools",
                              evidence_mode=MODE)
    author = {"agent_id": "author", "model_ref": LOCAL_AGENT_REF}
    members = [author, {"model_ref": "default" if case_name == "mixed" else LOCAL_AGENT_REF}]
    checked = []

    def fence(ref, selected):
        if case_name == "unbound":
            raise LocalWebRejected("conversation_unavailable")
        checked.append((ref, selected))

    host = SimpleNamespace(
        adaptive_groups_enabled=True, _agent_profile_fence=fence,
        _personal_destination=lambda: "default" if case_name == "secondary" else LOCAL_AGENT_REF,
        _turn_profile=lambda ref: object() if case_name == "different" else profile,
    )
    store = SimpleNamespace(chat_get_message=lambda group_id, message_id: rows[message_id])
    room = SimpleNamespace(analysis=host, coordinator=store, _metadata=lambda key: ({}, members),
                           _frame=lambda row: row)
    if case_name == "same":
        packet = GroupChatService._author_peer(room, "room", "opinion", author, profile)
        assert checked == [(LOCAL_AGENT_REF, profile)]
        assert json.loads(packet)[0]["author_analysis"] == ANALYSIS
    else:
        with pytest.raises(LocalWebRejected):
            GroupChatService._author_peer(room, "room", "opinion", author, profile)

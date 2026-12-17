"""Native enrollment to durable dialogue; no process, login or remote provider."""

import hashlib
import json
from functools import partial

import pytest
from test_adaptive_web import ask
from test_durable_conversation_service import identity
from test_local_dialogue_tools_web import FOLLOW, GREETING, NativeMixedPeer

from apps.jarvis_api import native_conversation_profile as native
from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration
from apps.jarvis_console import native_setup
from tests.unit.test_native_setup import ENROLL, fake_sessions
from tests.unit.test_native_setup import lab as lab

REPORT = "Documentation has 19 reviewed items."
QUESTION = "Analyze the documentation pilot report."


def _open(private, monkeypatch):
    def reply_without_a_read(payload, proposal):
        if payload["query"] in (GREETING, FOLLOW):
            records = payload["conversation_recall"]["records"]
            recall = dict(status="not_found", value=None, source_id=None, quote=None)
            if records:
                first = next(row for row in records if row["speaker"] == "user")
                recall = dict(status="found", value=first["content"],
                              source_id=first["source_id"], quote=first["content"])
            proposal.clear()
            proposal.update(kind="reply", reply="Olá!", recall=recall)

    peer = NativeMixedPeer(after=reply_without_a_read, report_recall=False)
    # Keep the actual file parser, constructor, account binding and profile fences.
    # Add only a synthetic inference port at load time, never a live fallback.
    constructor = partial(native.NativeConversationProfile, port_factory=lambda: peer)
    with monkeypatch.context() as patch:
        patch.setattr(native, "NativeConversationProfile", constructor)
        profile = native.load_native_conversation_profile(
            private / "conversation-v2.json", native_setup.ROOT,
        )
    assert profile.evidence_mode == "injected_transport"
    assert profile.interaction_scope == "dialogue_tools"
    assert profile.resource_ids == ("documentation",)
    path = private / "workspace"
    workspace = ConversationWorkspace(path, authorized=True)
    service = AnalysisService(workspace.runtime_dir, conversation_profile=profile,
                              conversation_workspace=workspace, adaptive_dialogue=True)
    return service, profile, peer


def test_enroll_then_adaptive_dialogue_with_restart_and_scoped_recall(lab, monkeypatch):
    private, args, _ = lab
    binding = "b" * 64
    sessions = fake_sessions(monkeypatch, [binding, binding])
    assert native_setup.main(["prepare", *args]) == 0
    assert native_setup.main(["connect", *args]) == 0
    report = private / "jarvis-reports" / "documentation.txt"
    report.parent.mkdir()
    report.write_text(REPORT, encoding="utf-8")
    options = ENROLL.copy()
    options[options.index("--turns") + 1] = "3"
    assert native_setup.main([
        "enroll", *args, *options, "--history", "lexical", "--acknowledge-history-egress",
        "--report", "documentation", "--acknowledge-report-egress",
    ]) == 0
    output = private / "conversation-v2.json"
    original = output.read_bytes()
    assert json.loads(original)["schema_version"] == "jarvis-native-conversation-profile-v3"
    first, profile, peer = _open(private, monkeypatch)
    owner = identity("a")
    try:
        greeting_ticket, greeting = ask(first, owner, query=GREETING)
        assert greeting["dialogue_tools_reply_kind"] == "dialogue"
        assert greeting["dialogue_tools_observation_count"] == 0
        assert len(peer.payloads) == 1 and peer.payloads[0]["observations"] == []
        issued = first.issue_dialogue_ticket(owner, consent=True, all_reports=True)
        report_ticket = issued["ticket"]
        first.submit_dialogue(owner, report_ticket, QUESTION, consent=True, all_reports=True)
        first._worker.join(15)
        envelope = first.get_result(owner, report_ticket)
        assert envelope["status"] == "completed", envelope
        answer = envelope["result"]
        assert answer["dialogue_tools_status"] == "completed"
        assert answer["dialogue_tools_reply_kind"] == "report_analysis"
        assert answer["dialogue_tools_observation_count"] == 1
        assert REPORT in dialogue_tools_narration(answer, adaptive=True)
        assert peer.payloads[1]["continuation"]["unread_resource_ids"] == ["documentation"]
        observed, = peer.payloads[2]["observations"]
        assert observed["resource_id"] == "documentation" and observed["text"] == REPORT
        # Receipt reads after exhaustion cannot trigger a second inference.
        assert first.get_result(owner, report_ticket)["result"] == answer
        with pytest.raises(LocalWebRejected, match="conversation_unavailable"):
            first.issue_dialogue_ticket(owner, consent=True)
        assert profile.application_turns_reserved == len(peer.payloads) == 3
        conversation = first.conversation_list(owner)["selected_conversation_id"]
        archive = first.conversation_turns(owner, conversation)
        assert [row["request_ref"] for row in archive["turns"]] == [
            greeting_ticket, report_ticket,
        ]
    finally:
        first.close()

    # Budgets are per host instance. A new browser identity can browse the
    # same local workspace, not resubmit the old host's completed ticket.
    second, fresh, peer = _open(private, monkeypatch)
    owner = identity("c")
    try:
        assert second.conversation_turns(owner, conversation) == archive
        with pytest.raises(LocalWebRejected, match="analysis_ticket_refused"):
            second.get_result(owner, report_ticket)
        assert fresh.application_turns_reserved == 0 and not peer.payloads
        recall_ticket, recalled = ask(second, owner, query=FOLLOW)
        assert GREETING in dialogue_tools_narration(recalled, adaptive=True)
        assert REPORT not in json.dumps(peer.payloads[0])
        events = second._core.observability_service.repository
        read_events = events.list_events(request_id=report_ticket, limit=200)
        names = [event.event_name for event in read_events]
        assert names.count("model_tool_loop_tool_observed") == 1
        assert names.count("model_tool_loop_governance_checked") == 1
        assert names.index("model_tool_loop_governance_checked") < names.index(
            "model_tool_loop_tool_observed"
        )
        grant = read_events[names.index("model_tool_loop_governance_checked")].payload
        receipt = read_events[names.index("model_tool_loop_tool_observed")].payload
        assert grant["decision"] == "allow" and grant["tool"] == "read_local_report"
        assert receipt["fingerprint"] == grant["call_fingerprint"]
        assert receipt["text_sha256"] == hashlib.sha256(REPORT.encode()).hexdigest()
        assert names.count("memory_recorded") == 1 and "operation_dispatched" not in names
        selection, = events.list_events(
            request_id=recall_ticket, event_names=("model_tool_loop_history_selected",),
        )
        assert selection.payload["history_strategy"] == "bounded_lexical_user_v1"
        control = second.conversation_create(owner)["conversation_id"]
        assert control != conversation
        control_ticket, unknown = ask(second, owner, query=FOLLOW)
        assert dialogue_tools_narration(unknown, adaptive=True).startswith("Não sei")
        assert peer.payloads[-1]["conversation_recall"]["records"] == []
        assert GREETING not in json.dumps(peer.payloads[-1], ensure_ascii=False)
        assert fresh.application_turns_reserved == len(peer.payloads) == 2
        for ticket in (greeting_ticket, recall_ticket, control_ticket):
            assert not events.list_events(
                request_id=ticket, event_names=("model_tool_loop_tool_observed",),
            )
    finally:
        second.close()
    assert sessions == [(key, ["start", "account", "close"]) for key in (None, binding)]
    assert output.read_bytes() == original

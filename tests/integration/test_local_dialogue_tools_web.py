"""HTTP -> Core -> selected report reader -> continuation -> persistent USER recall.

Real HTTP/Core/SQLite/files; scripted provider solely at its inference boundary.
"""

import json
import time
from dataclasses import replace

import pytest
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_natural_dialogue_tools_core import GREETING, QUERY, MixedPeer

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.contracts import DIALOGUE_TOOLS_SCHEMA
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration
from apps.jarvis_api.native_conversation_profile import MODEL, PROVIDER, NativeConversationProfile
from apps.jarvis_console.voice_pilot import _isolated_core

FOLLOW = "Qual foi a frase exata que eu disse antes nesta conversa?"


class NativeMixedPeer(MixedPeer):
    provider_id, evidence_mode = PROVIDER, "injected_transport"

    def __init__(self, after=None, bad=None, *, report_recall=True):
        super().__init__(after=after, bad=bad)
        self.report_recall = report_recall

    def infer(self, value, *, cancellation=None):
        result = super().infer(value, cancellation=cancellation)
        proposal = json.loads(result.text)
        if proposal["kind"] == "reply":
            recalled = proposal["recall"]
            if recalled["status"] == "found":
                proposal["reply"] = "Sua primeira frase foi: " + recalled["value"]
            elif FOLLOW in value.messages[0].content:
                proposal["reply"] = "Não sei: não recebi uma declaração anterior."
            else:
                proposal["reply"] = "Olá. Como posso ajudar?"
        elif proposal["kind"] == "final" and not self.report_recall and self.bad is None:
            proposal["recall"] = {"status": "not_found", "value": None,
                                  "source_id": None, "quote": None}
        return replace(result, text=json.dumps(proposal), provider_id=PROVIDER,
                       evidence_mode=self.evidence_mode)


def configured(tmp_path, *, history=True, maximum=6, peer=None, core=None, lexical=False):
    peer, factories = peer or NativeMixedPeer(), []
    paths = {name: tmp_path / (name + ".txt") for name in ("documentation", "observability")}
    tmp_path.mkdir(parents=True, exist_ok=True)
    paths["documentation"].write_text("Documentation has 13 reviewed items.", encoding="utf-8")
    paths["observability"].write_text("Observability p95 is 170ms.", encoding="utf-8")

    def factory():
        factories.append(True)
        return peer

    profile = NativeConversationProfile(
        authorized=True, model=MODEL, executable=tmp_path / "unopened-codex.exe",
        profile_dir=tmp_path / "unopened-account", runtime_parent=tmp_path / "native-runtimes",
        model_catalog=tmp_path / "unopened-catalog.json", account_binding_sha256="a" * 64,
        reports=paths, interaction_scope="dialogue_tools", timeout_seconds=15,
        max_application_turns=maximum, include_canonical_history=history,
        include_lexical_history=lexical,
        acknowledge_upstream_egress=True, acknowledge_native_internal_requests=True,
        port_factory=factory,
    )
    service = AnalysisService(tmp_path / "runtime", conversation_profile=profile,
                              core_factory=(lambda _fresh: core) if core is not None else None)
    return service, profile, peer, factories


def turn(ctx, query):
    code, _, raw = request(ctx, "POST", "/api/dialogue-tickets", {"consent": True})
    assert code == 201, raw
    issued = json.loads(raw)
    assert issued["schema_version"] == DIALOGUE_TOOLS_SCHEMA
    ticket = issued["ticket"]
    code, _, raw = request(ctx, "POST", "/api/dialogue", {
        "ticket": ticket, "query": query, "consent": True,
    })
    assert code == 202, raw
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        code, _, raw = request(ctx, "GET", "/api/results/" + ticket)
        assert code == 200
        result = json.loads(raw)
        assert result["schema_version"] == DIALOGUE_TOOLS_SCHEMA
        if result["status"] != "running":
            assert result["status"] == "completed", result
            return ticket, result["result"]
        time.sleep(0.01)
    pytest.fail("synthetic combined conversation exceeded its bounded wait")


@pytest.mark.parametrize("report_recall", [False, True])
def test_same_chat_tools_then_memory_and_no_history_control(running, tmp_path, report_recall):
    service, profile, peer, factories = configured(
        tmp_path / "first", maximum=5, peer=NativeMixedPeer(report_recall=report_recall),
    )
    running["server"].analysis_service = service
    _, identity = pair(running)
    control = None
    try:
        _, greeting = turn(running, GREETING)
        assert greeting["dialogue_tools_reply_kind"] == "dialogue"
        assert greeting["dialogue_tools_observation_count"] == 0 and len(peer.payloads) == 1
        _, reports = turn(running, QUERY)
        assert reports["dialogue_tools_reply_kind"] == "report_analysis"
        assert reports["dialogue_tools_observation_count"] == 2 and len(peer.payloads) == 4
        assert "13 reviewed items" in dialogue_tools_narration(reports)
        ticket, recalled = turn(running, FOLLOW)
        assert recalled["dialogue_tools_reply_kind"] == "dialogue"
        assert GREETING in dialogue_tools_narration(recalled)
        assert profile.application_turns_reserved == len(peer.payloads) == 5
        assert factories == [True]
        recovered = json.loads(request(running, "GET", "/api/results/" + ticket)[2])
        assert recovered["result"] == recalled
        assert len(peer.payloads) == 5
        assert request(running, "POST", "/api/dialogue-tickets", {"consent": True})[0] == 409
        service._worker.join(timeout=2)
        shared_core = service._core
        control, other, other_peer, _ = configured(tmp_path / "control", history=False,
                                                   maximum=1, core=shared_core)
        running["server"].analysis_service = control
        _, hidden = turn(running, FOLLOW)
        assert control._core is shared_core
        assert dialogue_tools_narration(hidden).startswith("Não sei")
        assert other.application_turns_reserved == len(other_peer.payloads) == 1
        assert other_peer.payloads[0].get("history", []) == []
        assert other_peer.payloads[0]["conversation_recall"]["records"] == []
        assert GREETING not in json.dumps(other_peer.payloads[0], ensure_ascii=False)
        rows = shared_core.memory_service.repository.fetch_recent_turns(identity["session_ref"], 6)
        assert len(rows) == 4 and rows[-1].response_text == hidden["response_text"]
        restarted = _isolated_core(service.runtime_dir)
        recovered_rows = restarted.memory_service.repository.fetch_recent_turns(
            identity["session_ref"], 6,
        )
        assert len(recovered_rows) == 4
        assert shared_core.model_dialogue is shared_core.model_tool_loop is None
    finally:
        service.close()
        if control is not None:
            control.close()


@pytest.mark.parametrize("consent", [False, None, 1, "true"])
def test_combined_profile_requires_each_question_consent(running, tmp_path, consent):
    service, profile, peer, factories = configured(tmp_path)
    running["server"].analysis_service = service
    pair(running)
    try:
        assert request(running, "POST", "/api/dialogue-tickets", {"consent": consent})[0] == 400
        assert profile.application_turns_reserved == 0 and peer.payloads == factories == []
        assert request(running, "POST", "/api/conversation-tickets", {"consent": True})[0] == 409
    finally:
        service.close()


def test_failed_tool_citations_stop_profile_without_text_only_retry(running, tmp_path):
    service, profile, peer, _ = configured(tmp_path, peer=NativeMixedPeer(bad="citations"))
    running["server"].analysis_service = service
    pair(running)
    try:
        _, result = turn(running, QUERY)
        assert result["dialogue_tools_status"] == "not_completed"
        assert result["dialogue_tools_reply_kind"] is None
        assert dialogue_tools_narration(result) is None
        assert len(peer.payloads) == profile.application_turns_reserved == 3
        assert request(running, "POST", "/api/dialogue-tickets", {"consent": True})[0] == 409
    finally:
        service.close()

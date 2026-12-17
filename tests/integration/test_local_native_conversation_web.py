"""Real loopback/Core workflow; model boundary is always synthetic."""

import json
import time
from dataclasses import replace
from threading import Event

import pytest
from test_grounded_recall_synthesis_flow import _RecordPeer
from test_local_web_http import pair, request
from test_local_web_http import running as running

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.native_conversation_profile import (
    MODEL,
    PROVIDER,
    NativeConversationProfile,
)
from apps.jarvis_console.voice_pilot import _isolated_core
from shared.model_inference import InferenceResult
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER

QUERY = "Compare os relatórios de documentação e observabilidade do piloto."


class ScriptedNativePort(_RecordPeer):
    provider_id, evidence_mode = PROVIDER, "injected_transport"

    def infer(self, value, *, cancellation=None):
        return replace(
            super().infer(value, cancellation=cancellation),
            provider_id=PROVIDER,
            evidence_mode=self.evidence_mode,
        )


def configured(tmp_path, *, history=True, peer=None, maximum=16):
    paths = {name: tmp_path / (name + ".txt") for name in ("documentation", "observability")}
    revision(paths, 12, 180)
    peer = peer or ScriptedNativePort()
    factories = []

    def factory():
        factories.append(True)
        return peer

    profile = NativeConversationProfile(
        authorized=True,
        model=MODEL,
        executable=tmp_path / "unopened-codex.exe",
        profile_dir=tmp_path / "unopened-native-profile",
        runtime_parent=tmp_path / "unopened-native-runtimes",
        model_catalog=tmp_path / "unopened-catalog.json",
        account_binding_sha256="a" * 64,
        reports=paths,
        timeout_seconds=60,
        max_application_turns=maximum,
        include_canonical_history=history,
        acknowledge_upstream_egress=True,
        acknowledge_native_internal_requests=True,
        port_factory=factory,
    )
    return (
        AnalysisService(tmp_path / "runtime", conversation_profile=profile),
        profile,
        peer,
        paths,
        factories,
    )


def revision(paths, count, latency):
    paths["documentation"].write_text(
        f"Documentation reports {count} reviewed items.", encoding="utf-8"
    )
    paths["observability"].write_text(
        f"Observability reports p95 latency of {latency}ms.", encoding="utf-8"
    )


def http_turn(ctx, query):
    code, _, raw = request(ctx, "POST", "/api/conversation-tickets", {"consent": True})
    assert code == 201, raw
    issued = json.loads(raw)
    assert issued["schema_version"] == "jarvis-local-conversation-v1"
    ticket = issued["ticket"]
    code, _, raw = request(
        ctx, "POST", "/api/conversation", {"ticket": ticket, "query": query, "consent": True}
    )
    assert code == 202, raw
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        code, _, raw = request(ctx, "GET", "/api/results/" + ticket)
        assert code == 200, raw
        envelope = json.loads(raw)
        if envelope["status"] != "running":
            assert envelope["status"] == "completed", envelope
            return ticket, envelope["result"]
        time.sleep(0.01)
    pytest.fail("bounded synthetic Core turn did not finish")


def test_web_tools_memory_same_paired_session_and_clean_control(running, tmp_path):
    service, profile, peer, paths, factories = configured(tmp_path)
    running["server"].analysis_service = service
    _, session = pair(running)
    marker = "web-lumen-904"
    try:
        _, seed = http_turn(running, QUERY + f" My marker is {marker}.")
        assert seed["conversation_status"] == "completed"
        assert seed["conversation_observation_count"] == 2
        assert service._core.model_tool_loop is None
        revision(paths, 13, 170)
        ticket, memory = http_turn(running, QUERY + " Qual foi meu marcador anterior?")
        assert memory["conversation_status"] == "completed"
        assert memory["conversation_evidence_mode"] == "injected_transport"
        analysis = [
            json.loads(line[10:])
            for line in memory["response_text"].splitlines()
            if line.startswith("Analysis: ")
        ]
        assert analysis == ["Reviewed items: 13; p95: 170ms."]
        assert marker in memory["response_text"]
        assert len(peer.requests) == profile.application_turns_reserved == 6
        assert factories == [True] and service._core.model_tool_loop is None
        for data in peer.requests[3:]:
            users = [
                row["content"]
                for row in data["conversation_recall"]["records"]
                if row["speaker"] == "user"
            ]
            assert any(marker in row for row in users)
        assert not (tmp_path / "unopened-native-profile").exists()
        # Recovery reads the same canonical result and performs no inference.
        assert json.loads(request(running, "GET", "/api/results/" + ticket)[2])["result"] == memory
        assert len(peer.requests) == 6
        restarted = _isolated_core(service.runtime_dir)
        turns = restarted.memory_service.repository.fetch_recent_turns(session["session_ref"], 10)
        assert turns[-1].response_text == memory["response_text"]
        events = restarted.observability_service.repository.list_events(limit=500)
        assert not any(e.event_name == "operation_dispatched" for e in events)
    finally:
        service.close()
    control_dir = tmp_path / "control"
    control_dir.mkdir()
    control, control_profile, control_peer, control_paths, _ = configured(
        control_dir, history=False
    )
    running["server"].analysis_service = control
    revision(control_paths, 13, 170)
    try:
        _, unknown = http_turn(running, QUERY + " Qual foi meu marcador anterior?")
        assert unknown["conversation_status"] == "completed"
        assert marker not in unknown["response_text"]
        recall = [
            json.loads(line[21:])
            for line in unknown["response_text"].splitlines()
            if line.startswith("Conversation recall: ")
        ]
        assert len(recall) == 1 and recall[0].endswith("não sei.")
        assert all(not row["conversation_recall"]["records"] for row in control_peer.requests)
        assert control_profile.application_turns_reserved == 3
    finally:
        control.close()


@pytest.mark.parametrize(
    "body", [{}, {"consent": False}, {"consent": 1}, {"consent": True, "model": "other"}]
)
def test_conversation_ticket_requires_exact_consent_and_no_browser_config(running, tmp_path, body):
    service, profile, peer, _, factories = configured(tmp_path)
    running["server"].analysis_service = service
    try:
        pair(running)
        assert request(running, "POST", "/api/conversation-tickets", body)[0] == 400
        assert not factories and not peer.requests and profile.application_turns_reserved == 0
        assert not service.runtime_dir.exists()
    finally:
        service.close()


def test_mixed_ticket_mode_refused_before_core_or_model(running, tmp_path):
    service, profile, peer, _, factories = configured(tmp_path)
    running["server"].analysis_service = service
    try:
        pair(running)
        ticket = json.loads(request(running, "POST", "/api/tickets", {})[2])["ticket"]
        code, _, raw = request(
            running,
            "POST",
            "/api/conversation",
            {"ticket": ticket, "query": QUERY, "consent": True},
        )
        assert code == 403 and json.loads(raw)["error_code"] == "analysis_ticket_refused"
        assert not factories and not peer.requests and profile.application_turns_reserved == 0
    finally:
        service.close()


def test_forbidden_model_tool_preserves_canonical_native_and_stops_budget(running, tmp_path):
    class ForbiddenPort(ScriptedNativePort):
        def infer(self, value, *, cancellation=None):
            self.requests.append(json.loads(value.messages[0].content))
            return InferenceResult(
                value.request_id,
                MODEL,
                PROVIDER,
                "completed",
                text=json.dumps(
                    {
                        "kind": "tool_call",
                        "call_id": "forbidden",
                        "tool": "shell",
                        "arguments": {"resource_id": "documentation"},
                    }
                ),
                evidence_mode=self.evidence_mode,
            )

    service, profile, peer, _, factories = configured(tmp_path, peer=ForbiddenPort())
    running["server"].analysis_service = service
    try:
        pair(running)
        _, final = http_turn(running, QUERY)
        assert final["conversation_status"] == "not_completed"
        assert final["conversation_error_code"] == "conversation_not_completed"
        assert final["conversation_analysis_characters"] == 0
        assert GENERATIVE_ANALYSIS_MARKER.rstrip() not in final["response_text"]
        assert request(running, "POST", "/api/conversation-tickets", {"consent": True})[0] == 409
        assert len(peer.requests) == profile.application_turns_reserved == 1
        assert factories == [True]
    finally:
        service.close()


def test_busy_conversation_ticket_does_not_block_disconnect(running, tmp_path):
    entered, release = Event(), Event()

    class GatedPort(ScriptedNativePort):
        def infer(self, value, *, cancellation=None):
            entered.set()
            assert release.wait(10), "synthetic peer not released"
            return super().infer(value, cancellation=cancellation)

    service, _, _, _, factories = configured(tmp_path, peer=GatedPort())
    running["server"].analysis_service = service
    try:
        pair(running)
        ticket = json.loads(
            request(running, "POST", "/api/conversation-tickets", {"consent": True})[2]
        )["ticket"]
        assert (
            request(
                running,
                "POST",
                "/api/conversation",
                {"ticket": ticket, "query": QUERY, "consent": True},
            )[0]
            == 202
        )
        assert entered.wait(3)
        # Must reply before the blocked provider releases its profile lock.
        code, _, raw = request(running, "POST", "/api/conversation-tickets", {"consent": True})
        assert code == 409 and json.loads(raw)["error_code"] == "analysis_busy"
        assert request(running, "POST", "/api/disconnect", {})[0] == 200
        assert service._tickets[ticket].cancelled.is_set()
        assert factories == [True]
    finally:
        release.set()
        service.close()


def test_ineligible_greeting_preserves_native_final_without_model_or_budget(running, tmp_path):
    service, profile, peer, _, factories = configured(tmp_path)
    running["server"].analysis_service = service
    try:
        pair(running)
        _, final = http_turn(running, "Olá")
        assert final["conversation_status"] == "not_completed"
        assert final["governance_decision"] == "allow_with_conditions"
        assert final["response_text"]
        assert GENERATIVE_ANALYSIS_MARKER.rstrip() not in final["response_text"]
        assert not factories and not peer.requests and profile.application_turns_reserved == 0
    finally:
        service.close()


def test_final_budget_turn_is_delivered_and_recovery_never_reopens_budget(running, tmp_path):
    service, profile, peer, _, _ = configured(tmp_path, maximum=3)
    running["server"].analysis_service = service
    try:
        pair(running)
        ticket, final = http_turn(running, QUERY)
        assert final["conversation_status"] == "completed"
        assert profile.application_turns_reserved == 3
        assert request(running, "POST", "/api/conversation-tickets", {"consent": True})[0] == 409
        recovered = json.loads(request(running, "GET", "/api/results/" + ticket)[2])
        assert recovered["result"] == final and recovered["status"] == "completed"
        assert len(peer.requests) == 3
    finally:
        service.close()


def test_conversation_opt_in_disabled_has_no_core_or_account_work(running, tmp_path):
    service = AnalysisService(tmp_path / "runtime")
    running["server"].analysis_service = service
    try:
        pair(running)
        status, _, data = request(running, "POST", "/api/conversation-tickets", {"consent": True})
        assert status == 409
        assert json.loads(data) == {"error_code": "conversation_unavailable"}
        assert not service.runtime_dir.exists()
    finally:
        service.close()

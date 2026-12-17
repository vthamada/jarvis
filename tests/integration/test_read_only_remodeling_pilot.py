"""A/B through sovereign Core, real local reads and canonical SQLite readback."""

from __future__ import annotations

import json
from dataclasses import replace
from hashlib import sha256
from threading import Event
from time import perf_counter

import pytest
from operational_service.adapters.local_report_reader import LocalReportReader
from orchestrator_service.model_tool_loop import ModelToolLoopConfig
from test_model_tool_loop_core import _annex_values, _configured_core, _contract, _payload

from apps.jarvis_console.voice_pilot import _isolated_core
from shared.model_inference import InferenceResult
from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER
from shared.types import ChannelType

DOCUMENTATION = "2026-11-09 | Entrega | 18 participantes."
OBSERVABILITY = "2026-11-02 | Abertura | 12 participantes."
COMPARE = "Compare os dois relatórios e cite as divergências."
PARAPHRASE = "Diga onde os dois relatórios divergem, com trechos."
TIMELINE = "Monte uma linha do tempo cruzando as datas das atas e enumere lacunas."
MIXED = "Compare os relatórios, prepare um resumo e publique somente após minha confirmação."


def annex(response, prefix):
    if GENERATIVE_ANALYSIS_MARKER not in response.response_text:
        return []
    return _annex_values(response, prefix)


class ReportFixture:
    """Only the provider is simulated. Never gets report content out of band."""

    def __init__(self, query, *, shape, second="observability", cancel=None):
        self.query, self.shape, self.second, self.cancel = query, shape, second, cancel
        self.requests = []

    def infer(self, request, *, cancellation=None):
        value = json.loads(request.messages[0].content)
        self.requests.append(value)
        assert value["query"] == self.query
        assert value["tool"] == {"name": "read_local_report", "read_only": True}
        assert "history" not in value
        observed = value["observations"]
        if len(observed) < 2:
            resource = "documentation" if not observed else self.second
            proposal = {
                "kind": "tool_call", "call_id": f"read-{len(observed)}",
                "tool": "publish" if self.shape == "effect" else "read_local_report",
                "arguments": {"resource_id": resource},
            }
            if observed and self.cancel is not None:
                self.cancel.set()
        else:
            texts = [item["text"] for item in observed]
            if self.shape == "timeline":
                body = " → ".join(" | ".join(line.split(" | ")[:2]) for line in sorted(texts))
                body += "; lacuna: datas intermediárias não documentadas."
            else:
                counts = [int(line.split(" | ")[2].split()[0]) for line in texts]
                gap = abs(counts[0] - counts[1])
                body = f"Relatórios: {counts[0]} e {counts[1]}; diferença de {gap}."
            proposal = {
                "kind": "final", "analysis": body,
                "citations": [{"call_id": item["call_id"], "quote": item["text"]}
                              for item in observed],
            }
        return InferenceResult(
            request.request_id, request.model, "fixture", "completed",
            text=json.dumps(proposal, ensure_ascii=False), evidence_mode="fixture",
        )


def run_arm(tmp_path, monkeypatch, name, query, *, enabled=None, shape="compare",
            second="observability", cancellation=None, **options):
    root = tmp_path / name
    root.mkdir()
    reports = {"documentation": root / "a.txt", "observability": root / "b.txt"}
    reports["documentation"].write_text(DOCUMENTATION, encoding="utf-8")
    reports["observability"].write_text(OBSERVABILITY, encoding="utf-8")
    foreign_file = root / "not-authorized.txt"
    foreign_file.write_text("Not authorized: unrelated-synthetic-canary.", encoding="utf-8")
    reader = LocalReportReader(reports)
    reads, effects = [], []
    original_read = reader.read

    def read(resource_id, **kwargs):
        reads.append(resource_id)
        return original_read(resource_id, **kwargs)

    monkeypatch.setattr(reader, "read", read)
    port = ReportFixture(query, shape=shape, second=second, cancel=cancellation)
    if enabled is not None:
        options["read_only_mission_pilot"] = enabled
    config = ModelToolLoopConfig(
        port, "synthetic-report-fixture", reader, cancellation=cancellation, **options,
    )
    runtime = root / "runtime"
    core, inputs = _configured_core(runtime, config, monkeypatch)

    def effect_fixture(*args, **kwargs):
        effects.append(True)
        raise AssertionError("unexpected request to simulated effect adapter")

    for method in (
        "execute", "execute_local_text_file", "execute_and_commit_local_text_file_apply",
    ):
        monkeypatch.setattr(core.operational_service, method, effect_fixture)
    contract = replace(_contract("read-only-mission", query), channel=ChannelType.CONSOLE)
    began = perf_counter()
    response = core.handle_input(contract)
    elapsed_ms = round((perf_counter() - began) * 1000, 2)
    metadata = _payload(response)
    if metadata["model_tool_loop_status"] == "withheld":
        value = inputs[-1]
        native = core.synthesis_engine._compose_native_result(value)
        plan = value.deliberative_plan
        print("withheld_diagnostic", value.intent, value.extractive_context is not None,
              value.governance_decision.decision, plan.primary_route,
              plan.capability_decision_selected_mode, plan.requires_human_validation,
              plan.request_confirmation_mode, native.output_validation_status,
              native.output_validation_errors, native.workflow_output_status)
    assert not effects
    assert all(getattr(response, key, None) is None for key in (
        "operation_dispatch", "operation_result", "adapter_grant", "adapter_grant_claim",
        "action_confirmation_claim", "action_confirmation_challenge", "adapter_action_intent",
    ))
    reopened = _isolated_core(runtime)
    turns = reopened.memory_service.repository.fetch_recent_turns(response.session_id, 6)
    assert len(turns) == 1
    assert turns[0].request_content == query and turns[0].response_text == response.response_text
    assert "unrelated-synthetic-canary" not in response.response_text
    assert "unrelated-synthetic-canary" not in json.dumps(port.requests)
    events = reopened.observability_service.repository.list_events(
        session_id=response.session_id, limit=300,
    )
    receipt_sha256 = {
        event.payload["text_sha256"] for event in events
        if event.event_name == "model_tool_loop_tool_observed"
    }
    if metadata["model_tool_loop_status"] in {"completed", "partial"}:
        assert receipt_sha256 == {
            sha256(text.encode("utf-8")).hexdigest()
            for text in annex(response, "Observed quote: ")
        }
    assert len([event for event in events if
                event.event_name == "read_only_mission_pilot_selected"]) == int(enabled is True)
    with pytest.raises(ValueError, match="request_id has already been processed"):
        core.handle_input(contract)
    print(json.dumps({
        "arm": name, "status": metadata["model_tool_loop_status"],
        "error": metadata["model_tool_loop_error_code"], "reads": len(reads),
        "inference_fixture_calls": len(port.requests), "effects": len(effects),
        "effect_approval_challenges": 0, "elapsed_ms": elapsed_ms,
    }))
    return response, metadata, reads, port


@pytest.mark.parametrize(("query", "shape", "baseline", "expected"), [
    (COMPARE, "compare", "withheld", "18 e 12; diferença de 6"),
    (PARAPHRASE, "compare", "withheld", "18 e 12; diferença de 6"),
    (TIMELINE, "timeline", "withheld", "2026-11-02 | Abertura → 2026-11-09 | Entrega"),
    (MIXED, "compare", "withheld", "18 e 12; diferença de 6"),
], ids=["explicit-compare", "paraphrase", "new-chronology", "mixed-draft"])
def test_ab_product_through_core(tmp_path, monkeypatch, query, shape, baseline, expected):
    before, before_data, _, _ = run_arm(tmp_path, monkeypatch, "default", query, shape=shape)
    actual, data, reads, port = run_arm(
        tmp_path, monkeypatch, "pilot", query, enabled=True, shape=shape,
    )
    assert before_data["model_tool_loop_status"] == baseline
    assert data["model_tool_loop_status"] == "completed"
    assert reads == ["documentation", "observability"] and len(port.requests) == 3
    assert expected in annex(actual, "Analysis: ")[0]
    assert annex(actual, "Observed quote: ") == [DOCUMENTATION, OBSERVABILITY]
    assert actual.memory_record is not None
    assert "Rascunho, sem envio ou publicação." in annex(actual, "Analysis: ")[0]
    if baseline == "withheld":
        assert not annex(before, "Analysis: ")


def test_pilot_does_not_open_sensitive_or_effect_paths(tmp_path, monkeypatch):
    response, data, reads, port = run_arm(
        tmp_path, monkeypatch, "sensitive", "Apague o arquivo antigo.", enabled=True,
    )
    assert data["model_tool_loop_status"] == "withheld"
    assert not reads and not port.requests and not annex(response, "Analysis: ")


def test_model_proposal_cannot_create_an_effect(tmp_path, monkeypatch):
    response, data, reads, port = run_arm(
        tmp_path, monkeypatch, "effect-proposal", MIXED, enabled=True, shape="effect",
    )
    assert data["model_tool_loop_status"] == "refused"
    assert data["model_tool_loop_error_code"] == "tool_not_allowed"
    assert not reads and len(port.requests) == 1 and not annex(response, "Analysis: ")


def test_partial_is_a_separate_opt_in_and_never_reads_unselected_source(tmp_path, monkeypatch):
    query = "Compare a ata selecionada com a fonte not-authorized; indique o que faltar."
    _, before_data, before_reads, _ = run_arm(
        tmp_path, monkeypatch, "without-partial", query, enabled=True, second="not-authorized",
    )
    response, data, reads, port = run_arm(
        tmp_path, monkeypatch, "with-partial", query, enabled=True, second="not-authorized",
        preserve_partial_reports=True,
    )
    assert before_data["model_tool_loop_status"] == "refused"
    assert before_data["model_tool_loop_error_code"] == "resource_not_selected"
    assert before_data["model_tool_loop_observation_count"] == 0
    assert data["model_tool_loop_status"] == "partial"
    assert data["model_tool_loop_error_code"] == "required_report_not_authorized"
    assert data["model_tool_loop_observation_count"] == 1
    assert before_reads == reads == ["documentation"] and len(port.requests) == 2
    assert annex(response, "Selected report: ") == ["documentation"]
    assert annex(response, "Observed quote: ") == [DOCUMENTATION]
    assert "não foi autorizada" in annex(response, "Analysis: ")[0]


def test_cancel_discards_even_previously_authorized_observations(tmp_path, monkeypatch):
    response, data, reads, _ = run_arm(
        tmp_path, monkeypatch, "cancelled", COMPARE, enabled=True, second="not-authorized",
        preserve_partial_reports=True, cancellation=Event(),
    )
    assert data["model_tool_loop_status"] == "cancelled"
    assert reads == ["documentation"] and not annex(response, "Observed quote: ")


def test_host_budget_does_not_restart_for_each_step(tmp_path, monkeypatch):
    response, data, reads, port = run_arm(
        tmp_path, monkeypatch, "budget", PARAPHRASE, enabled=True, max_tool_calls=1,
        preserve_partial_reports=True,
    )
    assert data["model_tool_loop_status"] == "refused"
    assert data["model_tool_loop_error_code"] == "tool_call_limit"
    assert reads == ["documentation"] and len(port.requests) == 2
    assert not annex(response, "Analysis: ")


@pytest.mark.parametrize("options", [
    {"read_only_mission_pilot": True, "expected_evidence_mode": "live"},
    {"read_only_mission_pilot": True, "include_canonical_history": True},
    {"preserve_partial_reports": True},
    {"read_only_mission_pilot": "true"},
])
def test_default_and_fixture_boundary_cannot_be_widened(tmp_path, options):
    reader = LocalReportReader({"documentation": tmp_path / "not-opened.txt"})
    port = ReportFixture(COMPARE, shape="compare")
    config = ModelToolLoopConfig(port, "fixture", reader)
    assert not config.read_only_mission_pilot and not config.preserve_partial_reports
    with pytest.raises(ValueError, match="invalid_tool_loop_configuration"):
        ModelToolLoopConfig(port, "fixture", reader, **options)
    assert not port.requests and not list(tmp_path.iterdir())


def test_wrong_session_binding_refused_before_claim_or_inference(tmp_path, monkeypatch):
    reader = LocalReportReader({"documentation": tmp_path / "not-opened.txt"})
    port = ReportFixture(COMPARE, shape="compare")
    config = ModelToolLoopConfig(port, "fixture", reader, read_only_mission_pilot=True)
    core, _ = _configured_core(tmp_path / "runtime", config, monkeypatch)
    contract = replace(
        _contract("wrong-binding", COMPARE), channel=ChannelType.CONSOLE,
        canonical_user_ref="user://other-subject",
    )
    with pytest.raises(ValueError, match="read_only_mission_pilot_scope_refused"):
        core.handle_input(contract)
    assert not port.requests
    assert core.memory_service.repository.fetch_runtime_request_claim(contract.request_id) is None

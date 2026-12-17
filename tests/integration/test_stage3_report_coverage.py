"""Deterministic proposal fixtures; genuine Core authorization and readback."""

from dataclasses import replace
from hashlib import sha256
from threading import Event

import pytest
from operational_service.adapters.local_report_reader import LocalReportReader
from orchestrator_service.model_tool_loop import ModelToolLoopConfig, ReportCoverageContract
from test_model_tool_loop_core import (
    _annex_values,
    _assert_no_authority,
    _assert_persisted,
    _configured_core,
    _contract,
    _payload,
    _ScriptedPort,
    _tool,
)

from shared.reviewed_knowledge import GENERATIVE_ANALYSIS_MARKER
from shared.types import ChannelType

ALPHA = "Entrada: 9 caixas."
BETA = "Saída: 4 caixas."
GOAL = "Apure o saldo do registro e indique os limites da evidência."


def final(analysis, *reports):
    return {"kind": "final", "analysis": analysis, "citations": [
        {"call_id": f"read-{name}", "quote": text} for name, text in reports
    ]}


@pytest.mark.parametrize(
    ("case", "required", "proposals", "reads", "observed", "expected", "body"),
    [
        ("both", ("alpha", "beta"), (
            _tool("alpha", "read-alpha"), _tool("beta", "read-beta"),
            final("Saldo de 5 caixas.", ("alpha", ALPHA), ("beta", BETA)),
        ), ("alpha", "beta"), (ALPHA, BETA), "completed", "Saldo de 5 caixas."),
        ("outside-no-attempt", ("alpha", "beta"), (
            _tool("alpha", "read-alpha"), final("Pedido todo cumprido.", ("alpha", ALPHA)),
        ), ("alpha",), (ALPHA,), "partial", "Resultado parcial"),
        ("outside-invalid-final", ("alpha", "beta"), (
            _tool("alpha", "read-alpha"), final("Pedido todo cumprido."),
        ), ("alpha",), (ALPHA,), "partial", "Resultado parcial"),
        ("outside-attempt", ("alpha", "beta"), (
            _tool("alpha", "read-alpha"), _tool("beta", "read-beta"),
        ), ("alpha",), (ALPHA,), "partial", "Resultado parcial"),
        ("unavailable", ("alpha", "beta"), (
            _tool("alpha", "read-alpha"), _tool("beta", "read-beta"),
        ), ("alpha", "beta"), (ALPHA,), "partial", "Resultado parcial"),
        ("unavailable-no-attempt", ("alpha", "beta"), (
            _tool("alpha", "read-alpha"), final("Pedido todo cumprido.", ("alpha", ALPHA)),
        ), ("alpha",), (ALPHA,), "partial", "Resultado parcial"),
        ("required-uncited", ("alpha", "beta"), (
            _tool("alpha", "read-alpha"), _tool("beta", "read-beta"),
            final("Pedido todo cumprido.", ("alpha", ALPHA)),
        ), ("alpha", "beta"), (ALPHA, BETA), "partial", "Resultado parcial"),
        ("optional", ("alpha",), (
            _tool("alpha", "read-alpha"),
            final("Confirmei a entrada de 9 caixas.", ("alpha", ALPHA)),
        ), ("alpha",), (ALPHA,), "completed", "Confirmei a entrada de 9 caixas."),
        ("open-undeclared", (), (
            _tool("alpha", "read-alpha"),
            final("Confirmei a entrada de 9 caixas.", ("alpha", ALPHA)),
        ), ("alpha",), (ALPHA,), "completed", "Confirmei a entrada de 9 caixas."),
        ("open-no-contract", None, (
            _tool("alpha", "read-alpha"),
            final("Confirmei a entrada de 9 caixas.", ("alpha", ALPHA)),
        ), ("alpha",), (ALPHA,), "completed", "Confirmei a entrada de 9 caixas."),
        ("open-other-request", ("alpha", "beta"), (
            _tool("alpha", "read-alpha"),
            final("Confirmei a entrada de 9 caixas.", ("alpha", ALPHA)),
        ), ("alpha",), (ALPHA,), "completed", "Confirmei a entrada de 9 caixas."),
        ("open-other-session", ("alpha", "beta"), (
            _tool("alpha", "read-alpha"),
            final("Confirmei a entrada de 9 caixas.", ("alpha", ALPHA)),
        ), ("alpha",), (ALPHA,), "completed", "Confirmei a entrada de 9 caixas."),
        ("no-evidence-final", ("alpha", "beta"), (
            final("Pedido todo cumprido."),
        ), (), (), "refused", ""),
        ("timeout-before-evidence", ("alpha", "beta"), (
            _tool("alpha", "read-alpha"),
        ), (), (), "timed_out", ""),
        ("cancel-after-evidence", ("alpha", "beta"), (
            _tool("alpha", "read-alpha"), final("Pedido todo cumprido.", ("alpha", ALPHA)),
        ), ("alpha",), (ALPHA,), "cancelled", ""),
        ("repeated-call", ("alpha", "beta"), (
            _tool("alpha", "read-alpha"), _tool("alpha", "read-alpha"),
        ), ("alpha",), (ALPHA,), "refused", ""),
    ],
)
def test_coverage_through_native_synthesis_and_restart(
    tmp_path, monkeypatch, case, required, proposals, reads, observed, expected, body,
):
    a, b = tmp_path / "allowed-a.txt", tmp_path / "candidate-b.txt"
    a.write_text(ALPHA, encoding="utf-8")
    outside = case.startswith("outside")
    if not case.startswith("unavailable"):
        b.write_text("DENIED-CANARY-X3" if outside else BETA, encoding="utf-8")
    catalog = {"alpha": a} if outside else {"alpha": a, "beta": b}
    reader = LocalReportReader(catalog)
    actual_reads = []
    read = reader.read

    def traced_read(resource_id, **kwargs):
        actual_reads.append(resource_id)
        return read(resource_id, **kwargs)

    monkeypatch.setattr(reader, "read", traced_read)
    time = [1.0]
    cancelled = Event()

    def after_proposal(index, _request):
        if case == "timeout-before-evidence" and index == 0:
            time[0] = 90.0
        if case == "cancel-after-evidence" and index == 1:
            cancelled.set()

    port = _ScriptedPort(proposals, after_infer=after_proposal)
    query = "Confirme a entrada." if case.startswith("open-") or case == "optional" else GOAL
    contract = replace(_contract("coverage-stage3", query), channel=ChannelType.CONSOLE)
    scope = None if required is None else ReportCoverageContract(
        "previous-request" if case == "open-other-request" else str(contract.request_id),
        "other-session" if case == "open-other-session" else str(contract.session_id),
        required,
    )
    config = ModelToolLoopConfig(
        port, "stage3-fixture", reader, read_only_mission_pilot=True,
        preserve_partial_reports=True, clock=lambda: time[0], cancellation=cancelled,
        timeout_seconds=85, max_tool_calls=2, report_coverage=scope,
    )
    runtime = tmp_path / "runtime"
    core, _ = _configured_core(runtime, config, monkeypatch)

    response = core.handle_input(contract)
    data = _payload(response)
    assert data["model_tool_loop_status"] == expected
    _assert_no_authority(response)
    assert tuple(actual_reads) == reads
    assert "DENIED-CANARY-X3" not in response.response_text
    assert all("DENIED-CANARY-X3" not in req.messages[0].content for req in port.calls)
    if outside:
        assert all('"available_resource_ids":["alpha"]' in req.messages[0].content
                   for req in port.calls)
    if body:
        assert body in _annex_values(response, "Analysis: ")[0]
        assert _annex_values(response, "Observed quote: ") == list(observed)
        assert "Pedido todo cumprido." not in response.response_text
    else:
        assert GENERATIVE_ANALYSIS_MARKER not in response.response_text

    reopened = _assert_persisted(runtime, response)
    events = reopened.observability_service.repository.list_events(
        request_id=response.request_id, limit=250,
    )
    received = [event.payload for event in events
                if event.event_name == "model_tool_loop_tool_observed"]
    approved = [event.payload["fingerprint"] for event in events
                if event.event_name == "model_tool_loop_tool_authorized"]
    assert {entry["fingerprint"] for entry in received} <= set(approved)
    assert {entry["text_sha256"] for entry in received} == {
        sha256(text.encode()).hexdigest() for text in observed
    }
    assert len(approved) == len(reads)
    with pytest.raises(ValueError, match="request_id has already been processed"):
        core.handle_input(contract)
    with pytest.raises(ValueError, match="request_id has already been processed"):
        reopened.handle_input(contract)
    assert tuple(actual_reads) == reads

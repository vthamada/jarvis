"""Reservation uses the real Core policy path; no live model in these checks."""

import json
from dataclasses import replace

import pytest
from operational_service.adapters.local_report_reader import LocalReportReader
from orchestrator_service.model_tool_loop import ModelToolLoopConfig, ReportCoverageContract
from test_model_tool_loop_core import (
    _assert_no_authority,
    _assert_persisted,
    _configured_core,
    _contract,
    _payload,
    _ScriptedPort,
    _tool,
)
from test_stage3_report_coverage import ALPHA, BETA, GOAL, final

from shared.types import ChannelType


@pytest.mark.parametrize("case", ["both", "reserve-interrupts-read-plan", "final-only"])
@pytest.mark.parametrize("reserve", [False, True], ids=["off", "on"])
def test_reserved_synthesis_through_core(tmp_path, monkeypatch, case, reserve):
    a, b = tmp_path / "report-a.txt", tmp_path / "report-b.txt"
    a.write_text(ALPHA, encoding="utf-8")
    b.write_text(BETA, encoding="utf-8")
    reader = LocalReportReader({"alpha": a, "beta": b})
    time = [1.0]
    reads = []
    raw = reader.read
    clipped = reserve and case == "reserve-interrupts-read-plan"

    def read(resource, **kwargs):
        reads.append(resource)
        result = raw(resource, **kwargs)
        time[0] = 26.0 if case == "reserve-interrupts-read-plan" else time[0] + 1
        return result

    monkeypatch.setattr(reader, "read", read)
    citations = [("host-alpha", ALPHA)]
    if not clipped:
        citations.append(("host-beta", BETA))
    proposal = final("Saldo de 5 caixas.", *citations)
    for item in proposal["citations"]:
        item["call_id"] = "host-read-1" if item["quote"] == ALPHA else "host-read-2"
    if case == "final-only":
        proposal = _tool("alpha", "unexpected-read")
    port = _ScriptedPort([proposal])
    contract = replace(_contract("reserve-stage3", GOAL), channel=ChannelType.CONSOLE)
    config = ModelToolLoopConfig(
        port, "stage3-fixture", reader, read_only_mission_pilot=True,
        preserve_partial_reports=True, report_coverage=ReportCoverageContract(
            str(contract.request_id), str(contract.session_id), ("alpha", "beta"),
        ),
        prefetch_declared_reports=True, reserve_final_synthesis=reserve,
        timeout_seconds=85, max_tool_calls=2,
        clock=lambda: time[0],
    )
    runtime = tmp_path / "runtime"
    core, _ = _configured_core(runtime, config, monkeypatch)
    response = core.handle_input(contract)
    data = _payload(response)
    assert data["model_tool_loop_status"] == {
        "both": "completed", "reserve-interrupts-read-plan": "partial" if clipped else "completed",
        "final-only": "refused",
    }[case]
    assert reads == (["alpha"] if clipped else ["alpha", "beta"])
    request, = port.calls
    continuation = json.loads(request.messages[0].content)["continuation"]
    assert continuation["allowed_response_kinds"] == ["final"]
    assert continuation["remaining_tool_calls"] == 0
    expected_budget = 60.0 if case == "reserve-interrupts-read-plan" else 83.0
    assert request.timeout_seconds == pytest.approx(expected_budget, abs=0.5)
    _assert_no_authority(response)
    reopened = _assert_persisted(runtime, response)
    events = reopened.observability_service.repository.list_events(
        request_id=response.request_id, limit=250,
    )
    receipts = [e for e in events if e.event_name == "model_tool_loop_tool_observed"]
    assert len(receipts) == len(reads)
    assert any(e.event_name == "model_tool_loop_synthesis_reserve_activated" for e in events
               ) is clipped

"""Real Core and SQLite with mixed text/table inputs and a scripted model boundary."""

import json

import pytest
from operational_service.adapters.projected_report_reader import CsvReport, ProjectedReportReader
from orchestrator_service.model_tool_loop import ModelToolLoopConfig
from test_model_tool_loop_core import (
    DOCUMENTATION,
    MODEL,
    _annex_values,
    _assert_no_authority,
    _assert_persisted,
    _configured_core,
    _contract,
    _final,
    _payload,
    _ScriptedPort,
    _tool,
)


def _reader(tmp_path, monkeypatch):
    table = tmp_path / "table.csv"
    table.write_bytes(b"metric,internal,value\nlatency,unshared-value,71\n")
    text = tmp_path / "policy.txt"
    text.write_text(DOCUMENTATION, encoding="utf-8")
    reader = ProjectedReportReader({
        "documentation": text, "observability": CsvReport(table, ("metric", "value")),
    })
    opened = []
    original = reader._backend._read_stable_text

    def read_once(path, *args, **kwargs):
        opened.append(path.name)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(reader._backend, "_read_stable_text", read_once)
    return reader, opened


def test_mixed_reports_have_one_bound_dispatch_per_source_and_projected_citation(
    tmp_path, monkeypatch,
):
    reader, opened = _reader(tmp_path, monkeypatch)
    final = _final(analysis="Latency is 71.", two_reports=True)
    final["citations"][1]["quote"] = "latency,71"
    port = _ScriptedPort([_tool(), _tool("observability", "call-2"), final])
    config = ModelToolLoopConfig(port=port, model=MODEL, reader=reader, max_tool_calls=2)
    core, _ = _configured_core(tmp_path / "runtime", config, monkeypatch)
    response = core.handle_input(_contract())
    assert _payload(response)["model_tool_loop_status"] == "completed"
    assert opened == ["policy.txt", "table.csv"]
    assert len(port.calls) == 3
    payload = json.loads(port.calls[-1].messages[0].content)
    assert payload["observations"][-1]["text"] == "metric,value\nlatency,71"
    assert _annex_values(response, "Observed quote: ") == [DOCUMENTATION, "latency,71"]
    events = [event.event_name for event in response.events]
    assert events.count("model_tool_loop_tool_authorized") == 2
    assert events.count("model_tool_loop_tool_observed") == 2
    assert "unshared-value" not in repr((port.calls, response))
    assert "table.csv" not in repr((port.calls, response))
    _assert_no_authority(response)
    _assert_persisted(tmp_path / "runtime", response)


@pytest.mark.parametrize("attempt", ["columns", "unselected", "budget", "invalid_quote"])
def test_model_cannot_change_columns_source_budget_or_cite_hidden_cell(
    tmp_path, monkeypatch, attempt,
):
    reader, opened = _reader(tmp_path, monkeypatch)
    call = _tool("observability", "call-1")
    messages = [call]
    if attempt == "columns":
        call["arguments"]["columns"] = ["internal"]
    elif attempt == "unselected":
        call["arguments"]["resource_id"] = "unknown"
    elif attempt == "budget":
        messages.append(_tool("documentation", "call-2"))
    else:
        final = _final()
        final["citations"][0]["quote"] = "unshared-value"
        messages.append(final)
    port = _ScriptedPort(messages)
    config = ModelToolLoopConfig(port=port, model=MODEL, reader=reader, max_tool_calls=1)
    core, _ = _configured_core(tmp_path / "runtime", config, monkeypatch)
    response = core.handle_input(_contract())
    assert _payload(response)["model_tool_loop_status"] == "refused"
    assert opened == ([] if attempt in {"columns", "unselected"} else ["table.csv"])
    assert len(port.calls) == len(messages)
    assert "unshared-value" not in response.response_text
    _assert_no_authority(response)

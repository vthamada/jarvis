"""Only host-selected columns of a bounded local report may become observations."""

from threading import Event
from types import SimpleNamespace

import pytest
from operational_service.adapters import projected_report_reader as projected
from operational_service.adapters.local_report_reader import (
    LocalReportReader,
    LocalReportReadError,
)
from operational_service.adapters.projected_report_reader import CsvReport, ProjectedReportReader


def test_scalar_fields_are_literal_and_host_selection_is_copied_and_bound(tmp_path):
    path = tmp_path / "data.csv"
    selected = {"a": CsvReport(path, ("day", "value"))}
    reader = ProjectedReportReader(selected)
    # No stat needed at configuration time; no raw CSV fallback when mapping changes.
    selected["a"] = path
    path.write_bytes(b"day,secret,value\r\n2026-01-01,private,8\r\n2026-01-03,hidden,5\r\n")
    assert reader.read("a") == "day,value\n2026-01-01,8\n2026-01-03,5"
    assert reader.configuration_fingerprint != LocalReportReader(selected).configuration_fingerprint
    for columns in (("value", "day"), ("day",), ("day", "value")):
        other = ProjectedReportReader({"a": CsvReport(path, columns)})
        same = (other.configuration_fingerprint == reader.configuration_fingerprint)
        assert same is (columns == ("day", "value"))
    path.write_bytes(path.read_bytes().replace(b"hidden", b"changed"))
    with pytest.raises(LocalReportReadError, match="report_drift"):
        reader.read("a")


def test_refusals_do_not_open_selected_file(tmp_path, monkeypatch):
    path = tmp_path / "table.csv"
    reader = ProjectedReportReader({"a": CsvReport(path, ("day",))})

    def refuse(*args, **kwargs):
        pytest.fail("unexpected file access")

    monkeypatch.setattr(reader._backend, "_lstat", refuse)
    cancelled = Event()
    cancelled.set()
    with pytest.raises(LocalReportReadError, match="cancelled"):
        reader.read("a", cancellation=cancelled)
    with pytest.raises(LocalReportReadError, match="expired"):
        reader.read("a", deadline_monotonic=0)
    with pytest.raises(LocalReportReadError, match="unknown_resource"):
        reader.read("b")


@pytest.mark.parametrize("data", [
    "day,value\n", "day,DAY\n1,2", "day,value\n1", "day,value\n1,2,3",
    "day, value\n1,2", "month,value\n1,2", "day,value\n1,\x00", "day,value\n1,2\n\n",
    "day,value\n1,2\n3", "day,value\n,\n", "day,value\n1,\"two\nrows\"",
    "day,value\n" + "1,2\n" * 65, "day,value\n" + "X" * 257 + ",1",
])
def test_refuse_unsupported_or_incomplete_table_without_prefix_or_fallback(tmp_path, data):
    path = tmp_path / "private.csv"
    path.write_bytes(data.encode("utf-8"))
    reader = ProjectedReportReader({"a": CsvReport(path, ("day",))})
    with pytest.raises(LocalReportReadError, match="^report_rejected$") as error:
        reader.read("a")
    assert error.value.__context__ is None


def test_unprojected_table_or_unbounded_config_never_admitted(tmp_path):
    path = tmp_path / "private.csv"
    for source in (
        path, CsvReport(path, ()), CsvReport(path, ("day", "day")),
        CsvReport(path, ["day"]), CsvReport(path.with_suffix(".txt"), ("day",)),
        CsvReport(path, ("*",)), CsvReport(path, ("day", "Day")),
    ):
        with pytest.raises(LocalReportReadError, match="invalid_configuration"):
            ProjectedReportReader({"a": source})
    with pytest.raises(LocalReportReadError, match="invalid_configuration"):
        ProjectedReportReader({str(i): tmp_path / f"{i}.txt" for i in range(4)})


def test_size_budget_applies_to_input_not_only_projected_data(tmp_path):
    path = tmp_path / "table.csv"
    path.write_text("day,secret\n2,private", encoding="utf-8")
    reader = ProjectedReportReader({"table": CsvReport(path, ("day",))}, max_bytes=10)
    with pytest.raises(LocalReportReadError, match="report_too_large"):
        reader.read("table")


def test_numeric_and_quoted_fields_stay_literal_and_ordered(tmp_path):
    path = tmp_path / "table.csv"
    path.write_bytes('name,id,code\n"João, D.",01,X\nJane,02,Y'.encode("utf-8"))
    reader = ProjectedReportReader({"table": CsvReport(path, ("id", "name"))})
    assert reader.read("table") == 'id,name\n01,"João, D."\n02,Jane'


def test_cancellation_after_projection_discards_result(tmp_path, monkeypatch):
    path = tmp_path / "table.csv"
    path.write_bytes(b"day,secret\n2,private")
    reader = ProjectedReportReader({"table": CsvReport(path, ("day",))})
    cancel = Event()
    original = projected._project

    def project(*args):
        view = original(*args)
        cancel.set()
        return view

    monkeypatch.setattr(projected, "_project", project)
    with pytest.raises(LocalReportReadError, match="cancelled"):
        reader.read("table", cancellation=cancel)


@pytest.mark.parametrize("attributes", [0x1000, 0x40000, 0x400000])
def test_offline_placeholder_refused_before_open(tmp_path, monkeypatch, attributes):
    path = tmp_path / "table.csv"
    reader = ProjectedReportReader({"table": CsvReport(path, ("day",))})
    original = projected._ReportReadBackend._lstat

    def stat(target, error):
        if target == path:
            return SimpleNamespace(st_file_attributes=attributes)
        return original(target, error)

    monkeypatch.setattr(projected._ReportReadBackend, "_lstat", staticmethod(stat))
    with pytest.raises(LocalReportReadError, match="report_rejected"):
        reader.read("table")

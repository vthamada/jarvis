"""SQLite turn ingestion must be atomic without bypassing injected writers."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from observability_service.repository import ObservabilityRepository
from observability_service.service import ObservabilityService

from shared.events import InternalEventEnvelope


def _event(index):
    return InternalEventEnvelope(
        event_id=f"event-{index}", event_name="input_received",
        timestamp=f"2026-12-12T06:05:{index // 5:02d}.123456+00:00",
        request_id="request-1", session_id="session-1", correlation_id="trace-1",
        mission_id="mission-1", operation_id="operation-1", tags=["synthetic"],
        source_service="orchestrator-service", payload={"position": index},
    )


def test_turn_uses_one_connection_and_commit_preserving_ties_and_replay(tmp_path, monkeypatch):
    path = tmp_path / "events.db"
    events = [_event(i) for i in range(33)]
    mirror = Mock()
    service = ObservabilityService(str(path), agentic_adapter=mirror)
    connect = service.repository._connect
    trace = []

    def counted():
        connection = connect()
        trace.append("CONNECT")
        connection.set_trace_callback(lambda sql: trace.append(sql.split()[0]))
        return connection

    monkeypatch.setattr(service.repository, "_connect", counted)
    service.ingest_events(events)
    counts = {key: trace.count(key) for key in ("CONNECT", "BEGIN", "INSERT", "COMMIT")}
    assert counts == {"CONNECT": 1, "BEGIN": 1, "INSERT": 33, "COMMIT": 1}
    mirror.emit.assert_called_once_with(events)
    reopened = ObservabilityRepository(path)
    assert reopened.list_events(limit=40) == events
    service.ingest_events(events)
    assert reopened.list_events(limit=40) == events
    assert reopened.list_events(limit=3) == events[-3:]


@pytest.mark.parametrize("prior", [True, False])
def test_conflict_rolls_back_batch_without_mirroring(tmp_path, prior):
    path = tmp_path / "events.db"
    mirror = Mock()
    service = ObservabilityService(str(path), agentic_adapter=mirror)
    original = _event(1)
    if prior:
        service.repository.record_event(original)
    with pytest.raises(ValueError, match="event identity is immutable"):
        service.ingest_events([_event(0), original, replace(original, payload={"changed": True})])
    assert ObservabilityRepository(path).list_events() == ([original] if prior else [])
    mirror.emit.assert_not_called()


def test_serialization_error_rolls_back_without_mirroring(tmp_path):
    path = tmp_path / "events.db"
    mirror = Mock()
    service = ObservabilityService(str(path), agentic_adapter=mirror)
    with pytest.raises(TypeError):
        service.ingest_events([_event(0), replace(_event(1), payload={"invalid": object()})])
    assert ObservabilityRepository(path).list_events() == []
    mirror.emit.assert_not_called()


@pytest.mark.parametrize("kind", ["double", "instance", "class", "subclass"])
def test_injected_writers_keep_per_event_semantics(tmp_path, monkeypatch, kind):
    path = tmp_path / "events.db"
    mirror = Mock()
    service = ObservabilityService(str(path), agentic_adapter=mirror)
    delivered = []

    def record(event):
        if len(delivered) == 1:
            raise RuntimeError("writer failed")
        delivered.append(event)

    if kind == "double":
        service.repository = SimpleNamespace(record_event=record)
    elif kind == "instance":
        monkeypatch.setattr(service.repository, "record_event", record)
    elif kind == "class":
        monkeypatch.setattr(ObservabilityRepository, "record_event", lambda self, e: record(e))
    else:
        class Writer(ObservabilityRepository):
            def record_event(self, event):
                record(event)

        service.repository = Writer(path)
    with pytest.raises(RuntimeError, match="writer failed"):
        service.ingest_events([_event(0), _event(1), _event(2)])
    assert delivered == [_event(0)]
    assert ObservabilityRepository(path).list_events() == []
    mirror.emit.assert_not_called()


def test_mirror_can_only_observe_a_committed_batch(tmp_path):
    path = tmp_path / "events.db"
    mirror = Mock()
    service = ObservabilityService(str(path), agentic_adapter=mirror)
    events = [_event(0), _event(1)]

    def emit(batch):
        assert ObservabilityRepository(path).list_events() == batch
        raise RuntimeError("mirror failed")

    mirror.emit.side_effect = emit
    with pytest.raises(RuntimeError, match="mirror failed"):
        service.ingest_events(events)
    assert ObservabilityRepository(path).list_events() == events
    mirror.emit.assert_called_once_with(events)

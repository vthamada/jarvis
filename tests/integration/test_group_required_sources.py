"""Cobertura explícita no grupo: Core, leitor e memória reais; inferência sintética."""

import json
import sqlite3
from contextlib import closing

import pytest
from operational_service.adapters.local_report_reader import LocalReportReader, LocalReportReadError
from test_adaptive_group_dialogue import GREETING, OPEN, QUOTES, _host, _observe_reads
from test_durable_conversation_service import identity
from test_group_chat_review_once import finished, request
from test_group_send_once import root_message
from test_web_group_chat_flow import replies, roster

from apps.jarvis_api.contracts import ADAPTIVE_DIALOGUE_SCHEMA, LocalWebRejected
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration

ALL = "all_authorized"
SOURCES = ["documentation", "observability"]


def _required(group, agent):
    return dict(root_message(group, [agent["agent_id"]]), content=OPEN, coverage=ALL)


def _quotes(result):
    return [json.loads(line.removeprefix("Observed quote: "))
            for line in result["response_text"].splitlines()
            if line.startswith("Observed quote: ")]


def _assert_bound_receipt(service, owner, values, receipt):
    assert service.group_run(owner, receipt["run_id"]) == receipt
    assert service.group_send(owner, **values) == receipt
    without = {key: value for key, value in values.items() if key != "coverage"}
    for changed in (without, dict(values, coverage="optional")):
        with pytest.raises(LocalWebRejected):
            service.group_send(owner, **changed)


def test_required_group_sources_bind_both_citations_and_receipt(tmp_path, monkeypatch):
    reads = _observe_reads(monkeypatch)
    owner = identity("a")
    with _host(tmp_path, maximum=5) as (service, profile, peer):
        author, reviewer, group = roster(service, owner)
        values = _required(group, author)
        receipt = finished(service, owner, values)
        assert receipt["status"] == "completed" and receipt["error_code"] is None
        page = service.group_chat(owner, group["group_id"])
        answer, = replies(page)
        assert answer["speaker_agent_id"] == author["agent_id"]
        assert answer["projection"]["schema_version"] == ADAPTIVE_DIALOGUE_SCHEMA
        result = answer["projection"]["result"]
        assert result["dialogue_tools_status"] == "completed" and result["authority"] == "none"
        assert result["dialogue_tools_observation_count"] == 2
        evidence = [item["text"] for item in peer.payloads[-1]["observations"]]
        assert _quotes(result) == QUOTES == evidence
        progress = [payload["continuation"] for payload in peer.payloads]
        assert [p["required_unread_resource_ids"] for p in progress] == [SOURCES, SOURCES[1:], []]
        assert all(p["allowed_response_kinds"] == ["tool_call"] for p in progress[:2])
        _assert_bound_receipt(service, owner, values, receipt)

        # A resposta válida pode ser delegada ou revisada, mas não com este contrato de leitura.
        review = request(group, answer, reviewer)
        handoff = {key: value for key, value in review.items() if key != "review_key"}
        for child in (handoff, review):
            with pytest.raises(LocalWebRejected):
                service.group_send(owner, **child, coverage=ALL)
        assert service.group_chat(owner, group["group_id"]) == page
        assert len(peer.payloads) == profile.application_turns_reserved == 3
        assert reads == SOURCES

        # A mesma chave tampouco pode transformar pedido opcional em obrigatório.
        optional = dict(root_message(group, [author["agent_id"]]), content=GREETING,
                        send_key="f" * 32)
        original = finished(service, owner, optional)
        assert original["status"] == "completed"
        with pytest.raises(LocalWebRejected):
            service.group_send(owner, **optional, coverage=ALL)
        assert service.group_send(owner, **optional) == original
        assert len(peer.payloads) == profile.application_turns_reserved == 4 and reads == SOURCES


def test_unavailable_second_source_preserves_partial_without_forward_or_replay(
    tmp_path, monkeypatch,
):
    read = LocalReportReader.read
    verified = []

    def outage(reader, resource, **kwargs):
        if resource == "observability":
            raise LocalReportReadError("report_unavailable")
        text = read(reader, resource, **kwargs)
        verified.append(text)
        return text

    owner = identity("a")
    with monkeypatch.context() as offline, _host(tmp_path) as (service, profile, peer):
        offline.setattr(LocalReportReader, "read", outage)
        reads = _observe_reads(offline)
        author, reviewer, group = roster(service, owner)
        values = _required(group, author)
        receipt = finished(service, owner, values)
        assert receipt["status"] == "failed" and receipt["error_code"] == "group_chat_report_gap"
        page = service.group_chat(owner, group["group_id"])
        answer, = replies(page)
        assert answer["projection"]["schema_version"] == ADAPTIVE_DIALOGUE_SCHEMA
        result = answer["projection"]["result"]
        assert result["dialogue_tools_status"] == "partial"
        assert result["dialogue_tools_error_code"] == "report_gap"
        assert result["dialogue_tools_observation_count"] == 1 and result["authority"] == "none"
        assert _quotes(result) == verified == QUOTES[:1]
        assert QUOTES[1] not in result["response_text"] and "observability.txt" not in str(page)
        assert dialogue_tools_narration(result, adaptive=True) is None
        assert peer.payloads[-1]["continuation"]["required_unread_resource_ids"] == SOURCES[1:]
        _assert_bound_receipt(service, owner, values, receipt)
        assert len(peer.payloads) == profile.application_turns_reserved == 2 and reads == SOURCES

    # O leitor agora está disponível e a cota está cheia. Nenhum deles deve ser usado.
    reads = _observe_reads(monkeypatch)
    owner = identity("b")
    with _host(tmp_path) as (service, profile, peer):
        _assert_bound_receipt(service, owner, values, receipt)
        assert service.group_chat(owner, group["group_id"]) == page
        review = request(group, answer, reviewer)
        handoff = {key: value for key, value in review.items() if key != "review_key"}
        for child in (review, handoff):
            with pytest.raises(LocalWebRejected):
                service.group_send(owner, **child)
        assert service.group_chat(owner, group["group_id"]) == page
        assert not reads and not peer.payloads and profile.application_turns_reserved == 0


@pytest.mark.parametrize("changed", [("documentation", "outsider"), ()])
def test_history_rejects_changed_or_missing_group_contract_after_reopen(tmp_path, changed):
    owner = identity("a")
    with _host(tmp_path) as (service, _, _):
        author, _, group = roster(service, owner)
        receipt = finished(service, owner, _required(group, author))
        assert receipt["status"] == "completed"
        path = service.runtime_dir / "memory.db"
    with closing(sqlite3.connect(path)) as db, db:
        if changed:
            row = db.execute(
                "UPDATE collaboration_chat_reports SET required_reports=? WHERE run_id=?",
                (json.dumps(changed), receipt["run_id"]),
            )
        else:
            row = db.execute("DELETE FROM collaboration_chat_reports WHERE run_id=?",
                             (receipt["run_id"],))
        assert row.rowcount == 1
    with _host(tmp_path) as (service, profile, peer):
        with pytest.raises(LocalWebRejected):
            service.group_chat(identity("b"), group["group_id"])
        assert not peer.payloads and profile.application_turns_reserved == 0


@pytest.mark.parametrize("mode", ["duplicate", "all_unavailable", "second_available"])
def test_first_read_unavailable_guards_duplicates_and_preserves_independent_work(
    tmp_path, monkeypatch, mode,
):
    read = LocalReportReader.read

    def outage(reader, resource, **kwargs):
        if mode == "second_available" and resource == "observability":
            return read(reader, resource, **kwargs)
        raise LocalReportReadError("report_unavailable")

    def select(payload, proposal):
        # MixedPeer numbers calls by successful observations: on failure its
        # second proposal repeats read-1. The other arms follow host IDs.
        if mode != "duplicate":
            proposal["call_id"] = payload["continuation"]["suggested_call_id"]

    monkeypatch.setattr(LocalReportReader, "read", outage)
    attempts = _observe_reads(monkeypatch)
    owner = identity("a")
    with _host(tmp_path) as (service, profile, peer):
        peer.after = select
        author, _, group = roster(service, owner)
        values = _required(group, author)
        receipt = finished(service, owner, values)
        assert receipt["status"] == "failed"
        answers = replies(service.group_chat(owner, group["group_id"]))
        if mode == "second_available":
            answer, = answers
            result = answer["projection"]["result"]
            assert _quotes(result) == QUOTES[1:]
            assert receipt["error_code"] == "group_chat_report_gap"
            assert result["dialogue_tools_status"] == "partial"
        else:
            assert receipt["error_code"] != "group_chat_report_gap"
            assert not answers
        _assert_bound_receipt(service, owner, values, receipt)
        assert attempts == (SOURCES[:1] if mode == "duplicate" else SOURCES)
        assert len(peer.payloads) == profile.application_turns_reserved == 2
        assert peer.payloads[1]["continuation"]["unread_resource_ids"] == SOURCES[1:]
        assert all(not p.get("observations") for p in peer.payloads)


@pytest.mark.parametrize("enabled", [True, False])
def test_coverage_needs_opt_in_key_and_one_explicit_target(tmp_path, monkeypatch, enabled):
    owner = identity("a")
    reads = _observe_reads(monkeypatch)
    with _host(tmp_path, enabled=enabled) as (service, profile, peer):
        first, second, group = roster(service, owner)
        values = _required(group, first)
        before = service.group_chat(owner, group["group_id"])
        invalid = [values] if not enabled else [
            {key: value for key, value in values.items() if key != "send_key"},
            dict(values, recipient_ids=[], content="@Pesquisador olá"),
            dict(values, recipient_ids=[first["agent_id"], second["agent_id"]]),
            dict(values, consent=False),
            *(dict(values, coverage=value)
              for value in ("", "ALL_AUTHORIZED", "all", False, True, 1, SOURCES, {})),
        ]
        for body in invalid:
            with pytest.raises(LocalWebRejected):
                service.group_send(owner, **body)
        assert service.group_chat(owner, group["group_id"]) == before
        assert not reads and not peer.payloads and profile.application_turns_reserved == 0

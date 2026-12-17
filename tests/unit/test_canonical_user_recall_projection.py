"""Host-selected USER recall does not spend its budget on omitted assistant text."""

import json
from dataclasses import replace

import pytest
from memory_service.repository import StoredTurn
from orchestrator_service.canonical_history import select_canonical_history

from shared.conversation_recall import (
    conversation_recall_payload,
    records_from_history,
    validate_recall,
)

MARKER = "[Prior assistant output omitted from this USER-recall context; not evidence.]"


def turn(query="My preference is café azul.", response="Native assistant response.", **options):
    return StoredTurn(**({"session_id": "session-1", "mission_id": None, "user_id": "user-1",
                         "request_content": query, "response_text": response,
                         "intent": "general_assistance", "timestamp": "2026-11-04T12:00:00Z"}
                        | options))


def select(rows, **options):
    return select_canonical_history(rows, subject_id="user-1", session_id="session-1", **options)


def test_long_assistant_prefixes_preserve_both_exact_user_queries_only_in_opt_in():
    rows = [turn("Olá, JARVIS!", "a" * 3415), turn("Compare the selected reports.", "b" * 3404)]
    before = list(rows)
    legacy = select(rows)
    assert [item.query for item in legacy] == [rows[1].request_content]
    projected = select(rows, user_recall_only=True)
    assert [item.query for item in projected] == [row.request_content for row in rows]
    assert [item.response for item in projected] == [MARKER, MARKER]
    assert rows == before
    assert sum(len(item.query) + len(item.response) for item in projected) <= 4000


@pytest.mark.parametrize("response", [
    r'Literal quote: "Ol\\u00e1, JARVIS!"',
    "password=synthetic-secret-never-admitted", r"C:\Private\never-admitted.txt",
])
def test_omitted_assistant_secret_or_escaped_quote_does_not_drop_benign_user(response):
    row = turn(response=response)
    assert select([row]) == ()
    result = select([row], user_recall_only=True)
    assert len(result) == 1 and result[0].query == row.request_content
    assert result[0].response == MARKER
    payload = conversation_recall_payload(records_from_history(
        result, "a" * 64, "What is my preference?",
    ))
    assert response not in json.dumps(payload, ensure_ascii=False)
    assert payload["records"][0]["content"] == row.request_content
    assert payload["records"][1]["content"] == MARKER


@pytest.mark.parametrize("query", ["password=synthetic-user-secret", r"C:\Private\client.txt"])
def test_sensitive_user_is_still_excluded_in_both_modes(query):
    row = turn(query=query)
    assert select([row]) == select([row], user_recall_only=True) == ()


def test_owner_session_complete_query_and_same_three_pair_budget_are_preserved():
    rows = [turn("x" * 1250 + str(index)) for index in range(6)]
    result = select(rows, user_recall_only=True)
    assert len(result) == 3
    assert [item.query for item in result] == [row.request_content for row in rows[-3:]]
    assert all(item.response == MARKER for item in result)
    assert sum(len(item.query) + len(item.response) for item in result) <= 4000
    assert select([replace(rows[0], user_id="another-user")], user_recall_only=True) == ()
    assert select([replace(rows[0], session_id="another-session")], user_recall_only=True) == ()
    assert select([turn("x" * 4001)], user_recall_only=True) == ()


def test_total_character_cap_still_excludes_whole_pairs_without_clipping():
    rows = [turn(str(index) + "x" * 1300) for index in range(3)]
    result = select(rows, user_recall_only=True)
    assert [item.query for item in result] == [row.request_content for row in rows[-2:]]
    assert sum(len(item.query) + len(item.response) for item in result) <= 4000


@pytest.mark.parametrize("value", [None, 0, 1, "true", [], {}])
def test_user_recall_projection_flag_requires_a_literal_boolean(value):
    with pytest.raises(ValueError, match="invalid_history_projection"):
        select([turn()], user_recall_only=value)


def test_fixed_host_omission_marker_never_becomes_a_user_declaration():
    history = select([turn()], user_recall_only=True)
    context = records_from_history(history, "a" * 64, "What did I previously say?")
    assistant = next(row for row in context.records if row.speaker == "assistant")
    assert assistant.content == MARKER
    user = next(row for row in context.records if row.speaker == "user")
    assert user.content == turn().request_content
    with pytest.raises(ValueError):
        validate_recall(json.dumps({"status": "found", "value": MARKER,
                                   "source_id": assistant.source_id, "quote": MARKER}), context)

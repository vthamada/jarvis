"""Execution control and stable namespace contracts; no model account or IO."""

import hashlib
import json
from threading import Thread

import pytest

from apps.jarvis_api.contracts import LocalWebRejected
from apps.jarvis_api.group_chat_execution import ApplicationBudget
from shared.group_chat import group_identity_values, group_request_id

GROUP = "group-" + "a" * 32
AGENT = "agent-" + "b" * 32


def test_group_identity_is_domain_separated_stable_and_same_native_ref_shape():
    material = '["jarvis-group-chat-v1","operator://local-workspace","' + GROUP
    material += '"]'
    expected = hashlib.sha256(material.encode("ascii")).hexdigest()[:32]
    first = group_identity_values(GROUP, AGENT)
    assert first == tuple(kind + "://web-live/" + expected
                          for kind in ("session", "operator", "user"))
    assert first == group_identity_values(GROUP, AGENT)
    assert first != group_identity_values("group-" + "c" * 32, AGENT)
    assert first == group_identity_values(GROUP, "agent-" + "c" * 32)
    assert first[0][-32:] != AGENT[-32:]


def test_request_identity_is_exactly_bound_to_run_and_recipient():
    run = "group-run-" + "c" * 32
    material = json.dumps(["jarvis-group-run-v1", run, AGENT], ensure_ascii=True,
                          separators=(",", ":"))
    expected = "web-request-" + hashlib.sha256(material.encode("ascii")).hexdigest()[:32]
    assert group_request_id(run, AGENT) == expected
    assert group_request_id(run, AGENT) != group_request_id(run, "agent-" + "d" * 32)
    with pytest.raises(ValueError, match="invalid_group_chat_identity"):
        group_request_id(run + "\n", AGENT)


@pytest.mark.parametrize("group,agent", [
    (None, AGENT), (GROUP, None), ("../" + GROUP, AGENT), (GROUP, AGENT + "\n"),
    (GROUP.upper(), AGENT), (GROUP, "agent-short"), (True, AGENT), (GROUP, {}),
])
def test_invalid_group_identity_is_rejected(group, agent):
    with pytest.raises(ValueError, match="^invalid_group_chat_identity$"):
        group_identity_values(group, agent)


@pytest.mark.parametrize("maximum", [0, 13, True, "12", None, 1.0])
def test_budget_requires_explicit_bounded_integer(maximum):
    with pytest.raises(LocalWebRejected, match="group_chat_refused"):
        ApplicationBudget(maximum=maximum)


def test_budget_is_shared_atomic_and_cannot_reserve_a_thirteenth_attempt():
    budget = ApplicationBudget(maximum=12)
    results = []

    def attempt():
        try:
            budget.reserve()
            results.append("reserved")
        except LocalWebRejected as error:
            results.append(error.code)

    workers = [Thread(target=attempt) for _ in range(30)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    assert results.count("reserved") == budget.used == budget.maximum == 12
    assert results.count("group_chat_budget_exhausted") == 18
    with pytest.raises(AttributeError):
        budget.maximum = 99
    with pytest.raises(AttributeError):
        budget.used = 0
    assert json.dumps({"used": budget.used}) == '{"used": 12}'

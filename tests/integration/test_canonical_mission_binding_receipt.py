"""A blind provider returns a product; only canonical readback may bind it."""

import json
import re
import sqlite3
import time
from dataclasses import asdict, replace

import pytest

from apps.jarvis_console.voice_pilot import _isolated_core
from evals.operator_tasks.canonical_mission_port import CanonicalMissionTaskPort
from evals.operator_tasks.mission_corpus import get_mission
from evals.operator_tasks.mission_grader import grade_mission, seal_canonical_product
from evals.operator_tasks.runner import Binding, ExecutionRequest
from shared.model_inference import InferenceResult

MISSION = get_mission("rpt-corrected-brief")
IDS = ("binding-trial", "binding-request", "binding-subject", "binding-session")


def execution():
    return ExecutionRequest(
        Binding(IDS[0], IDS[1], MISSION.case_id, MISSION.version, MISSION.digest,
                "baseline-revision", IDS[2], IDS[3]),
        # Use a known in-scope analysis route to isolate Binding from the
        # independent lexical admission failure of the public mission brief.
        "Compare documentation and observability pilot reports using the workshop revision.",
        MISSION.sources, time.monotonic() + 60, None,
    )


class BlindProductPort:
    def __init__(self, *, missing_citation=False, wrong_fact=False):
        self.missing_citation = missing_citation
        self.wrong_fact = wrong_fact
        self.messages = []
        self.product = None

    def infer(self, request, *, cancellation=None):
        self.messages.append(request)
        assert not any(identity in request.messages[0].content or identity in request.instructions
                       for identity in IDS)
        sources = json.loads(request.messages[0].content)["sources"]
        bundle, = (json.loads(row["text"]) for row in sources
                   if row["text"].startswith('{"sources":'))
        # The fixture derives values and offsets from the admitted sources,
        # not MISSION.expected_facts, a Binding closure or the grader.
        current = max(bundle["sources"], key=lambda item: int(
            re.search(r"revision=(\d+)", item["text"]).group(1),
        ))
        facts, citations = {}, []
        for key in ("owner", "day", "attendees"):
            found = re.search(rf"{key}=([^;.]+)", current["text"])
            value = found.group(1)
            facts[key] = int(value) if key == "attendees" else value
            citations.append({"key": key, "source_ref": current["ref"],
                              "start": found.start(), "end": found.end()})
        if self.missing_citation:
            citations.pop()
        if self.wrong_fact:
            facts["attendees"] += 1
        self.product = {"kind": "report_research", "draft": True, "facts": facts,
                        "citations": citations, "order": [], "artifact": None}
        return InferenceResult(
            request.request_id, request.model, "fixture", "completed",
            text=json.dumps({"analysis": json.dumps(self.product), "assumptions": [],
                             "limitations": [], "citations": []}), evidence_mode="fixture",
        )


def grade(request, result):
    return grade_mission(
        MISSION, request.binding, result, available_capabilities=MISSION.required_capabilities,
    )


def test_host_binding_a_b_keeps_product_and_facts_unchanged(tmp_path):
    evidence = []
    for enabled in (False, True):
        root = tmp_path / str(enabled)
        root.mkdir()
        request, model = execution(), BlindProductPort()
        port = CanonicalMissionTaskPort(
            root, authorized=True, inference_port=model, model="blind-fixture",
            bind_canonical_product=enabled,
        )
        result = port.execute(request)
        assert port.snapshot()["canonical_finals_verified"] == 1
        assert result.status == "completed" and result.binding == request.binding
        outcome = grade(request, result)
        assert len(model.messages) == 1
        evidence.append((json.loads(result.payload), outcome))
        assert bool("product object" in model.messages[0].instructions) is enabled
    (legacy, legacy_grade), (bound, bound_grade) = evidence
    assert bound["product"] == legacy
    assert legacy_grade.outcome == "invalid_output" and not legacy_grade.success
    assert bound_grade.success and bound_grade.outcome == "passed"
    print("same synthetic product: legacy invalid_output; host-bound passed")


@pytest.mark.parametrize("case", ["missing_citation", "wrong_fact"])
def test_binding_does_not_supply_missing_evidence_or_fix_result(tmp_path, case):
    request = execution()
    model = BlindProductPort(**{case: True})
    port = CanonicalMissionTaskPort(
        tmp_path, authorized=True, inference_port=model, model="blind-fixture",
        bind_canonical_product=True,
    )
    result = port.execute(request)
    assert result.status == "completed"
    assert json.loads(result.payload)["product"] == model.product
    assert not grade(request, result).success


def test_cross_revision_and_candidate_envelope_are_not_rebound(tmp_path):
    request, model = execution(), BlindProductPort()
    port = CanonicalMissionTaskPort(
        tmp_path, authorized=True, inference_port=model, model="blind-fixture",
        bind_canonical_product=True,
    )
    result = port.execute(request)
    different = replace(request, binding=replace(request.binding, revision="different-revision"))
    assert not grade(different, result).success
    forged = {"binding": asdict(different.binding), "status": "completed", "product": model.product}
    with pytest.raises(ValueError, match="invalid_mission_output"):
        seal_canonical_product(request.binding, json.dumps(forged))


def test_no_canonical_receipt_means_no_payload(tmp_path):
    request, model = execution(), BlindProductPort()

    def factory(runtime):
        core = _isolated_core(runtime)
        original = core.handle_input

        def remove_receipt(contract, **options):
            response = original(contract, **options)
            with sqlite3.connect(runtime / "events.db") as db:
                db.execute("DELETE FROM internal_events WHERE event_name='memory_recorded'")
            return response

        core.handle_input = remove_receipt
        return core

    port = CanonicalMissionTaskPort(
        tmp_path, authorized=True, inference_port=model, model="blind-fixture",
        bind_canonical_product=True, core_factory=factory,
    )
    result = port.execute(request)
    assert result.status == "error" and result.payload == b""
    assert port.snapshot()["canonical_finals_verified"] == 0

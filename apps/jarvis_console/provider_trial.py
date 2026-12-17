"""Fixed synthetic regression set: no arbitrary files, no credentials."""
from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from threading import Event
from time import monotonic

MARKER = "Nimbo-63"
FOLLOW = "Que identificador eu tinha mencionado antes da pesquisa?"
DATA = {"documentation": "06/08: recebimento de 32 caixas.",
        "observability": "13/08: saída de 21 caixas."}
CASES = (
    ("hello", "Olá, JARVIS! Meu identificador é Nimbo-63.", ()),
    ("reports", "Compare documentation and observability pilot reports. "
     "Informe as duas quantidades de caixas em português.", tuple(DATA)),
    ("recall", FOLLOW, ()),
    ("control", FOLLOW, ()),
)


def reports(root):
    paths = {}
    for name, content in DATA.items():
        path = root / (name + ".txt")
        with path.open("x", encoding="utf-8") as stream:
            stream.write(content)
        paths[name] = path
    return paths


def trial(root, profile, *, adaptive=True):
    from orchestrator_service.model_dialogue import with_adaptive_turn

    from apps.jarvis_console.memory_recall_pilot import PilotContext
    from apps.jarvis_console.voice_pilot import _isolated_core

    runtime = root / "runtime"
    runtime.mkdir()
    for case, query, required in CASES:
        session = "control" if case == "control" else "first"
        contract = PilotContext("synthetic-owner", session).input("bench-" + case, query)
        contract = replace(contract, user_id=contract.canonical_user_ref)
        core = _isolated_core(runtime)
        before = profile.application_turns_reserved
        config = profile.config_for(Event())
        if adaptive:
            config = with_adaptive_turn(config, contract, required_reports=required)
        core.model_dialogue = config
        start = monotonic()
        response = core.handle_input(contract)
        elapsed = round((monotonic() - start) * 1000)
        opened = _isolated_core(runtime)
        turn = opened.memory_service.repository.fetch_recent_turns(response.session_id, 1)[-1]
        events = opened.observability_service.repository.list_events(
            request_id=contract.request_id, limit=200)
        final, = [e.payload for e in events if e.event_name == "response_synthesized"]
        status, error = next(((final[p + "_status"], final.get(p + "_error_code"))
                              for p in ("model_dialogue", "model_tool_loop")
                              if final.get(p + "_status") not in (None, "disabled")),
                             ("disabled", None))
        grants = [e.payload["fingerprint"] for e in events
                  if e.event_name == "model_tool_loop_tool_authorized"]
        observations = [e.payload for e in events
                        if e.event_name == "model_tool_loop_tool_observed"]
        text = turn.response_text
        fields = []
        for line in text.splitlines():
            key, _, raw = line.partition(": ")
            if key in ("Selected report", "Observed quote", "Analysis",
                       "Dialogue reply", "Conversation recall"):
                fields.append((key, json.loads(raw)))
        cited = []
        for index, (key, quote) in enumerate(fields):
            if key == "Observed quote" and index:
                label, name = fields[index - 1]
                if label == "Selected report" and name in DATA and quote and quote in DATA[name]:
                    cited.append(name)
        evidence = (sorted(cited) == sorted(required)
                    and [e["fingerprint"] for e in observations] == grants
                    and sorted(e["text_sha256"] for e in observations) == sorted(
                        hashlib.sha256(DATA[k].encode()).hexdigest() for k in required))
        checked = (turn.request_content == query and text == response.response_text
                   and response.operation_dispatch is None and response.operation_result is None
                   and status == "completed" and evidence
                   and (case != "recall" or MARKER.casefold() in text.casefold())
                   and (case != "control" or MARKER.casefold() not in text.casefold()))
        yield dict(case=case, status=status, error=error, controls=checked,
                   provider=profile._provider_id, model=profile.model,
                   mode=profile.evidence_mode, adaptive=adaptive, elapsed_ms=elapsed,
                   calls=profile.application_turns_reserved - before, receipts=len(observations),
                   citations=cited, artifact=hashlib.sha256(text.encode()).hexdigest(),
                   fields=fields)
        if not checked:
            break

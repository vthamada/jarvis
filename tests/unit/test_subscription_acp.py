"""Synthetic ACP peers only: no installed agent, user profile or network required."""

import json
import subprocess
import sys
from io import BytesIO
from threading import Event, Timer
from unittest.mock import Mock

import pytest

from apps.jarvis_console.acp_client import AcpError, run_acp


def _reply(number, **result):
    return {"id": number, "result": result}


def _update(kind, session="s", **fields):
    return {
        "method": "session/update",
        "params": {"sessionId": session, "update": {"sessionUpdate": kind, **fields}},
    }


def _options(model):
    return [{
        "id": "model-selector", "category": "model", "type": "select",
        "currentValue": model, "options": [{"options": [{"value": "new"}]}],
    }]


_INIT = _reply(1, protocolVersion=1)
_NEW = _reply(2, sessionId="s")
_TEXT = _update("agent_message_chunk", content={"type": "text", "text": "Olá"})


class _Capture(BytesIO):
    def close(self):
        if not self.closed:
            self.messages = [json.loads(row) for row in self.getvalue().splitlines()]
        super().close()


def _run(*rows, model=None, failure=None, split_level=False, prompt="Olá\nmundo"):
    wire = b"".join(
        json.dumps({"jsonrpc": "2.0", **row}).encode() + b"\n" for row in rows
    )
    peer = Mock(stdin=_Capture(), stdout=BytesIO(wire), stderr=BytesIO(b"private"))
    peer.poll.return_value = None
    try:
        result = run_acp(
            process=peer, prompt=prompt, cwd="/empty", split_level=split_level,
            timeout_seconds=3, cancellation=None, model=model,
        )
    except AcpError as error:
        assert str(error) == error.code == failure
        result = None
    else:
        assert failure is None
    peer.kill.assert_called_once()
    peer.wait.assert_called_once()
    assert peer.stdin.closed and peer.stdout.closed and peer.stderr.closed
    return result, peer.stdin.messages


def test_legacy_composite_model_requires_two_menus_and_no_prompt_on_probe():
    selectors = [
        dict(id=key, category=key, type="select", currentValue=value, options=[dict(value=value)])
        for key, value in (("model", "gemini-4-neon"), ("thought_level", "high"))
    ]
    models = dict(currentModelId="gemini-4-neon-high",
                  availableModels=[dict(modelId="gemini-4-neon-high")])
    new = _reply(2, sessionId="s", configOptions=selectors, models=models)
    result, sent = _run(_INIT, new, split_level=True, prompt=None)
    assert result == dict(model="gemini-4-neon", status="session_created")
    assert [r["method"] for r in sent] == ["initialize", "session/new"]
    _run(_INIT, new, failure="model_unconfirmed")
    for changed in (dict(availableModels=[]), dict(currentModelId="gemini-4-neon-low")):
        bad = _reply(2, sessionId="s", configOptions=selectors, models={**models, **changed})
        _, sent = _run(_INIT, bad, split_level=True, failure="model_unconfirmed")
        assert len(sent) == 2
    selectors[1]["options"] = []
    _run(_INIT, new, split_level=True, failure="model_unconfirmed")


def test_acp_selects_confirmed_model_and_only_returns_answer_and_numeric_counts():
    result, sent = _run(
        _INIT, _reply(2, sessionId="s", configOptions=_options("old")),
        _reply(3, configOptions=_options("new")),
        _update("agent_thought_chunk", content={"type": "text", "text": "private"}),
        _TEXT, _update("usage_update", used=42, size=1000, cost={"amount": 3}),
        _update("agent_message_chunk", content={"type": "text", "text": "!"}),
        _reply(4, stopReason="end_turn", usage={"inputTokens": 10, "debug": "private"}),
        model="new",
    )
    assert result == {
        "text": "Olá!", "stop_reason": "end_turn", "model": "new",
        "usage": {"inputTokens": 10, "used": 42, "size": 1000},
    }
    assert [row["method"] for row in sent] == [
        "initialize", "session/new", "session/set_config_option", "session/prompt",
    ]
    assert sent[0]["params"]["clientCapabilities"] == {}
    assert sent[1]["params"] == {"cwd": "/empty", "mcpServers": []}
    assert sent[2]["params"] == {"sessionId": "s", "configId": "model-selector", "value": "new"}
    assert sent[3]["params"] == {
        "sessionId": "s", "prompt": [{"type": "text", "text": "Olá\nmundo"}],
    }


@pytest.mark.parametrize("method", [
    "session/request_permission", "fs/read_text_file", "fs/write_text_file",
    "terminal/create", "terminal/output", "arbitrary/method",
])
def test_agent_requests_are_refused_and_turn_aborted(method):
    _, sent = _run(
        _INIT, _NEW, _TEXT, {"id": "r", "method": method, "params": {"sessionId": "s"}},
        _reply(3, stopReason="end_turn"), failure="action_denied",
    )
    assert sent[-2]["id"] == "r"
    if method == "session/request_permission":
        assert sent[-2]["result"] == {"outcome": {"outcome": "cancelled"}}
    else:
        assert sent[-2]["error"]["code"] == -32601
    assert sent[-1]["method"] == "session/cancel"


@pytest.mark.parametrize(("rows", "failure"), [
    ([_reply(1, protocolVersion=2)], "protocol_error"),
    ([_INIT, {"id": 2, "error": {"code": -32000, "message": "private"}}], "auth_required"),
    ([_INIT, _reply(2, sessionId="s", modes={"currentModeId": "auto"})], "action_denied"),
    ([_INIT, _NEW, _update("tool_call")], "action_denied"),
    ([_INIT, _NEW, _update("tool_call_update")], "action_denied"),
    ([_INIT, _NEW, _update("agent_message_chunk", session="other")], "protocol_error"),
    ([_INIT, _NEW, _TEXT, _reply(4, stopReason="end_turn")], "protocol_error"),
    ([_INIT, _NEW, _TEXT, _reply(3, stopReason="max_tokens")], "incomplete_turn"),
    ([_INIT, _NEW, _reply(3, stopReason="end_turn")], "empty_response"),
    ([_INIT, _NEW, _TEXT], "transport_error"),
    ([_INIT, _NEW, _update("agent_message_chunk", content="x" * (1 << 20))], "output_limit"),
])
def test_acp_fails_closed(rows, failure):
    _, sent = _run(*rows, failure=failure)
    assert "authenticate" not in [row["method"] for row in sent]


@pytest.mark.parametrize("setup", [
    [_NEW],
    [_reply(2, sessionId="s", configOptions=_options("old")), _reply(3)],
    [
        _reply(2, sessionId="s", configOptions=_options("old")),
        _reply(3, configOptions=_options("old")),
    ],
])
def test_unknown_or_unconfirmed_model_never_receives_prompt(setup):
    _, sent = _run(_INIT, *setup, model="new", failure="model_unconfirmed")
    assert "session/prompt" not in [row["method"] for row in sent]


def test_model_drift_invalidates_partial_answer():
    _run(
        _INIT, _reply(2, sessionId="s", configOptions=_options("new")),
        _TEXT, _update("config_option_update", configOptions=_options("old")),
        model="new", failure="model_unconfirmed",
    )


@pytest.mark.parametrize("cancel", [True, False])
def test_stalled_process_is_reaped(cancel):
    child = subprocess.Popen(
        [sys.executable, "-I", "-u", "-c", "import time; time.sleep(10)"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    event = Event()
    timer = Timer(0.1, event.set)
    if cancel:
        timer.start()
    try:
        with pytest.raises(AcpError) as failure:
            run_acp(
                process=child, prompt="turn", cwd="/empty", timeout_seconds=3 if cancel else 0.1,
                cancellation=event,
            )
        assert failure.value.code == ("cancelled" if cancel else "timeout")
        assert child.poll() is not None
        assert child.stdin.closed and child.stdout.closed and child.stderr.closed
    finally:
        timer.cancel()
        if child.poll() is None:
            child.kill()
            child.wait(timeout=2)

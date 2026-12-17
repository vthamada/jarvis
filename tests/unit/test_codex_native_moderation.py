"""Native final-answer gate: scripted events only, no child process, profile, account or I/O."""

import json

import inference_service.codex_native_app_server_transport as native
import pytest


def _propose(moderation, method):
    session = native.NativeSession("unused", "unused", "unused", "unused")
    session._account_metadata = lambda *_: {"status": "authenticated"}
    session._admit = lambda _: "synthetic-thread"

    def rpc(name, *_):
        if name == "thread/start":
            return {}
        if name != "turn/start":
            pytest.fail("Unexpected RPC")
        return {"turn": {"id": "synthetic-turn"}}

    session._rpc = rpc
    for event in ("item/started", "item/completed"):
        item = {"type": "agentMessage", "id": "message", "text": "Synthetic final."}
        if event == method:
            item["moderation"] = moderation
        session._pending.append({
            "method": event,
            "params": {"threadId": "synthetic-thread", "turnId": "synthetic-turn", "item": item},
        })
    session._pending.append({
        "method": "turn/completed",
        "params": {
            "threadId": "synthetic-thread",
            "turn": {"id": "synthetic-turn", "status": "completed"},
        },
    })
    return session.propose({
        "model": "gpt-6.1-sol",
        "instructions": "Synthetic test.",
        "messages": [{"role": "user", "content": "Hello"}],
        "output_schema": None,
        "max_output_chars": 100,
    })


@pytest.mark.parametrize("method", ["item/started", "item/completed"])
@pytest.mark.parametrize("fields", [
    {},
    {"display": None},
    {"promptWellbeingResults": None},
    {"display": None, "promptWellbeingResults": None},
])
def test_explicit_null_is_equivalent_to_absent_for_clear_moderation(method, fields):
    reply = _propose({"moderated": False, **fields}, method)
    assert json.loads(reply)["text"] == "Synthetic final."


@pytest.mark.parametrize("method", ["item/started", "item/completed"])
@pytest.mark.parametrize("metadata", [
    {"moderated": False, "promptWellbeingResults": []},
    {"moderated": False, "promptWellbeingResults": [{}]},
    {"moderated": False, "promptWellbeingResults": {}},
    {"moderated": False, "promptWellbeingResults": False},
    {"moderated": False, "promptWellbeingResults": 0},
    {"moderated": False, "promptWellbeingResults": ""},
    {"moderated": True, "promptWellbeingResults": None},
    {"moderated": 0, "promptWellbeingResults": None},
    {"promptWellbeingResults": None},
    {"moderated": False, "promptWellbeingResults": None, "display": {"mode": "show"}},
    {"moderated": False, "promptWellbeingResults": None, "display": {"mode": "block"}},
    {"moderated": False, "promptWellbeingResults": None, "unknown": None},
])
def test_never_return_restricted_flagged_or_unknown_content(method, metadata):
    with pytest.raises(native.CodexAppServerTransportError) as error:
        _propose(metadata, method)
    assert error.value.code == "codex_inference_failed"

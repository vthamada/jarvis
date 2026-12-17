"""One text-only ACP v1 turn over a caller-owned launch policy.

This client never offers tools. An agent can still act internally without requesting
permission: the launcher must independently constrain its process and working directory.
"""

import json
import math
import time
from contextlib import suppress
from queue import Empty, Queue
from subprocess import Popen, TimeoutExpired
from threading import Event, Lock, Thread
from typing import BinaryIO

_FRAME_LIMIT = 1 << 20
_STREAM_LIMIT = 4 << 20
_SAFE_MODES = ("default", "plan", "ask")
_COUNTERS = (
    "inputTokens", "outputTokens", "totalTokens", "cachedReadTokens",
    "cachedWriteTokens", "thoughtTokens", "used", "size",
)


class AcpError(RuntimeError):
    """Only bounded local codes cross the bridge, never raw agent diagnostics."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _object(value: object) -> dict:
    if not isinstance(value, dict):
        raise AcpError("protocol_error")
    return value


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise AcpError("protocol_error")
    return result


def _identifier(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        raise AcpError("protocol_error")
    if not value.isprintable():
        raise AcpError("protocol_error")
    return value


def _model_option(state: dict, *, split_level=False) -> dict:
    """Prefer v1 select options, tolerating legacy sessions with a known active model."""
    modes = state.get("modes")
    if modes is not None and _object(modes).get("currentModeId") not in _SAFE_MODES:
        raise AcpError("action_denied")
    options = state.get("configOptions")
    if options is None:
        options = []
    if not isinstance(options, list):
        raise AcpError("protocol_error")
    model = {}
    for entry in options:
        option = _object(entry)
        if "mode" in (option.get("category"), option.get("id")):
            if option.get("currentValue") not in _SAFE_MODES:
                raise AcpError("action_denied")
        if "model" in (option.get("category"), option.get("id")):
            if model:
                raise AcpError("model_unconfirmed")
            model = option
    models = state.get("models")
    legacy = _object(models).get("currentModelId") if models is not None else None
    if legacy is not None:
        if model and model.get("currentValue") != legacy:
            # agy 1.5.30 folds the selected reasoning level into the legacy ID.
            # Require both selectors and the full ID in their respective menus.
            levels = [o for o in options if o.get("id") == "thought_level"]
            level = levels[0] if len(levels) == 1 else {}
            base = _identifier(model["currentValue"])
            setting = level.get("currentValue")
            if not (split_level and model.get("id") == "model"
                    and level.get("category") == "thought_level"
                    and level.get("type") == model.get("type") == "select"
                    and setting in ("low", "medium", "high", "xhigh")
                    and legacy == f"{base}-{setting}"
                    and _offers(model, base) and _offers(level, setting)
                    and any(_object(item).get("modelId") == legacy
                            for item in models.get("availableModels", []))):
                raise AcpError("model_unconfirmed")
        return model or {"currentValue": legacy}
    return model


def _offers(option: dict, requested: str) -> bool:
    # ACP select menus may contain one layer of groups.
    for item in option.get("options", []):
        for choice in _object(item).get("options", [item]):
            if _object(choice).get("value") == requested:
                return True
    return False


class _Turn:
    def __init__(
        self, writer: BinaryIO, reader: BinaryIO, requested: str | None,
        cancellation: Event | None, deadline: float, split_level: bool = False,
    ):
        self.writer = writer
        self.split_level = split_level
        self.reader = reader
        self.requested = requested
        self.cancellation = cancellation
        self.deadline = deadline
        self.model: str | None = None
        self.session: str | None = None
        self.sequence = 0
        self.remaining = _STREAM_LIMIT
        self.chunks: list[str] = []
        self.usage: dict[str, int] = {}
        self.writing = Lock()
        self.prompt_sent = Event()

    def send(self, **message: object) -> None:
        wire = json.dumps({"jsonrpc": "2.0", **message}, ensure_ascii=False).encode() + b"\n"
        if len(wire) > _FRAME_LIMIT:
            raise AcpError("input_limit")
        with self.writing:
            # Recheck immediately before disclosing the prompt, even if the supervisor
            # is still waiting for a response to initialization or session setup.
            if "method" in message and "id" in message:
                if self.cancellation is not None and self.cancellation.is_set():
                    raise AcpError("cancelled")
                if time.monotonic() >= self.deadline:
                    raise AcpError("timeout")
            pending = memoryview(wire)
            while pending:
                written = self.writer.write(pending)
                if not written:
                    raise AcpError("transport_error")
                pending = pending[written:]
            self.writer.flush()

    def cancel(self) -> None:
        if self.prompt_sent.is_set():
            with suppress(OSError, ValueError, AcpError):
                self.send(method="session/cancel", params={"sessionId": self.session})

    def receive(self) -> dict:
        raw = self.reader.readline(min(self.remaining, _FRAME_LIMIT) + 1)
        if not raw:
            raise AcpError("transport_error")
        self.remaining -= len(raw)
        if self.remaining < 0 or len(raw) > _FRAME_LIMIT:
            raise AcpError("output_limit")
        if not raw.endswith(b"\n"):
            raise AcpError("protocol_error")
        message = _object(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_fields))
        if message.get("jsonrpc") != "2.0":
            raise AcpError("protocol_error")
        return message

    def deny(self, message: dict) -> None:
        request_id = message["id"]
        if type(request_id) not in (str, int):
            raise AcpError("protocol_error")
        if message["method"] == "session/request_permission":
            self.send(id=request_id, result={"outcome": {"outcome": "cancelled"}})
        else:
            self.send(id=request_id, error={"code": -32601, "message": "Method not found"})
        self.cancel()
        raise AcpError("action_denied")

    def counters(self, usage: dict) -> None:
        for name in _COUNTERS:
            count = usage.get(name)
            if type(count) is int and 0 <= count < 2**64:
                self.usage[name] = count

    def update(self, message: dict) -> None:
        if message["method"] != "session/update":
            raise AcpError("action_denied")
        params = _object(message.get("params"))
        if not self.session or params.get("sessionId") != self.session:
            raise AcpError("protocol_error")
        update = _object(params.get("update"))
        kind = update.get("sessionUpdate")
        if kind == "agent_message_chunk":
            content = _object(update.get("content"))
            if not self.prompt_sent.is_set() or content.get("type") != "text":
                raise AcpError("protocol_error")
            text = content.get("text")
            if not isinstance(text, str):
                raise AcpError("protocol_error")
            self.chunks.append(text)
        elif kind == "usage_update":
            self.counters(update)
        elif kind == "config_option_update":
            self.record_model(_model_option(update, split_level=self.split_level))
        elif kind == "current_mode_update":
            if update.get("currentModeId") not in _SAFE_MODES:
                raise AcpError("action_denied")
        elif kind not in (
            "agent_thought_chunk", "user_message_chunk", "available_commands_update",
            "session_info_update", "plan",
        ):
            self.cancel()
            raise AcpError("action_denied")

    def call(self, method: str, **params: object) -> dict:
        self.sequence += 1
        self.send(id=self.sequence, method=method, params=params)
        if method == "session/prompt":
            self.prompt_sent.set()
        while True:
            message = self.receive()
            if "method" in message:
                if "id" in message:
                    self.deny(message)
                self.update(message)
                continue
            if type(message.get("id")) is not int or message["id"] != self.sequence:
                raise AcpError("protocol_error")
            if "error" in message:
                if _object(message["error"]).get("code") == -32000:
                    raise AcpError("auth_required")
                raise AcpError("agent_error")
            return _object(message.get("result"))

    def record_model(self, option: dict) -> None:
        self.model = _identifier(option["currentValue"]) if option else None
        if self.requested is not None and self.model != self.requested:
            raise AcpError("model_unconfirmed")

    def run(self, prompt: str | None, cwd: str) -> dict:
        init = self.call(
            "initialize", protocolVersion=1, clientCapabilities={},
            clientInfo={"name": "jarvis", "version": "0.1.0"},
        )
        version = init.get("protocolVersion")
        if type(version) is not int or version != 1:
            raise AcpError("protocol_error")
        state = self.call("session/new", cwd=cwd, mcpServers=[])
        self.session = _identifier(state.get("sessionId"))
        option = _model_option(state, split_level=self.split_level)
        if self.requested is not None and option.get("currentValue") != self.requested:
            if option.get("type") != "select" or not _offers(option, self.requested):
                raise AcpError("model_unconfirmed")
            changed = self.call(
                "session/set_config_option", sessionId=self.session,
                configId=_identifier(option.get("id")), value=self.requested,
            )
            option = _model_option(changed, split_level=self.split_level)
        self.record_model(option)
        if prompt is None:
            if not self.model:
                raise AcpError("model_unconfirmed")
            return {"model": self.model, "status": "session_created"}
        result = self.call(
            "session/prompt", sessionId=self.session, prompt=[{"type": "text", "text": prompt}],
        )
        reason = result.get("stopReason")
        if reason != "end_turn":
            raise AcpError("cancelled" if reason == "cancelled" else "incomplete_turn")
        text = "".join(self.chunks)
        if not text.strip():
            raise AcpError("empty_response")
        text.encode("utf-8")  # Reject isolated surrogate escapes in otherwise valid JSON.
        self.counters(_object(result.get("usage") or {}))
        return {"text": text, "model": self.model, "stop_reason": reason, "usage": self.usage}


def _drain(stream: BinaryIO, replies: Queue) -> None:
    """Never keep stderr, even for authentication or startup failures."""
    remaining = _STREAM_LIMIT
    read = getattr(stream, "read1", stream.read)
    with suppress(OSError, ValueError), stream:
        while chunk := read(8192):
            remaining -= len(chunk)
            if remaining < 0:
                replies.put(AcpError("output_limit"))
                return


def _exchange(turn: _Turn, prompt: str | None, cwd: str, replies: Queue) -> None:
    with suppress(OSError, ValueError), turn.reader, turn.writer:
        try:
            replies.put(turn.run(prompt, cwd))
        except AcpError as error:
            replies.put(AcpError(error.code))
        except OSError:
            replies.put(AcpError("transport_error"))
        except (ValueError, KeyError, TypeError, RecursionError):
            replies.put(AcpError("protocol_error"))


def run_acp(
    *,
    process: Popen[bytes],
    prompt: str | None,
    cwd: str,
    timeout_seconds: float,
    cancellation: Event | None,
    model: str | None = None,
    split_level: bool = False,
) -> dict:
    """Take ownership of all three binary pipes, finish one turn and reap the agent."""
    workers: list[Thread] = []
    replies: Queue[dict | AcpError] = Queue()
    try:
        if process.stdin is None or process.stdout is None or process.stderr is None:
            raise AcpError("transport_error")
        if cancellation is not None and cancellation.is_set():
            raise AcpError("cancelled")
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise AcpError("timeout")
        deadline = time.monotonic() + timeout_seconds
        if prompt is not None and len(prompt) > _FRAME_LIMIT:
            raise AcpError("input_limit")
        turn = _Turn(process.stdin, process.stdout, model, cancellation, deadline, split_level)
        # Blocking pipe writes (including large prompts) must also obey the deadline.
        workers = [
            Thread(target=_drain, args=(process.stderr, replies), daemon=True),
            Thread(target=_exchange, args=(turn, prompt, cwd, replies), daemon=True),
        ]
        for worker in workers:
            worker.start()
        while True:
            remaining = deadline - time.monotonic()
            cancelled = cancellation is not None and cancellation.is_set()
            if cancelled or remaining <= 0:
                # A stalled agent might not read the cancellation either.
                notifier = Thread(target=turn.cancel, daemon=True)
                notifier.start()
                notifier.join(0.05)
                raise AcpError("cancelled" if cancelled else "timeout")
            try:
                reply = replies.get(timeout=min(remaining, 0.05))
            except Empty:
                continue
            if isinstance(reply, AcpError):
                raise reply
            if cancellation is not None and cancellation.is_set():
                raise AcpError("cancelled")
            if time.monotonic() >= deadline:
                raise AcpError("timeout")
            return reply
    finally:
        if process.poll() is None:
            with suppress(OSError):
                process.kill()
        with suppress(OSError, TimeoutExpired):
            process.wait(timeout=1)
        for worker in workers:
            if worker.ident is not None:
                worker.join(0.2)
        # A descendant may have inherited a pipe. Never contend on a still-blocked
        # worker's BufferedReader lock; each worker closes its own streams on exit.
        if not any(worker.is_alive() for worker in workers):
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream is not None:
                    with suppress(OSError):
                        stream.close()

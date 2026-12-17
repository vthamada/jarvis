"""Experimental, bounded stdio bridge; never an executor for Core tools.

The real route requires a pinned no-native-tools policy and a single-forward
relay for this exact CLI. A loopback peer and an injected process are fixtures.
No personal Codex profile/configuration is opened or modified by this adapter.
"""

from __future__ import annotations

import hashlib
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from inference_service.codex_app_server_relay import (
    CodexAppServerRelayError,
    CodexSingleRequestRelay,
)

CODEX_APP_SERVER_ERROR_CODES = frozenset(
    {
        "codex_not_authorized",
        "codex_invalid_request",
        "codex_timeout",
        "codex_cancelled",
        "codex_protocol_error",
        "codex_process_failed",
        "codex_cleanup_failed",
        "codex_unsafe_config",
        "codex_unsupported_version",
        "codex_inference_failed",
        "codex_output_limit",
        "codex_transport_failed",
    }
)
CLI_SHA256 = "3097c909fb6d5cd63510d44aceb1d42df9f6e85722a3e447e477def1ecf60e16"
# No live authority is granted by supplying an arbitrary catalog or test receipt.
REVIEWED_CATALOG_SHA256 = "3ec9eea4a4401a40887243c732dd70a5184a546d315d89ca8010206666c7afee"
_MODEL = "gpt-6.1-sol"
_MAX_LINE = 512_000
_MAX_WIRE = 4_000_000


class CodexAppServerTransportError(Exception):
    def __init__(self, code, status="failed"):
        self.code, self.status = code, status
        super().__init__(code if code in CODEX_APP_SERVER_ERROR_CODES else "codex_transport_failed")


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate_key")
        result[key] = value
    return result


def _decode(raw):
    def invalid(_value):
        raise ValueError("nonfinite")

    value = json.loads(
        raw.decode("utf-8", "strict"), object_pairs_hook=_pairs, parse_constant=invalid
    )
    json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8", "strict")
    return value


def _admit_thread(value, work):
    """Pin the returned provider, isolation and absence of inherited instructions."""

    def same_path(path):
        return type(path) is str and Path(path).is_absolute() and Path(path) == work

    try:
        thread = value["thread"]
        valid = (
            type(value) is dict
            and value["model"] == _MODEL
            and value["modelProvider"] == "jarvis_plan"
            and same_path(value["cwd"])
            and value["approvalPolicy"] == "never"
            and value["approvalsReviewer"] == "user"
            and value["instructionSources"] == []
            and value["activePermissionProfile"] is None
            and value["sandbox"]["type"] == "readOnly"
            and value["sandbox"]["networkAccess"] is False
            and value["runtimeWorkspaceRoots"] == [str(work)]
            and type(thread) is dict
            and type(thread["id"]) is str
            and 1 <= len(thread["id"]) <= 256
            and thread["ephemeral"] is True
            and thread["model"] == _MODEL
            and thread["modelProvider"] == "jarvis_plan"
            and same_path(thread["cwd"])
            and thread["path"] is None
            and thread["turns"] == []
            and thread["forkedFromId"] is None
            and thread["parentThreadId"] is None
        )
    except (ValueError, TypeError, KeyError):
        valid = False
    if not valid:
        raise CodexAppServerTransportError("codex_unsafe_config")
    return thread["id"]


class CodexAppServerTransport:
    """Fresh isolated process/thread per proposal. Never resumes hidden history.

    token_supplier supplies only the current bounded OAuth token in parent
    memory. No account load/refresh or credential persistence is
    done here. The host must own the account fence, scope and overall budget.
    """

    def __init__(
        self,
        *,
        executable,
        runtime_parent,
        model_catalog=None,
        authorized=False,
        token_supplier=None,
        process_factory=None,
        fixture_endpoint=None,
    ):
        if (
            not isinstance(executable, (str, Path))
            or not isinstance(runtime_parent, (str, Path))
            or (model_catalog is not None and not isinstance(model_catalog, (str, Path)))
            or type(authorized) is not bool
            or (token_supplier is not None and not callable(token_supplier))
            or (process_factory is not None and not callable(process_factory))
        ):
            raise ValueError("invalid_codex_transport_options")
        if fixture_endpoint is not None:
            try:
                address = urlsplit(fixture_endpoint)
                if (
                    address.scheme != "http"
                    or address.hostname != "127.0.0.1"
                    or address.username
                    or address.password
                    or not address.port
                    or address.path != "/v1"
                    or address.query
                    or address.fragment
                    or token_supplier is not None
                ):
                    raise ValueError
            except (ValueError, TypeError, AttributeError):
                raise ValueError("invalid_codex_fixture_endpoint") from None
        self._executable, self._parent = Path(executable), Path(runtime_parent)
        self._catalog = Path(model_catalog) if model_catalog is not None else None
        self._authorized, self._token = authorized, token_supplier
        self._factory, self._endpoint = process_factory, fixture_endpoint
        self._initial = (
            self._executable,
            self._parent,
            self._catalog,
            authorized,
            token_supplier,
            process_factory,
            fixture_endpoint,
        )
        self._initial_identity = self._initial
        self.last_relay_snapshot = None

    def __repr__(self):
        return "CodexAppServerTransport(authority='none', isolated=True, lazy=True)"

    @property
    def evidence_mode(self):
        try:
            self._fence()
            if (
                self._authorized
                and self._factory is None
                and self._endpoint is None
                and self._token is not None
                and self._executable.is_absolute()
                and self._catalog is not None
                and REVIEWED_CATALOG_SHA256 is not None
                and hashlib.sha256(self._executable.read_bytes()).hexdigest() == CLI_SHA256
                and hashlib.sha256(self._catalog.read_bytes()).hexdigest()
                == REVIEWED_CATALOG_SHA256
            ):
                return "live"
        except Exception:
            pass
        return "injected_transport"

    def _fence(self):
        if (
            self._initial is not self._initial_identity
            or type(self._authorized) is not bool
            or (
                self._executable,
                self._parent,
                self._catalog,
                self._authorized,
                self._token,
                self._factory,
                self._endpoint,
            )
            != self._initial
        ):
            raise CodexAppServerTransportError("codex_unsafe_config")

    def __call__(self, payload, *, timeout_seconds, cancellation):
        self._fence()
        if not self._authorized:
            raise CodexAppServerTransportError("codex_not_authorized")
        try:
            raw_payload = json.dumps(
                payload, ensure_ascii=False, allow_nan=False, sort_keys=True
            ).encode("utf-8", "strict")
            if (
                type(payload) is not dict
                or set(payload)
                != {"model", "instructions", "messages", "output_schema", "max_output_chars"}
                or payload["model"] != _MODEL
                or type(payload["instructions"]) is not str
                or type(payload["messages"]) is not list
                or len(payload["messages"]) != 1
                or set(payload["messages"][0]) != {"role", "content"}
                or payload["messages"][0]["role"] != "user"
                or type(payload["messages"][0]["content"]) is not str
                or not payload["messages"][0]["content"].strip()
                or len(payload["messages"][0]["content"]) > 32_000
                or len(payload["instructions"]) > 16_000
                or not (payload["output_schema"] is None or type(payload["output_schema"]) is dict)
                or type(payload["max_output_chars"]) is not int
                or not 1 <= payload["max_output_chars"] <= 64_000
                or type(timeout_seconds) not in {int, float}
                or not 0 < timeout_seconds <= 120
                or not isinstance(cancellation, threading.Event)
            ):
                raise ValueError
        except (TypeError, ValueError, KeyError, UnicodeError, OverflowError, RecursionError):
            raise CodexAppServerTransportError("codex_invalid_request") from None
        deadline = time.monotonic() + timeout_seconds

        def check():
            self._fence()
            if cancellation.is_set():
                raise CodexAppServerTransportError("codex_cancelled", "cancelled")
            if time.monotonic() >= deadline:
                raise CodexAppServerTransportError("codex_timeout", "timed_out")
            try:
                current = json.dumps(
                    payload, ensure_ascii=False, allow_nan=False, sort_keys=True
                ).encode("utf-8", "strict")
            except (TypeError, ValueError, UnicodeError, RecursionError):
                raise CodexAppServerTransportError("codex_invalid_request") from None
            if current != raw_payload:
                raise CodexAppServerTransportError("codex_invalid_request")

        check()
        catalog_bytes = self._catalog.read_bytes() if self._catalog is not None else None
        if self._factory is None:
            if (
                not self._executable.is_absolute()
                or not self._executable.is_file()
                or hashlib.sha256(self._executable.read_bytes()).hexdigest() != CLI_SHA256
            ):
                raise CodexAppServerTransportError("codex_unsupported_version")
            # Safety is checked BEFORE token access, process startup or inference.
            if self._endpoint is None and (
                REVIEWED_CATALOG_SHA256 is None
                or self._catalog is None
                or hashlib.sha256(catalog_bytes).hexdigest() != REVIEWED_CATALOG_SHA256
            ):
                raise CodexAppServerTransportError("codex_unsafe_config")
        parent = self._parent.resolve(strict=True)
        if not parent.is_dir() or not self._parent.is_absolute():
            raise CodexAppServerTransportError("codex_unsafe_config")
        runtime = Path(tempfile.mkdtemp(prefix="jarvis-codex-proposal-", dir=parent))
        child = None
        relay = None
        readers = []
        stopped = threading.Event()
        messages = queue.Queue(maxsize=128)
        result = None
        cleanup_ok = True
        try:
            home, work, temp = runtime / "home", runtime / "work", runtime / "temp"
            for directory in (home, work, temp):
                directory.mkdir()
            env = {
                key: value
                for key, value in os.environ.items()
                if key.upper() in {"SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT"}
            }
            env.update(
                CODEX_HOME=str(home),
                USERPROFILE=str(home),
                APPDATA=str(home),
                LOCALAPPDATA=str(home),
                TEMP=str(temp),
                TMP=str(temp),
            )
            if self._endpoint is not None:
                env["JARVIS_CODEX_PLAN_TOKEN"] = "synthetic-fixture-not-a-credential"
            args = [str(self._executable), "app-server", "--listen", "stdio://", "--strict-config"]
            settings = self._settings()
            if self._factory is None:
                relay = CodexSingleRequestRelay(
                    token_supplier=self._token,
                    deadline=deadline,
                    cancellation=cancellation,
                    fixture_endpoint=self._endpoint,
                ).start()
                settings["model_providers.jarvis_plan.base_url"] = relay.endpoint
                env["JARVIS_CODEX_PLAN_TOKEN"] = relay.bearer_token
            if catalog_bytes is not None:
                owned_catalog = runtime / "catalog.json"
                owned_catalog.write_bytes(catalog_bytes)
                settings["model_catalog_json"] = str(owned_catalog)
            for name, value in settings.items():
                args.extend(["-c", name + "=" + json.dumps(value)])
            check()
            factory = self._factory or subprocess.Popen
            child = factory(
                args,
                cwd=str(work),
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            total = 0

            def put(value):
                try:
                    messages.put(value, timeout=0.1)
                except queue.Full:
                    stopped.set()

            def stdout():
                nonlocal total
                try:
                    while not stopped.is_set():
                        line = child.stdout.readline(_MAX_LINE + 1)
                        if not line:
                            put(None)
                            return
                        total += len(line)
                        if len(line) > _MAX_LINE or total > _MAX_WIRE:
                            put(CodexAppServerTransportError("codex_output_limit"))
                            return
                        put(_decode(line))
                except Exception:
                    put(CodexAppServerTransportError("codex_protocol_error"))

            def stderr():
                # Drained, never logged: messages may contain credentials/context.
                try:
                    while child.stderr.read(4096):
                        pass
                except OSError:
                    pass

            readers = [
                threading.Thread(target=stdout, daemon=True),
                threading.Thread(target=stderr, daemon=True),
            ]
            for reader in readers:
                reader.start()

            def send(value):
                check()
                wire = (
                    json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n"
                )
                if len(wire) > _MAX_LINE:
                    raise CodexAppServerTransportError("codex_output_limit")
                write_errors = []

                def write():
                    try:
                        child.stdin.write(wire)
                        child.stdin.flush()
                    except Exception:
                        write_errors.append(True)

                writer = threading.Thread(target=write, daemon=True)
                readers.append(writer)
                writer.start()
                while writer.is_alive():
                    writer.join(timeout=0.01)
                    check()
                if write_errors:
                    raise CodexAppServerTransportError("codex_process_failed")

            thread_id, turn_id = None, None
            completed_text = {}
            input_tokens, output_tokens = None, None
            early_events = []

            def receive():
                check()
                if stopped.is_set():
                    raise CodexAppServerTransportError("codex_output_limit")
                try:
                    value = messages.get(timeout=min(0.05, max(0.001, deadline - time.monotonic())))
                except queue.Empty:
                    return None
                if isinstance(value, Exception):
                    raise value
                if value is None:
                    raise CodexAppServerTransportError("codex_process_failed")
                if type(value) is not dict:
                    raise CodexAppServerTransportError("codex_protocol_error")
                if "id" in value and "method" in value:
                    # Never answer approval, tool, user-input or authentication requests.
                    raise CodexAppServerTransportError("codex_unsafe_config")
                method, params = value.get("method"), value.get("params", {})
                if method is not None:
                    if type(params) is not dict:
                        raise CodexAppServerTransportError("codex_protocol_error")
                    if method == "error":
                        raise CodexAppServerTransportError("codex_inference_failed")
                return value

            def observe(value):
                method, params = value.get("method"), value.get("params", {})
                if method in {"item/started", "item/completed"}:
                    item = params.get("item")
                    if type(item) is not dict or item.get("type") not in {
                        "userMessage",
                        "reasoning",
                        "agentMessage",
                    }:
                        raise CodexAppServerTransportError("codex_unsafe_config")
                    if params.get("threadId") != thread_id or params.get("turnId") != turn_id:
                        raise CodexAppServerTransportError("codex_protocol_error")
                    if (
                        method == "item/completed"
                        and item["type"] == "agentMessage"
                        and item.get("phase") in {None, "final_answer"}
                    ):
                        text, item_id = item.get("text"), item.get("id")
                        if (
                            type(text) is not str
                            or not text.strip()
                            or type(item_id) is not str
                            or item_id in completed_text
                            or len(text) > payload["max_output_chars"]
                        ):
                            raise CodexAppServerTransportError("codex_output_limit")
                        completed_text[item_id] = text

            def request(identifier, method, params):
                send({"id": identifier, "method": method, "params": params})
                while True:
                    value = receive()
                    if value is None or "method" in value:
                        if value is not None and (
                            value["method"].startswith("item/")
                            or value["method"] == "turn/completed"
                        ):
                            if identifier != 3:
                                raise CodexAppServerTransportError("codex_protocol_error")
                            early_events.append(value)
                        continue
                    if value.get("id") != identifier or "error" in value or "result" not in value:
                        raise CodexAppServerTransportError("codex_protocol_error")
                    return value["result"]

            request(
                1,
                "initialize",
                {
                    "clientInfo": {
                        "name": "jarvis",
                        "title": "JARVIS experiment",
                        "version": "0.1.0",
                    },
                    "capabilities": {"experimentalApi": True},
                },
            )
            send({"method": "initialized"})
            started = request(
                2,
                "thread/start",
                {
                    "model": _MODEL,
                    "modelProvider": "jarvis_plan",
                    "cwd": str(work),
                    "approvalPolicy": "never",
                    "sandbox": "read-only",
                    "ephemeral": True,
                    "approvalsReviewer": "user",
                    "runtimeWorkspaceRoots": [str(work)],
                    "baseInstructions": "",
                    "developerInstructions": payload["instructions"],
                    "allowProviderModelFallback": False,
                    "dynamicTools": [],
                },
            )
            thread_id = _admit_thread(started, work)
            turn = {
                "threadId": thread_id,
                "model": _MODEL,
                "input": [{"type": "text", "text": payload["messages"][0]["content"]}],
                "approvalPolicy": "never",
                "sandboxPolicy": {"type": "readOnly"},
            }
            if payload["output_schema"] is not None:
                turn["outputSchema"] = payload["output_schema"]
            response = request(3, "turn/start", turn)
            if (
                type(response) is not dict
                or type(response.get("turn")) is not dict
                or type(response["turn"].get("id")) is not str
            ):
                raise CodexAppServerTransportError("codex_protocol_error")
            turn_id = response["turn"]["id"]
            while True:
                value = early_events.pop(0) if early_events else receive()
                if value is None:
                    continue
                observe(value)
                if value.get("method") == "turn/completed":
                    params = value["params"]
                    final = params.get("turn")
                    if (
                        params.get("threadId") != thread_id
                        or type(final) is not dict
                        or final.get("id") != turn_id
                    ):
                        raise CodexAppServerTransportError("codex_protocol_error")
                    if final.get("status") != "completed" or final.get("error") is not None:
                        raise CodexAppServerTransportError("codex_inference_failed")
                    if len(completed_text) != 1:
                        raise CodexAppServerTransportError("codex_protocol_error")
                    result = json.dumps(
                        {
                            "model": _MODEL,
                            "status": "completed",
                            "text": next(iter(completed_text.values())),
                            "input_tokens": input_tokens,
                            "output_tokens": output_tokens,
                        },
                        ensure_ascii=False,
                        allow_nan=False,
                    ).encode("utf-8")
                    check()
                    break
            if relay is not None:
                while relay.snapshot()["outcome"] in {"not_started", "forwarding", "streaming"}:
                    check()
                    time.sleep(0.01)
                snapshot = relay.snapshot()
                if (
                    snapshot["outcome"] != "completed"
                    or snapshot["forwarded_requests"] != 1
                    or snapshot["extra_requests_rejected"] != 0
                ):
                    raise CodexAppServerTransportError("codex_unsafe_config")
        except CodexAppServerTransportError:
            raise
        except CodexAppServerRelayError as exc:
            raise CodexAppServerTransportError(exc.code) from None
        except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
            raise CodexAppServerTransportError("codex_transport_failed") from None
        finally:
            stopped.set()
            if child is not None:
                try:
                    if child.poll() is None:
                        child.kill()
                    child.wait(timeout=3)
                    for pipe in (child.stdin, child.stdout, child.stderr):
                        pipe.close()
                    for reader in readers:
                        reader.join(timeout=1)
                    cleanup_ok = all(not reader.is_alive() for reader in readers)
                except Exception:
                    cleanup_ok = False
            if relay is not None:
                try:
                    relay.close()
                except Exception:
                    cleanup_ok = False
                self.last_relay_snapshot = relay.snapshot()
                cleanup_ok = cleanup_ok and self.last_relay_snapshot["cleanup_confirmed"]
            if cleanup_ok:
                try:
                    target = runtime.resolve(strict=True)
                    if target.parent != parent or not target.name.startswith(
                        "jarvis-codex-proposal-"
                    ):
                        raise ValueError
                    shutil.rmtree(target)
                except Exception:
                    cleanup_ok = False
            if not cleanup_ok:
                raise CodexAppServerTransportError("codex_cleanup_failed") from None
        return result

    def _settings(self):
        return {
            "model_provider": "jarvis_plan",
            "model": _MODEL,
            "model_providers.jarvis_plan.name": "JARVIS ChatGPT plan experiment",
            "model_providers.jarvis_plan.base_url": self._endpoint or "https://api.openai.com/v1",
            "model_providers.jarvis_plan.env_key": "JARVIS_CODEX_PLAN_TOKEN",
            "model_providers.jarvis_plan.wire_api": "responses",
            "model_providers.jarvis_plan.requires_openai_auth": False,
            "model_providers.jarvis_plan.supports_websockets": False,
            "model_providers.jarvis_plan.request_max_retries": 0,
            "model_providers.jarvis_plan.stream_max_retries": 0,
            "features.shell_tool": False,
            "features.apps": False,
            "features.multi_agent": False,
            "features.hooks": False,
            "features.memories": False,
            "features.goals": False,
            "features.shell_snapshot": False,
            "features.view_image": False,
            "features.plugins": False,
            "features.multi_agent_v2": False,
            "features.code_mode": False,
            "features.code_mode_only": False,
            "features.code_mode_prewarm": False,
            "features.image_generation": False,
            "features.browser_use": False,
            "features.computer_use": False,
            "features.request_permissions_tool": False,
            "features.sleep_tool": False,
            "features.current_time_reminder": False,
            "features.token_budget": False,
            "features.context_management": False,
            "features.runtime_agent_instances": False,
            "features.skill_search": False,
            "features.skip_host_skill_discovery": True,
            "features.tool_suggest": False,
            "features.workspace_dependencies": False,
            "features.deferred_executor": False,
            "features.unbounded_connection_retries": False,
            "features.system_proxy_fallback": False,
            "features.respect_system_proxy": False,
            "tools.update_plan.enabled": False,
            "tools.experimental_request_user_input.enabled": False,
            "agents.enabled": False,
            "web_search": "disabled",
            "check_for_update_on_startup": False,
            "analytics.enabled": False,
            "model_reasoning_summary": "none",
            "history.persistence": "none",
            "skills.bundled.enabled": False,
            "skills.include_instructions": False,
            "project_doc_max_bytes": 0,
            "include_environment_context": False,
            "include_environment_context_time": False,
            "include_collaboration_mode_instructions": False,
            "include_permissions_instructions": False,
            "include_apps_instructions": False,
            "feedback.enabled": False,
        }

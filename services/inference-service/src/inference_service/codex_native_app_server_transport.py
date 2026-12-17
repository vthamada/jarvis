"""Private native Codex account/session experiment; no SIWC/token import or relay.

The profile persists native CLI-managed authentication only. Every proposal uses
a new ephemeral thread and an empty owned work directory. Native internal
requests/refresh are not counted as exactly one upstream call per application turn.
"""

from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlsplit

from inference_service.codex_app_server_transport import (
    CLI_SHA256,
    REVIEWED_CATALOG_SHA256,
    CodexAppServerTransportError,
    _decode,
)

_MODEL = "gpt-6.1-sol"
_PROFILE = Path("C:/Users/vtham/AppData/Local/JarvisPrivate/codex-native")
_MARKER = ".jarvis-native-profile.json"
NATIVE_CATALOG_NAMES = frozenset({"catalog.json", "model-catalog.json", "models.json"})
_MAX_LINE, _MAX_WIRE = 512_000, 4_000_000
# Native-only patch: 0.166.0-alpha.6, reviewed 2026-11-04 with its generated
# schema and real isolated stdio/thread admission. Legacy relay pins are unchanged.
_REVIEWED_NATIVE_PATCH_SHA256 = frozenset({
    "925c7d0665ffa49b0dcf748e034a805a04da984164ac92301432073b47789b99",
    # Installed Codex app build cf48bb65779b3399, also CLI 0.166.0-alpha.6.
    # 2026-11-05: codex-native-review-20261105-01 recorded 467 identical schemas
    # and isolated initialize/ephemeral read-only thread admission; no account/turn.
    "4c771af345a7f0c02aca6294008ee0f74078481020f6113641833005b5049305",
    # Installed build f71a721e0e6193a9, CLI 0.167.0-alpha.3.2, reviewed 2026-11-15.
    # codex-native-review-20261115-01: 470 schemas; text-only request/admission
    # fields remain compatible. Isolated initialize/read-only ephemeral thread
    # passed without account RPC or model turns. Native-only; no guard widening.
    "4b3286e35d7fe866c6b0eb3f07d7a4cdb5e96489576170dfd6b3a15aa1c67382",
    # Installed CLI 0.169.0-alpha.11.1, reviewed 2026-11-16: 479 generated schemas.
    # codex-native-review-20261116-01: unchanged text request fields and isolated
    # initialize/ephemeral read-only admission, zero account RPC/model turns.
    # New thread attachment/moderation fields remain guarded; no relay pin change.
    "094d4db493de22025712cc5963854e7654b7c97f4cee795e3e986270a0f4f6b4",
    # 2026-12-12: 0.177.1, 495 regenerated schemas; native-v61-admission
    # passed strict initialize and ephemeral read-only thread/start offline.
    # Native only. The account and model turn were not exercised during review.
    "c30054e1e11e6362f1f4f30ae50b0100cfc37fc5c5ff47a81ba541532fbbd8ef",
    # 2026-12-13: 0.177.4, native-bridges-admission. All 495 schemas
    # matched 0.177.1; strict ephemeral read-only thread/start passed offline.
    "1b282960b16ec4295ca060ea1dd3f7db6825f6d4c5f030c8e63fb78ab717c418",
    # 2026-12-16: 0.178.0-alpha.5; live-1612/admissao. 499 schemas,
    # strict ephemeral read-only thread/start offline. Native profile only.
    "99abe8e68b162c0fea1b4ebd536bd71d15bfb573f5fd884bc1782c8b2cbc1a44",
})


def _fail(code):
    status = {"codex_timeout": "timed_out", "codex_cancelled": "cancelled"}.get(code, "failed")
    raise CodexAppServerTransportError(code, status)


def native_profile_path(native_slot="primary"):
    """Resolve a host-owned name, never a caller-supplied directory or account."""
    if type(native_slot) is not str or native_slot not in {"primary", "agent"}:
        raise ValueError("invalid_codex_native_options")
    if native_slot == "primary":
        return _PROFILE
    return _PROFILE.parent / "agent" / "codex-native"


def _require_no_profile_config(profile):
    """This owned profile must not supply custom config; not an OS-policy attestation."""
    try:
        (profile / "config.toml").lstat()
    except FileNotFoundError:
        pass
    except OSError:
        _fail("codex_unsafe_config")
    else:
        _fail("codex_unsafe_config")
    # Only Codex opens its credential file. A fresh login can start without it,
    # but a redirected/shared store would defeat the two profile boundaries.
    try:
        entry = (profile / "auth.json").lstat()
    except FileNotFoundError:
        return
    except OSError:
        _fail("codex_unsafe_config")
    if (not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1
            or getattr(entry, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        _fail("codex_unsafe_config")


class NativeSession:
    """One owned native process. Constructors are inert; default authorization is off."""

    def __init__(
        self,
        executable,
        profile,
        runtime_parent,
        model_catalog,
        authorized=False,
        *,
        process_factory=None,
        expected_account_binding_sha256=None,
        native_slot="primary",
    ):
        native_profile_path(native_slot)  # Closed option; constructors do no file I/O.
        if (
            type(authorized) is not bool
            or (process_factory is not None and not callable(process_factory))
            or (
                expected_account_binding_sha256 is not None
                and (
                    type(expected_account_binding_sha256) is not str
                    or re.fullmatch("[0-9a-f]{64}", expected_account_binding_sha256) is None
                )
            )
        ):
            raise ValueError("invalid_codex_native_options")
        self._executable, self._profile = Path(executable), Path(profile)
        self._parent, self._catalog = Path(runtime_parent), Path(model_catalog)
        self._authorized, self._factory = authorized, process_factory
        self._native_slot = native_slot
        self._expected_account_binding = expected_account_binding_sha256
        self._initial = (
            self._executable,
            self._profile,
            self._parent,
            self._catalog,
            authorized,
            process_factory,
            native_slot,
            expected_account_binding_sha256,
        )
        self._initial_identity = self._initial
        self._child = self._runtime = self._work = None
        self._marker_bytes = self._profile_id = self._profile_hash = None
        self._queue = queue.Queue(maxsize=128)
        self._pending = deque()
        self._readers = []
        self._stop, self._cancel = threading.Event(), threading.Event()
        self._next_id = 1
        self._login_id = None
        self._state = {
            "state": "idle",
            "cleanup_confirmed": False,
            "provider_id": "codex_native_app_server_experiment",
            "native_turns_started": 0,
            "native_retry_observed": False,
            "native_turns_completed": 0,
            "upstream_requests": "unknown",
            "auth_refresh": "managed_by_codex",
            "native_items_observed": [],
            "account_identity_kind": "unavailable",
            "account_binding_sha256": None,
        }

    def __repr__(self):
        return "NativeSession(authority='none', authentication='native_chatgpt', lazy=True)"

    def snapshot(self):
        return {
            **self._state,
            "native_items_observed": list(self._state["native_items_observed"]),
            "profile_binding_sha256": self._profile_hash,
        }

    def _fence(self):
        if (
            self._initial is not self._initial_identity
            or type(self._authorized) is not bool
            or type(self._native_slot) is not str
            or type(self._expected_account_binding) is not type(self._initial_identity[-1])
            or (
                self._executable,
                self._profile,
                self._parent,
                self._catalog,
                self._authorized,
                self._factory,
                self._native_slot,
                self._expected_account_binding,
            )
            != self._initial
        ):
            _fail("codex_unsafe_config")
        if self._marker_bytes is not None:
            _require_no_profile_config(self._profile)
            with (self._profile / _MARKER).open("rb") as stream:
                if stream.read(4097) != self._marker_bytes:
                    _fail("codex_unsafe_config")

    def _check(self, deadline, cancellation=None):
        self._fence()
        if (
            self._stop.is_set()
            or self._cancel.is_set()
            or (cancellation is not None and cancellation.is_set())
        ):
            _fail("codex_cancelled")
        if time.monotonic() >= deadline:
            _fail("codex_timeout")

    def _validate_profile(self):
        if not self._authorized:
            _fail("codex_not_authorized")
        self._fence()
        profile = self._profile.resolve(strict=True)
        parent = self._parent.resolve(strict=True)
        agent = self._native_slot == "agent"
        if ((self._factory is None or agent)
                and profile != native_profile_path(self._native_slot).resolve(strict=True)):
            _fail("codex_unsafe_config")
        catalog_path = self._catalog.resolve(strict=True)
        if agent:
            if (parent != profile.parent / "codex-setup-runtime"
                    or catalog_path.parent != profile.parent
                    or catalog_path.name not in NATIVE_CATALOG_NAMES
                    or not self._catalog.is_absolute()):
                _fail("codex_unsafe_config")
        elif any(p.is_relative_to(profile.parent / "agent") for p in (parent, catalog_path)):
            _fail("codex_unsafe_config")
        if (
            not self._profile.is_absolute()
            or not self._parent.is_absolute()
            or not profile.is_dir()
            or not parent.is_dir()
            or parent == profile
            or parent.is_relative_to(profile)
            or any(part.casefold().startswith("onedrive") for part in parent.parts)
        ):
            _fail("codex_unsafe_config")
        for path in [self._profile, *self._profile.parents, self._profile / _MARKER,
                     self._parent, self._catalog]:
            if path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & 0x400:
                _fail("codex_unsafe_config")
        if any(path.stat().st_nlink != 1 for path in (profile / _MARKER, self._catalog)):
            _fail("codex_unsafe_config")
        _require_no_profile_config(profile)
        with (profile / _MARKER).open("rb") as stream:
            marker_bytes = stream.read(4097)
        marker = _decode(marker_bytes)
        fields = {"schema_version", "profile_id", "auth_mode"}
        if agent:
            fields.add("native_slot")
        if (
            len(marker_bytes) > 4096
            or type(marker) is not dict
            or set(marker) != fields
            or (agent and marker["native_slot"] != "agent")
            or marker["schema_version"] != "jarvis-codex-native-profile-v1"
            or marker["auth_mode"] != "chatgpt_native"
            or type(marker["profile_id"]) is not str
            or re.fullmatch("native-[0-9a-f]{32}", marker["profile_id"]) is None
        ):
            _fail("codex_unsafe_config")
        catalog = self._catalog.read_bytes()
        if hashlib.sha256(catalog).hexdigest() != REVIEWED_CATALOG_SHA256:
            _fail("codex_unsafe_config")
        if self._factory is None:
            if not self._executable.is_absolute():
                _fail("codex_unsupported_version")
            digest = hashlib.sha256(self._executable.read_bytes()).hexdigest()
            if digest != CLI_SHA256 and digest not in _REVIEWED_NATIVE_PATCH_SHA256:
                _fail("codex_unsupported_version")
        self._marker_bytes, self._profile_id = marker_bytes, marker["profile_id"]
        self._profile_hash = hashlib.sha256(marker_bytes).hexdigest()
        return parent, catalog

    def start(self, *, timeout_seconds=30, cancellation=None):
        if self._state["state"] != "idle":
            _fail("codex_unsafe_config")
        self._deadline(timeout_seconds, maximum=120)
        self._cancel = cancellation if cancellation is not None else threading.Event()
        if not isinstance(self._cancel, threading.Event):
            _fail("codex_invalid_request")
        deadline = time.monotonic() + timeout_seconds
        try:
            self._check(deadline)
            parent, catalog = self._validate_profile()
            self._runtime = Path(tempfile.mkdtemp(prefix="jarvis-codex-native-", dir=parent))
            self._work = self._runtime / "work"
            temp = self._runtime / "temp"
            self._work.mkdir()
            temp.mkdir()
            resolved_profile = self._profile.resolve(strict=True)
            userdata = resolved_profile / "native-userdata"
            for directory in (userdata, userdata / "roaming", userdata / "local"):
                directory.mkdir(exist_ok=True)
                if (directory.is_symlink()
                        or getattr(directory.lstat(), "st_file_attributes", 0) & 0x400):
                    _fail("codex_unsafe_config")
            owned_catalog = self._runtime / "catalog.json"
            owned_catalog.write_bytes(catalog)
            env = {
                key: value
                for key, value in os.environ.items()
                if key.upper() in {"SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT"}
            }
            env.update(
                CODEX_HOME=str(resolved_profile),
                USERPROFILE=str(resolved_profile),
                APPDATA=str(userdata / "roaming"),
                LOCALAPPDATA=str(userdata / "local"),
                TEMP=str(temp),
                TMP=str(temp),
            )
            settings = self._settings()
            settings["model_catalog_json"] = str(owned_catalog)
            args = [str(self._executable), "app-server", "--listen", "stdio://", "--strict-config"]
            for name, value in settings.items():
                args.extend(["-c", name + "=" + json.dumps(value)])
            self._check(deadline)
            self._child = (self._factory or subprocess.Popen)(
                args,
                cwd=str(self._work),
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self._readers = [
                threading.Thread(target=self._stdout, daemon=True),
                threading.Thread(target=self._stderr, daemon=True),
            ]
            for reader in self._readers:
                reader.start()
            self._state["state"] = "running"
            initialized = self._rpc(
                "initialize",
                {
                    "clientInfo": {
                        "name": "jarvis_native_experiment",
                        "title": "JARVIS native experiment",
                        "version": "0.1.0",
                    },
                    "capabilities": {"experimentalApi": True},
                },
                deadline,
            )
            if (
                type(initialized) is not dict
                or type(initialized.get("codexHome")) is not str
                or Path(initialized["codexHome"]).resolve(strict=True) != resolved_profile
            ):
                _fail("codex_unsafe_config")
            self._send({"method": "initialized"}, deadline)
            return self
        except Exception:
            self.close()
            raise

    @staticmethod
    def _deadline(seconds, *, maximum=120):
        if type(seconds) not in {int, float} or not 0 < seconds <= maximum:
            _fail("codex_invalid_request")
        return time.monotonic() + seconds

    def _put(self, value):
        try:
            self._queue.put(value, timeout=0.1)
        except queue.Full:
            self._stop.set()

    def _stdout(self):
        total = 0
        try:
            while not self._stop.is_set():
                raw = self._child.stdout.readline(_MAX_LINE + 1)
                if not raw:
                    self._put(None)
                    return
                total += len(raw)
                if len(raw) > _MAX_LINE or total > _MAX_WIRE:
                    self._put(CodexAppServerTransportError("codex_output_limit"))
                    return
                self._put(_decode(raw))
        except Exception:
            self._put(CodexAppServerTransportError("codex_protocol_error"))

    def _stderr(self):
        try:
            while self._child.stderr.read(4096):
                pass
        except OSError:
            pass

    def _send(self, value, deadline, cancellation=None):
        self._check(deadline, cancellation)
        if self._state["state"] != "running":
            _fail("codex_process_failed")
        raw = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n"
        if len(raw) > _MAX_LINE:
            _fail("codex_output_limit")
        errors = []

        def write():
            try:
                self._child.stdin.write(raw)
                self._child.stdin.flush()
            except Exception:
                errors.append(True)

        writer = threading.Thread(target=write, daemon=True)
        self._readers.append(writer)
        writer.start()
        while writer.is_alive():
            writer.join(timeout=0.01)
            self._check(deadline, cancellation)
        if errors:
            _fail("codex_process_failed")

    def _receive(self, deadline, cancellation=None):
        while True:
            self._check(deadline, cancellation)
            try:
                value = self._queue.get(timeout=min(0.05, max(0.001, deadline - time.monotonic())))
            except queue.Empty:
                continue
            if isinstance(value, Exception):
                raise value
            if value is None:
                _fail("codex_process_failed")
            if type(value) is not dict or ("method" in value and type(value["method"]) is not str):
                _fail("codex_protocol_error")
            if "id" in value and "method" in value:
                _fail("codex_unsafe_config")
            if "method" in value and type(value.get("params")) is not dict:
                _fail("codex_protocol_error")
            if value.get("method") == "error":
                self._state["native_retry_observed"] |= value["params"].get("willRetry") is True
                _fail("codex_inference_failed")
            if value.get("method") in {"item/started", "item/completed"}:
                item = value["params"].get("item")
                if type(item) is not dict or item.get("type") not in {
                    "userMessage",
                    "reasoning",
                    "agentMessage",
                }:
                    self._state["native_items_observed"].append("unsupported_item")
                    _fail("codex_unsafe_config")
            return value

    def _rpc(self, method, params, deadline, cancellation=None):
        identifier = self._next_id
        self._next_id += 1
        self._send({"id": identifier, "method": method, "params": params}, deadline, cancellation)
        if method == "turn/start":
            self._state["native_turns_started"] += 1
        while True:
            value = self._receive(deadline, cancellation)
            if "method" in value:
                if len(self._pending) >= 256:
                    _fail("codex_output_limit")
                self._pending.append(value)
                continue
            if value.get("id") != identifier or "error" in value or "result" not in value:
                _fail("codex_protocol_error")
            return value["result"]

    def start_login(self):
        result = self._rpc("account/login/start", {"type": "chatgpt"}, self._deadline(30))
        try:
            url, login = result["authUrl"], result["loginId"]
            parsed = urlsplit(url)
            if (
                result.get("type") != "chatgpt"
                or type(url) is not str
                or parsed.scheme != "https"
                or parsed.hostname not in {"auth.openai.com", "chatgpt.com"}
                or parsed.port not in {None, 443}
                or parsed.username
                or parsed.password
                or parsed.fragment
                or type(login) is not str
                or not 1 <= len(login) <= 256
            ):
                raise ValueError
        except (ValueError, TypeError, KeyError, AttributeError):
            _fail("codex_protocol_error")
        self._login_id = login
        return {"status": "pending", "auth_url": url, "login_id": login}

    def wait_login(self, *, timeout_seconds=1):
        deadline = self._deadline(timeout_seconds, maximum=180)
        if self._login_id is None:
            _fail("codex_unsafe_config")
        try:
            while True:
                value = self._pending.popleft() if self._pending else self._receive(deadline)
                if value.get("method") != "account/login/completed":
                    continue
                params = value["params"]
                if (
                    params.get("loginId") != self._login_id
                    or type(params.get("success")) is not bool
                ):
                    _fail("codex_protocol_error")
                if params["success"] and params.get("error") is not None:
                    _fail("codex_protocol_error")
                return {
                    "status": "completed" if params["success"] else "failed",
                    "success": params["success"],
                }
        except CodexAppServerTransportError as error:
            if error.code == "codex_timeout":
                return {"status": "pending"}
            raise

    def account_metadata(self, *, timeout_seconds=30, cancellation=None):
        return self._account_metadata(self._deadline(timeout_seconds), cancellation)

    def _account_metadata(self, deadline, cancellation=None):
        self._state["account_identity_kind"] = "unavailable"
        self._state["account_binding_sha256"] = None
        result = self._rpc("account/read", {"refreshToken": False}, deadline, cancellation)
        if type(result) is not dict:
            _fail("codex_protocol_error")
        account = result.get("account")
        if result.get("requiresOpenaiAuth") is not True:
            _fail("codex_not_authorized")
        if account is None:
            if self._expected_account_binding is not None:
                _fail("codex_not_authorized")
            return {
                "status": "login_required",
                "auth_mode": None,
                "account_binding_sha256": None,
                "identity_kind": "unavailable",
            }
        if (
            type(account) is not dict
            or account.get("type") != "chatgpt"
            or result.get("requiresOpenaiAuth") is not True
        ):
            _fail("codex_not_authorized")
        routing = result.get("workspaceRouting")
        identity, kind = None, "unavailable"
        if routing is not None:
            if type(routing) is not dict:
                _fail("codex_protocol_error")
            origin = routing.get("backendOrigin")
            if origin is not None and origin != "https://chatgpt.com":
                _fail("codex_unsafe_config")
            identity = routing.get("chatgptAccountId")
            if type(identity) is str and 1 <= len(identity) <= 512:
                kind = "account_id_descriptor"
            else:
                identity = None
        if identity is None and type(account.get("email")) is str and account["email"]:
            identity = [account["email"], account.get("planType")]
            kind = "email_plan_descriptor"
        binding = (
            None
            if identity is None
            else hashlib.sha256(
                json.dumps(
                    [self._profile_id, kind, identity],
                    ensure_ascii=False,
                    allow_nan=False,
                ).encode("utf-8")
            ).hexdigest()
        )
        self._state["account_identity_kind"] = kind
        self._state["account_binding_sha256"] = binding
        if self._expected_account_binding is not None and binding != self._expected_account_binding:
            _fail("codex_not_authorized")
        return {
            "status": "authenticated",
            "auth_mode": "chatgpt_native",
            "account_binding_sha256": binding,
            "identity_kind": kind,
        }

    def propose(self, payload, *, timeout_seconds=120, cancellation=None):
        deadline = self._deadline(timeout_seconds)
        if self._native_slot == "agent" and self._expected_account_binding is None:
            # Account setup can inspect or connect a slot, never start model work.
            _fail("codex_not_authorized")
        if cancellation is not None and not isinstance(cancellation, threading.Event):
            _fail("codex_invalid_request")
        try:
            saved = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
            if (
                type(payload) is not dict
                or set(payload)
                != {"model", "instructions", "messages", "output_schema", "max_output_chars"}
                or payload["model"] != _MODEL
                or type(payload["instructions"]) is not str
                or len(payload["instructions"]) > 16_000
                or type(payload["messages"]) is not list
                or len(payload["messages"]) != 1
                or set(payload["messages"][0]) != {"role", "content"}
                or payload["messages"][0]["role"] != "user"
                or type(payload["messages"][0]["content"]) is not str
                or not payload["messages"][0]["content"].strip()
                or len(payload["messages"][0]["content"]) > 32_000
                or type(payload["max_output_chars"]) is not int
                or not 1 <= payload["max_output_chars"] <= 64_000
                or not (payload["output_schema"] is None or type(payload["output_schema"]) is dict)
            ):
                raise ValueError
        except (ValueError, TypeError, KeyError, UnicodeError, RecursionError):
            _fail("codex_invalid_request")
        before = self._account_metadata(deadline, cancellation)
        if before["status"] != "authenticated":
            _fail("codex_not_authorized")
        started = self._rpc(
            "thread/start",
            {
                "model": _MODEL,
                "modelProvider": "openai",
                "cwd": str(self._work),
                "approvalPolicy": "never",
                "sandbox": "read-only",
                "ephemeral": True,
                "approvalsReviewer": "user",
                "runtimeWorkspaceRoots": [str(self._work)],
                "baseInstructions": "",
                "developerInstructions": payload["instructions"],
                "allowProviderModelFallback": False,
                "dynamicTools": [],
            },
            deadline,
            cancellation,
        )
        thread = self._admit(started)
        params = {
            "threadId": thread,
            "model": _MODEL,
            "input": [{"type": "text", "text": payload["messages"][0]["content"]}],
            "approvalPolicy": "never",
            "sandboxPolicy": {"type": "readOnly"},
        }
        if payload["output_schema"] is not None:
            params["outputSchema"] = payload["output_schema"]
        turn = self._rpc("turn/start", params, deadline, cancellation)
        try:
            turn_id = turn["turn"]["id"]
            if type(turn_id) is not str or not turn_id:
                raise ValueError
        except (ValueError, TypeError, KeyError):
            _fail("codex_protocol_error")
        answers = {}
        while True:
            self._check(deadline, cancellation)
            if json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8") != saved:
                _fail("codex_invalid_request")
            value = (
                self._pending.popleft() if self._pending else self._receive(deadline, cancellation)
            )
            method, data = value.get("method", ""), value.get("params", {})
            if method in {"item/started", "item/completed"}:
                item = data.get("item")
                if type(item) is not dict or item.get("type") not in {
                    "userMessage",
                    "reasoning",
                    "agentMessage",
                }:
                    self._state["native_items_observed"].append("unsupported_item")
                    _fail("codex_unsafe_config")
                if data.get("threadId") != thread or data.get("turnId") != turn_id:
                    _fail("codex_protocol_error")
                moderation = item.get("moderation")
                if item["type"] == "agentMessage" and moderation is not None and (
                    type(moderation) is not dict
                    or not {"moderated"} <= set(moderation) <= {
                        "moderated", "display", "promptWellbeingResults",
                    }
                    or moderation.get("moderated") is not False
                    or moderation.get("display") is not None
                    # Optional wire null only, never any results (even an empty list).
                    or moderation.get("promptWellbeingResults") is not None
                ):
                    # Native restrictions are never stripped to obtain a final.
                    _fail("codex_inference_failed")
                if (
                    method == "item/completed"
                    and item["type"] == "agentMessage"
                    and item.get("phase") in {None, "final_answer"}
                ):
                    text, item_id = item.get("text"), item.get("id")
                    if (
                        type(text) is not str
                        or not text.strip()
                        or "\x00" in text
                        or type(item_id) is not str
                        or item_id in answers
                        or len(text) > payload["max_output_chars"]
                    ):
                        _fail("codex_output_limit")
                    try:
                        text.encode("utf-8", "strict")
                    except UnicodeError:
                        _fail("codex_protocol_error")
                    answers[item_id] = text
            if method == "turn/completed":
                final = data.get("turn")
                if (
                    data.get("threadId") != thread
                    or type(final) is not dict
                    or final.get("id") != turn_id
                ):
                    _fail("codex_protocol_error")
                if final.get("status") != "completed" or final.get("error") is not None:
                    _fail("codex_inference_failed")
                self._state["native_turns_completed"] += 1
                if len(answers) != 1:
                    _fail("codex_protocol_error")
                break
        after = self._account_metadata(deadline, cancellation)
        self._check(deadline, cancellation)
        if after != before:
            _fail("codex_unsafe_config")
        return json.dumps(
            {
                "model": _MODEL,
                "status": "completed",
                "text": next(iter(answers.values())),
                "input_tokens": None,
                "output_tokens": None,
            },
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")

    def _admit(self, value):
        try:
            thread = value["thread"]
            environments = thread["environments"]
            valid = (
                value["model"] == _MODEL
                and value["modelProvider"] == "openai"
                and value["cwd"] == str(self._work)
                and value["approvalPolicy"] == "never"
                and value["approvalsReviewer"] == "user"
                and value["instructionSources"] == []
                and value["activePermissionProfile"] is None
                and value["sandbox"]["type"] == "readOnly"
                and value["sandbox"]["networkAccess"] is False
                and value["runtimeWorkspaceRoots"] == [str(self._work)]
                and thread["model"] == _MODEL
                and thread["modelProvider"] == "openai"
                and thread["cwd"] == str(self._work)
                and thread["ephemeral"] is True
                and thread["path"] is None
                and thread["turns"] == []
                and thread["forkedFromId"] is None
                and thread["parentThreadId"] is None
                and thread.get("attachedToThreadId") is None
                and type(environments) is list
                and len(environments) == 1
                and type(environments[0]) is dict
                and environments[0].get("environmentId") == "local"
                and environments[0].get("cwd") == str(self._work)
                and environments[0].get("runtimeWorkspaceRoots") == [str(self._work)]
                and type(thread["id"]) is str
                and 1 <= len(thread["id"]) <= 256
            )
        except (ValueError, TypeError, KeyError):
            valid = False
        if not valid:
            _fail("codex_unsafe_config")
        return thread["id"]

    def close(self):
        self._stop.set()
        okay = True
        if self._child is not None:
            try:
                if self._child.poll() is None:
                    self._child.kill()
                self._child.wait(timeout=3)
                # Process termination delivers EOF. Do not dispose a Windows pipe
                # while a worker still holds its read buffer. A stalled worker
                # must fail cleanup, not trigger an unbounded close or hide failure.
                for reader in self._readers:
                    if reader.ident is not None:
                        reader.join(timeout=1)
                okay = all(not reader.is_alive() for reader in self._readers)
                if okay:
                    for pipe in (self._child.stdin, self._child.stdout, self._child.stderr):
                        pipe.close()
            except Exception:
                okay = False
        if okay and self._runtime is not None:
            try:
                target = self._runtime.resolve(strict=True)
                if (
                    target.parent != self._parent.resolve(strict=True)
                    or not target.name.startswith("jarvis-codex-native-")
                    or target == self._profile.resolve(strict=True)
                ):
                    raise ValueError
                shutil.rmtree(target)
                self._runtime = None
            except Exception:
                okay = False
        self._state.update(cleanup_confirmed=okay, state="closed" if okay else "cleanup_failed")
        if not okay:
            _fail("codex_cleanup_failed")

    def __enter__(self):
        return self.start()

    def __exit__(self, *_exception):
        self.close()

    @staticmethod
    def _settings():
        disabled = (
            "shell_tool",
            "apps",
            "multi_agent",
            "hooks",
            "memories",
            "goals",
            "shell_snapshot",
            "view_image",
            "plugins",
            "multi_agent_v2",
            "code_mode",
            "code_mode_only",
            "code_mode_prewarm",
            "image_generation",
            "browser_use",
            "computer_use",
            "request_permissions_tool",
            "sleep_tool",
            "context_management",
            "runtime_agent_instances",
            "skill_search",
            "tool_suggest",
            "workspace_dependencies",
            "deferred_executor",
            "unbounded_connection_retries",
            "system_proxy_fallback",
            "respect_system_proxy",
        )
        return {
            "model_provider": "openai",
            "model": _MODEL,
            "forced_login_method": "chatgpt",
            "cli_auth_credentials_store": "file",
            "features.skip_host_skill_discovery": True,
            **{"features." + name: False for name in disabled},
            "tools.update_plan.enabled": False,
            "tools.experimental_request_user_input.enabled": False,
            "agents.enabled": False,
            "web_search": "disabled",
            "check_for_update_on_startup": False,
            "analytics.enabled": False,
            "feedback.enabled": False,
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
        }

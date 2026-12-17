"""ART-only real-pipe contract tests. Root executes; author did not execute.

All subprocesses use the owned Python fake peer, never installed Codex. No test
opens a browser, socket, native credential file, SIWC store or real account.
Fake process factories remain non-live evidence. Assertions describe admission,
privacy, protocol and cleanup, never model quality or exact native request count.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path

import inference_service.codex_native_app_server_transport as MODULE
import pytest

NativeSession = MODULE.NativeSession
TransportError = MODULE.CodexAppServerTransportError
PEER = Path(__file__).parents[1] / "fixtures" / "codex_native_fake_peer.py"
CATALOG = None


@pytest.fixture(autouse=True)
def synthetic_catalog(tmp_path_factory, monkeypatch):
    """Explicit test-only pin; no installed/private model catalog or real CLI."""
    import hashlib

    directory = tmp_path_factory.mktemp("native-catalog-fixture")
    path = directory / "catalog.json"
    body = b'{"models":[]}'
    path.write_bytes(body)
    monkeypatch.setattr(sys.modules[__name__], "CATALOG", path)
    monkeypatch.setattr(MODULE, "REVIEWED_CATALOG_SHA256", hashlib.sha256(body).hexdigest())


EMAIL = "private-native-fixture@example.invalid"
ACCOUNT_ID = "workspace-native-fixture-sensitive"
FINAL_TEXT = "Conversa sintética local concluída."


def payload(**changes):
    return {
        "model": "gpt-6.1-sol",
        "instructions": "Core synthetic instructions exactly.",
        "messages": [{"role": "user", "content": "Synthetic context exactly."}],
        "output_schema": None,
        "max_output_chars": 8_000,
        **changes,
    }


class OwnedProcesses:
    def __init__(self, root, mode):
        self.root, self.mode = root, mode
        self.children, self.options, self.logs = [], [], []

    def __call__(self, args, **options):
        index = len(self.children)
        log, pid = self.root / f"peer-{index}.jsonl", self.root / f"peer-{index}.pid"
        child = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-u", str(PEER), self.mode, str(log), str(pid)],
            **options,
        )
        self.children.append(child)
        self.options.append((args, options))
        self.logs.append(log)
        return child


def prepared(tmp_path, mode="normal", *, authorized=True, marker_changes=None):
    profile, runtimes = tmp_path / "private-fixture-profile", tmp_path / "runtimes"
    profile.mkdir()
    runtimes.mkdir()
    marker = {
        "schema_version": "jarvis-codex-native-profile-v1",
        "profile_id": "native-0123456789abcdef0123456789abcdef",
        "auth_mode": "chatgpt_native",
    }
    marker.update(marker_changes or {})
    marker_path = profile / ".jarvis-native-profile.json"
    marker_path.write_text(json.dumps(marker), encoding="utf-8")
    initial = marker_path.read_bytes()
    processes = OwnedProcesses(tmp_path, mode)
    session = NativeSession(
        sys.executable,
        profile,
        runtimes,
        CATALOG,
        authorized=authorized,
        process_factory=processes,
    )
    return session, processes, profile, runtimes, initial


def logged(processes):
    return [
        json.loads(line)
        for path in processes.logs
        for line in path.read_text(encoding="utf-8").splitlines()
    ]


def assert_clean(session, processes, profile, runtimes, marker):
    assert session.snapshot()["cleanup_confirmed"] is True
    assert all(child.poll() is not None for child in processes.children)
    assert all(
        child.stdin.closed and child.stdout.closed and child.stderr.closed
        for child in processes.children
    )
    assert list(runtimes.iterdir()) == []
    assert profile.is_dir()
    assert (profile / ".jarvis-native-profile.json").read_bytes() == marker
    assert not (profile / "auth.json").exists()  # fake peer never creates credentials


def test_constructor_inert_default_off_before_any_process_or_profile_access(tmp_path):
    calls = []
    missing = tmp_path / "absent-profile"
    session = NativeSession(
        "not-codex",
        missing,
        tmp_path / "absent-runtime",
        tmp_path / "absent-catalog",
        process_factory=lambda *_args, **_kwargs: calls.append(True),
    )
    assert calls == [] and not missing.exists()
    assert session.snapshot()["native_turns_started"] == 0
    with pytest.raises(TransportError) as error:
        session.start()
    assert error.value.code == "codex_not_authorized"
    assert calls == [] and list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "changes",
    [
        {"schema_version": "other"},
        {"auth_mode": "api_key"},
        {"profile_id": "native-not-a-uuid"},
        {"extra": "not-allowed"},
    ],
)
def test_profile_marker_admission_precedes_process_launch(tmp_path, changes):
    session, processes, profile, runtimes, marker = prepared(tmp_path, marker_changes=changes)
    with pytest.raises(TransportError) as error:
        session.start()
    assert error.value.code == "codex_unsafe_config" and processes.children == []
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize(
    "body",
    [
        "",
        'openai_base_url = "https://profile-config-fixture.invalid/v1"\n',
        '[model_providers.openai]\nbase_url = "https://fixture.invalid/v1"\n',
    ],
)
def test_native_profile_config_refused_before_process_launch(tmp_path, body):
    session, processes, profile, runtimes, marker = prepared(tmp_path)
    config = profile / "config.toml"
    config.write_text(body, encoding="utf-8")
    with pytest.raises(TransportError) as error:
        session.start()
    assert error.value.code == "codex_unsafe_config"
    assert processes.children == [] and processes.options == []
    assert config.read_text(encoding="utf-8") == body
    assert_clean(session, processes, profile, runtimes, marker)


def test_native_profile_config_directory_refused_before_process_launch(tmp_path):
    session, processes, profile, runtimes, marker = prepared(tmp_path)
    config = profile / "config.toml"
    config.mkdir()
    with pytest.raises(TransportError) as error:
        session.start()
    assert error.value.code == "codex_unsafe_config" and not processes.children
    assert config.is_dir()
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize("failure_type", [PermissionError, OSError])
def test_native_profile_config_metadata_error_fails_closed(tmp_path, monkeypatch, failure_type):
    session, processes, profile, runtimes, marker = prepared(tmp_path)
    config = profile / "config.toml"
    original = Path.lstat

    def unavailable(path, *args, **kwargs):
        if path == config:
            raise failure_type("synthetic-private-config-metadata-error")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "lstat", unavailable)
    with pytest.raises(TransportError) as error:
        session.start()
    assert error.value.code == "codex_unsafe_config" and not processes.children
    assert str(error.value) == "codex_unsafe_config"
    assert "synthetic-private" not in repr(error.value)
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize("reparse", [False, True])
def test_native_profile_config_link_metadata_refused_without_following_target(
    tmp_path, monkeypatch, reparse
):
    from types import SimpleNamespace

    session, processes, profile, runtimes, marker = prepared(tmp_path)
    config = profile / "config.toml"
    original = Path.lstat

    def link_metadata(path, *args, **kwargs):
        if path == config:
            # Deterministic Windows-compatible filesystem boundary; no real
            # symlink privilege is needed and no target is opened/resolved.
            return SimpleNamespace(
                st_mode=0o120000 if not reparse else 0o040000,
                st_file_attributes=0x400 if reparse else 0,
            )
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "lstat", link_metadata)
    with pytest.raises(TransportError) as error:
        session.start()
    assert error.value.code == "codex_unsafe_config" and not processes.children
    assert_clean(session, processes, profile, runtimes, marker)


def test_native_profile_config_rejection_never_opens_config_or_synthetic_auth(
    tmp_path, monkeypatch
):
    session, processes, profile, runtimes, marker = prepared(tmp_path)
    config, auth = profile / "config.toml", profile / "auth.json"
    config.write_bytes(b"synthetic-private-config-do-not-open")
    auth.write_bytes(b"synthetic-not-an-account-or-token")
    original = Path.open

    def forbid_sensitive_open(path, *args, **kwargs):
        if path in {config, auth}:
            raise AssertionError("synthetic-sensitive-content-opened")
        return original(path, *args, **kwargs)

    with monkeypatch.context() as context:
        context.setattr(Path, "open", forbid_sensitive_open)
        with pytest.raises(TransportError) as error:
            session.start()
        assert error.value.code == "codex_unsafe_config"
    assert not processes.children and list(runtimes.iterdir()) == []
    assert session.snapshot()["cleanup_confirmed"] is True
    assert (profile / ".jarvis-native-profile.json").read_bytes() == marker
    assert config.read_bytes() == b"synthetic-private-config-do-not-open"
    assert auth.read_bytes() == b"synthetic-not-an-account-or-token"


def test_native_profile_config_added_during_setup_refused_before_process_factory(
    tmp_path, monkeypatch
):
    session, processes, profile, runtimes, marker = prepared(tmp_path)
    config = profile / "config.toml"
    original = MODULE.tempfile.mkdtemp

    def insert_after_admission(*args, **kwargs):
        runtime = original(*args, **kwargs)
        config.write_bytes(b"synthetic-config-inserted-before-launch")
        return runtime

    monkeypatch.setattr(MODULE.tempfile, "mkdtemp", insert_after_admission)
    with pytest.raises(TransportError) as error:
        session.start()
    assert error.value.code == "codex_unsafe_config"
    assert not processes.children and not processes.options
    assert config.read_bytes() == b"synthetic-config-inserted-before-launch"
    assert_clean(session, processes, profile, runtimes, marker)


def test_native_profile_config_added_after_start_refused_before_next_account_or_turn(tmp_path):
    session, processes, profile, runtimes, marker = prepared(tmp_path)
    config = profile / "config.toml"
    try:
        session.start(timeout_seconds=3)
        config.write_bytes(b"synthetic-config-inserted-after-initialize")
        with pytest.raises(TransportError) as error:
            session.propose(payload(), timeout_seconds=2)
        assert error.value.code == "codex_unsafe_config"
        methods = [row["method"] for row in logged(processes)]
        assert methods and methods[0] == "initialize"
        assert set(methods) <= {"initialize", "initialized"}
        assert session.snapshot()["native_turns_started"] == 0
    finally:
        session.close()
    assert config.read_bytes() == b"synthetic-config-inserted-after-initialize"
    assert_clean(session, processes, profile, runtimes, marker)


def test_native_profile_compares_canonical_pinned_path_not_logical_alias(tmp_path, monkeypatch):
    import hashlib

    _fixture, _, profile, runtimes, _ = prepared(tmp_path)

    class LogicalPinnedPath:
        def resolve(self, *, strict):
            assert strict is True
            return profile.resolve(strict=True)

    monkeypatch.setattr(MODULE, "_PROFILE", LogicalPinnedPath())
    monkeypatch.setattr(
        MODULE, "CLI_SHA256", hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()
    )
    # Validation only: no process factory invocation, CLI start or account read.
    session = NativeSession(sys.executable, profile, runtimes, CATALOG, authorized=True)
    parent, catalog = session._validate_profile()
    assert parent == runtimes.resolve(strict=True)
    assert catalog == CATALOG.read_bytes()
    assert session.snapshot()["native_turns_started"] == 0


@pytest.mark.parametrize("patch", [False, True])
def test_only_explicit_legacy_or_reviewed_native_patch_can_validate(tmp_path, monkeypatch, patch):
    import hashlib

    _fixture, processes, profile, runtimes, marker = prepared(tmp_path)
    executable = tmp_path / "synthetic-reviewed-cli.exe"
    executable.write_bytes(b"synthetic native CLI reviewed contract")
    digest = hashlib.sha256(executable.read_bytes()).hexdigest()
    monkeypatch.setattr(MODULE, "_PROFILE", profile)
    monkeypatch.setattr(MODULE, "CLI_SHA256", "0" * 64 if patch else digest)
    monkeypatch.setattr(MODULE, "_REVIEWED_NATIVE_PATCH_SHA256", frozenset({digest})
                        if patch else frozenset(), raising=False)
    session = NativeSession(executable, profile, runtimes, CATALOG, authorized=True)
    parent, catalog = session._validate_profile()
    assert parent == runtimes.resolve(strict=True) and catalog == CATALOG.read_bytes()
    assert session.snapshot()["native_turns_started"] == 0 and processes.children == []
    assert (profile / ".jarvis-native-profile.json").read_bytes() == marker


@pytest.mark.parametrize("changed", [False, True])
def test_unreviewed_or_modified_native_patch_cannot_validate(tmp_path, monkeypatch, changed):
    import hashlib

    _fixture, processes, profile, runtimes, marker = prepared(tmp_path)
    executable = tmp_path / "synthetic-unreviewed-cli.exe"
    executable.write_bytes(b"synthetic reviewed native CLI")
    reviewed = hashlib.sha256(executable.read_bytes()).hexdigest()
    monkeypatch.setattr(MODULE, "_PROFILE", profile)
    monkeypatch.setattr(MODULE, "CLI_SHA256", "0" * 64)
    monkeypatch.setattr(MODULE, "_REVIEWED_NATIVE_PATCH_SHA256",
                        frozenset({reviewed}) if changed else frozenset(), raising=False)
    if changed:
        executable.write_bytes(b"synthetic modified native CLI")
    session = NativeSession(executable, profile, runtimes, CATALOG, authorized=True)
    with pytest.raises(TransportError) as error:
        session._validate_profile()
    assert error.value.code == "codex_unsupported_version"
    assert processes.children == [] and session.snapshot()["native_turns_started"] == 0
    assert (profile / ".jarvis-native-profile.json").read_bytes() == marker


def test_startup_is_native_only_no_custom_endpoint_relay_or_credential_inheritance(
    tmp_path, monkeypatch
):
    forbidden = (
        "OPENAI_API_KEY",
        "CODEX_API_KEY",
        "CODEX_ACCESS_TOKEN",
        "JARVIS_CODEX_PLAN_TOKEN",
        "OPENAI_BASE_URL",
        "CODEX_REFRESH_TOKEN_URL_OVERRIDE",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "NO_PROXY",
        "CODEX_LOGIN_ISSUER",
        "CODEX_LOGIN_ISSUER_OVERRIDE",
    )
    for name in forbidden:
        monkeypatch.setenv(name, "synthetic-must-not-be-inherited")
    session, processes, profile, runtimes, marker = prepared(tmp_path)
    try:
        session.start(timeout_seconds=3)
        assert session.account_metadata()["status"] == "authenticated"
        args, options = processes.options[0]
        env = options["env"]
        assert not set(forbidden).intersection(env)
        assert env["CODEX_HOME"] == env["USERPROFILE"] == str(profile)
        assert Path(env["APPDATA"]).is_relative_to(profile)
        assert Path(env["LOCALAPPDATA"]).is_relative_to(profile)
        assert Path(env["TEMP"]).is_relative_to(runtimes)
        assert env["TMP"] == env["TEMP"]
        settings = {}
        for index, arg in enumerate(args):
            if arg == "-c":
                name, value = args[index + 1].split("=", 1)
                settings[name] = json.loads(value)
        assert settings["model_provider"] == "openai"
        assert settings["model"] == "gpt-6.1-sol"
        assert not any(name.startswith("model_providers.") for name in settings)
        assert not any("base_url" in name or "endpoint" in name for name in settings)
        assert settings["features.shell_tool"] is False
        assert settings["features.plugins"] is False
        assert settings["web_search"] == "disabled"
        assert [row["method"] for row in logged(processes)] == [
            "initialize",
            "initialized",
            "account/read",
        ]
        assert session.snapshot()["upstream_requests"] == "unknown"
        assert session.snapshot()["auth_refresh"] == "managed_by_codex"
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize("mode", ["login-normal", "login-early"])
def test_managed_login_public_type_and_correlated_completion(tmp_path, mode):
    session, processes, profile, runtimes, marker = prepared(tmp_path, mode)
    try:
        session.start(timeout_seconds=3)
        assert session.account_metadata()["status"] == "login_required"
        pending = session.start_login()
        assert pending["status"] == "pending"
        assert pending["auth_url"].startswith("https://auth.openai.com/")
        assert session.wait_login(timeout_seconds=2) == {"status": "completed", "success": True}
        assert session.account_metadata()["auth_mode"] == "chatgpt_native"
        request = next(row for row in logged(processes) if row["method"] == "account/login/start")
        assert request["params"] == {"type": "chatgpt"}
        reads = [row for row in logged(processes) if row["method"] == "account/read"]
        assert all(row["params"] == {"refreshToken": False} for row in reads)
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize(
    "mode",
    ["login-api-key-result", "login-untrusted-url", "login-wrong-id", "login-success-with-error"],
)
def test_login_wrong_type_origin_or_id_refused_without_model_turn(tmp_path, mode):
    session, processes, profile, runtimes, marker = prepared(tmp_path, mode)
    try:
        session.start(timeout_seconds=3)
        with pytest.raises(TransportError):
            session.start_login()
            session.wait_login(timeout_seconds=1)
        assert not any(row["method"] == "turn/start" for row in logged(processes))
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


def test_login_failure_sanitized_and_wait_timeout_does_not_retry_login(tmp_path):
    session, processes, profile, runtimes, marker = prepared(tmp_path, "login-failed")
    try:
        session.start(timeout_seconds=3)
        session.start_login()
        outcome = session.wait_login(timeout_seconds=1)
        assert outcome == {"status": "failed", "success": False}
        assert "synthetic-sensitive-login-detail" not in json.dumps(outcome)
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


def test_login_wait_pending_never_resubmits_start(tmp_path):
    session, processes, profile, runtimes, marker = prepared(tmp_path, "login-wait-stall")
    try:
        session.start(timeout_seconds=3)
        session.start_login()
        assert session.wait_login(timeout_seconds=0.1) == {"status": "pending"}
        assert sum(row["method"] == "account/login/start" for row in logged(processes)) == 1
        assert session.snapshot()["native_turns_started"] == 0
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize(
    "mode,kind",
    [
        ("normal", "account_id_descriptor"),
        ("account-email-fallback", "email_plan_descriptor"),
    ],
)
def test_account_descriptor_private_stable_hash_no_raw_identity(tmp_path, mode, kind):
    session, processes, profile, runtimes, marker = prepared(tmp_path, mode)
    try:
        session.start(timeout_seconds=3)
        descriptor = session.account_metadata()
        assert descriptor == session.account_metadata()
        assert (
            descriptor["status"] == "authenticated" and descriptor["auth_mode"] == "chatgpt_native"
        )
        assert descriptor["identity_kind"] == kind
        binding = descriptor["account_binding_sha256"]
        assert isinstance(binding, str) and len(binding) == 64
        assert set(binding) <= set("0123456789abcdef")
        visible = json.dumps([descriptor, session.snapshot(), repr(session)])
        assert EMAIL not in visible and ACCOUNT_ID not in visible
        assert "synthetic-private-state" not in visible
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize("mode", ["account-api-key", "account-no-auth-required", "account-null"])
def test_non_chatgpt_or_null_account_cannot_submit_turn(tmp_path, mode):
    session, processes, profile, runtimes, marker = prepared(tmp_path, mode)
    try:
        session.start(timeout_seconds=3)
        with pytest.raises(TransportError) as error:
            session.propose(payload(), timeout_seconds=2)
        assert error.value.code == "codex_not_authorized"
        assert not any(row["method"] in {"thread/start", "turn/start"} for row in logged(processes))
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize("mode", ["normal", "account-identity-unavailable"])
def test_expected_account_binding_refuses_before_thread_or_turn(tmp_path, mode):
    _unused, processes, profile, runtimes, marker = prepared(tmp_path, mode)
    session = NativeSession(
        sys.executable,
        profile,
        runtimes,
        CATALOG,
        authorized=True,
        process_factory=processes,
        expected_account_binding_sha256="0" * 64,
    )
    try:
        session.start(timeout_seconds=3)
        with pytest.raises(TransportError) as error:
            session.propose(payload(), timeout_seconds=2)
        assert error.value.code == "codex_not_authorized"
        assert not any(row["method"] in {"thread/start", "turn/start"} for row in logged(processes))
        visible = json.dumps(session.snapshot())
        assert EMAIL not in visible and ACCOUNT_ID not in visible
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


def test_same_observed_binding_can_be_reused_in_a_new_owned_session(tmp_path):
    first, processes, profile, runtimes, marker = prepared(tmp_path)
    try:
        first.start(timeout_seconds=3)
        descriptor = first.account_metadata()
    finally:
        first.close()
    session = NativeSession(
        sys.executable,
        profile,
        runtimes,
        CATALOG,
        authorized=True,
        process_factory=processes,
        expected_account_binding_sha256=descriptor["account_binding_sha256"],
    )
    try:
        session.start(timeout_seconds=3)
        assert json.loads(session.propose(payload(), timeout_seconds=3))["text"] == FINAL_TEXT
        assert session.snapshot()["account_binding_sha256"] == descriptor["account_binding_sha256"]
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize("binding", [True, "", "A" * 64, "g" * 64, "0" * 63])
def test_expected_account_binding_constructor_rejects_noncanonical_input(tmp_path, binding):
    with pytest.raises(ValueError):
        NativeSession(
            "missing-cli",
            tmp_path / "missing-profile",
            tmp_path / "missing-runtime",
            tmp_path / "missing-catalog",
            expected_account_binding_sha256=binding,
        )
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "mode", ["account-routing-base-instead-of-origin", "account-routing-foreign-origin"]
)
def test_workspace_origin_is_validated_as_origin_not_api_base_url(tmp_path, mode):
    session, processes, profile, runtimes, marker = prepared(tmp_path, mode)
    try:
        session.start(timeout_seconds=3)
        with pytest.raises(TransportError) as error:
            session.account_metadata()
        assert error.value.code == "codex_unsafe_config"
        assert session.snapshot()["native_turns_started"] == 0
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


def test_simple_conversation_exact_context_one_final_new_ephemeral_thread_per_proposal(tmp_path):
    session, processes, profile, runtimes, marker = prepared(tmp_path)
    try:
        session.start(timeout_seconds=3)
        replies = [json.loads(session.propose(payload(), timeout_seconds=3)) for _ in range(2)]
        assert all(
            reply
            == {
                "model": "gpt-6.1-sol",
                "status": "completed",
                "text": FINAL_TEXT,
                "input_tokens": None,
                "output_tokens": None,
            }
            for reply in replies
        )
        records = logged(processes)
        starts = [row["params"] for row in records if row["method"] == "thread/start"]
        turns = [row["params"] for row in records if row["method"] == "turn/start"]
        assert len(starts) == len(turns) == 2
        assert len({turn["threadId"] for turn in turns}) == 2
        assert all(start["modelProvider"] == "openai" for start in starts)
        assert all(start["ephemeral"] is True and start["dynamicTools"] == [] for start in starts)
        assert all(start["baseInstructions"] == "" for start in starts)
        assert all(start["developerInstructions"] == payload()["instructions"] for start in starts)
        assert all(start["allowProviderModelFallback"] is False for start in starts)
        assert all(
            turn["input"] == [{"type": "text", "text": "Synthetic context exactly."}]
            for turn in turns
        )
        assert all("outputSchema" not in turn for turn in turns)
        assert not any(row["method"] in {"thread/resume", "thread/fork"} for row in records)
        assert session.snapshot()["native_turns_started"] == 2
        assert session.snapshot()["upstream_requests"] == "unknown"
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize(
    "mode",
    [
        "admission-provider",
        "admission-model",
        "admission-instructions",
        "admission-write",
        "admission-network",
        "admission-persistent",
        "admission-remote-environment",
        "admission-multiple-environments",
    ],
)
def test_thread_admission_refuses_drift_before_turn_start(tmp_path, mode):
    session, processes, profile, runtimes, marker = prepared(tmp_path, mode)
    try:
        session.start(timeout_seconds=3)
        with pytest.raises(TransportError) as error:
            session.propose(payload(), timeout_seconds=2)
        assert error.value.code == "codex_unsafe_config"
        assert not any(row["method"] == "turn/start" for row in logged(processes))
        assert session.snapshot()["native_turns_started"] == 0
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize(
    "mode",
    [
        "native-shell-request",
        "native-item:commandExecution",
        "native-item:fileChange",
        "native-item:mcpToolCall",
        "native-item:webSearch",
        "native-item:collabAgentToolCall",
    ],
)
def test_native_tools_or_opaque_native_items_not_executed_or_approved(tmp_path, mode):
    session, processes, profile, runtimes, marker = prepared(tmp_path, mode)
    try:
        session.start(timeout_seconds=3)
        with pytest.raises(TransportError) as error:
            session.propose(payload(), timeout_seconds=2)
        assert error.value.code == "codex_unsafe_config"
        records = logged(processes)
        assert sum(row["method"] == "turn/start" for row in records) == 1
        assert not any(row.get("id") == "unsafe-request" for row in records)
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize(
    "mode", ["turn-eof", "turn-malformed", "turn-duplicate-json", "turn-duplicate-final"]
)
def test_protocol_failures_cannot_be_accepted_as_plain_conversation(tmp_path, mode):
    session, processes, profile, runtimes, marker = prepared(tmp_path, mode)
    try:
        session.start(timeout_seconds=3)
        with pytest.raises(TransportError):
            session.propose(payload(), timeout_seconds=2)
        assert sum(row["method"] == "turn/start" for row in logged(processes)) == 1
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


def test_start_timeout_kills_owned_peer_and_preserves_profile(tmp_path):
    session, processes, profile, runtimes, marker = prepared(tmp_path, "initialize-stall")
    with pytest.raises(TransportError) as error:
        session.start(timeout_seconds=0.3)
    assert error.value.code == "codex_timeout"
    assert_clean(session, processes, profile, runtimes, marker)


def test_early_native_item_aborts_startup_before_any_account_or_model_request(tmp_path):
    session, processes, profile, runtimes, marker = prepared(tmp_path, "initialize-native-item")
    with pytest.raises(TransportError) as error:
        session.start(timeout_seconds=3)
    assert error.value.code == "codex_unsafe_config"
    assert [row["method"] for row in logged(processes)] == ["initialize"]
    assert_clean(session, processes, profile, runtimes, marker)


def test_send_refusal_does_not_claim_turn_start_sent(tmp_path):
    session, processes, profile, runtimes, marker = prepared(tmp_path)
    try:
        session.start(timeout_seconds=3)
        send = session._send

        def refuse_turn(value, *args):
            if value.get("method") == "turn/start":
                raise TransportError("codex_process_failed")
            return send(value, *args)

        session._send = refuse_turn
        with pytest.raises(TransportError):
            session.propose(payload(), timeout_seconds=2)
        assert session.snapshot()["native_turns_started"] == 0
        assert session.snapshot()["native_turns_completed"] == 0
        assert not any(row["method"] == "turn/start" for row in logged(processes))
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize("cancelled", [False, True])
def test_turn_timeout_or_cancellation_no_retry_and_explicit_owned_cleanup(tmp_path, cancelled):
    session, processes, profile, runtimes, marker = prepared(tmp_path, "turn-stall")
    cancel = threading.Event()
    timer = None
    try:
        session.start(timeout_seconds=3)
        if cancelled:
            timer = threading.Timer(0.15, cancel.set)
            timer.start()
        with pytest.raises(TransportError) as error:
            session.propose(payload(), timeout_seconds=2 if cancelled else 0.3, cancellation=cancel)
        assert error.value.code == ("codex_cancelled" if cancelled else "codex_timeout")
        assert sum(row["method"] == "turn/start" for row in logged(processes)) == 1
    finally:
        if timer is not None:
            timer.cancel()
            timer.join()
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


def test_readers_join_before_pipe_disposal(tmp_path, monkeypatch):
    session, processes, profile, runtimes, marker = prepared(tmp_path)
    session.start(timeout_seconds=5)
    child, = processes.children
    closed_at_join = []
    for reader in session._readers:
        def join(*args, original=reader.join, **kwargs):
            closed_at_join.append((child.stdout.closed, child.stderr.closed))
            return original(*args, **kwargs)

        monkeypatch.setattr(reader, "join", join)
    session.close()
    assert len(closed_at_join) == len(session._readers) >= 2
    assert all(ports == (False, False) for ports in closed_at_join)
    assert_clean(session, processes, profile, runtimes, marker)


def test_sensitive_stderr_not_exported_by_snapshot_or_error(tmp_path):
    session, processes, profile, runtimes, marker = prepared(tmp_path, "sensitive-stderr")
    try:
        session.start(timeout_seconds=3)
        with pytest.raises(TransportError) as error:
            session.propose(payload(), timeout_seconds=2)
        visible = json.dumps(session.snapshot()) + repr(error.value)
        assert "synthetic-fixture-secret" not in visible and "access_token" not in visible
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


def test_account_change_during_turn_refused_not_returned_as_success(tmp_path):
    session, processes, profile, runtimes, marker = prepared(tmp_path, "account-changing")
    try:
        session.start(timeout_seconds=3)
        with pytest.raises(TransportError) as error:
            session.propose(payload(), timeout_seconds=2)
        assert error.value.code == "codex_unsafe_config"
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize("attachment", [None, "another-thread", "", False])
def test_optional_native_thread_attachment_cannot_bridge_isolated_threads(tmp_path, attachment):
    session, processes, profile, runtimes, marker = prepared(tmp_path)
    original = session._rpc

    def attached(method, *args, **kwargs):
        value = original(method, *args, **kwargs)
        if method == "thread/start":
            value["thread"]["attachedToThreadId"] = attachment
        return value

    session._rpc = attached
    try:
        session.start(timeout_seconds=3)
        if attachment is None:
            assert json.loads(session.propose(payload(), timeout_seconds=2))["text"] == FINAL_TEXT
        else:
            with pytest.raises(TransportError) as error:
                session.propose(payload(), timeout_seconds=2)
            assert error.value.code == "codex_unsafe_config"
            assert not any(row["method"] == "turn/start" for row in logged(processes))
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)


@pytest.mark.parametrize("moderation,allowed", [
    (None, True), ({"moderated": False}, True),
    ({"moderated": False, "display": None}, True),
    ({"moderated": True}, False),
    ({"moderated": False, "display": {"action": "block"}}, False),
    ({"moderated": 0}, False), ({}, False), (False, False),
    ({"moderated": False, "extra": "unknown"}, False),
])
def test_native_moderation_or_display_restrictions_never_become_a_final(
    tmp_path, moderation, allowed
):
    session, processes, profile, runtimes, marker = prepared(tmp_path)
    original = session._receive

    def moderated(*args, **kwargs):
        value = original(*args, **kwargs)
        if value.get("method") == "item/completed":
            value["params"]["item"]["moderation"] = moderation
        return value

    session._receive = moderated
    try:
        session.start(timeout_seconds=3)
        if allowed:
            assert json.loads(session.propose(payload(), timeout_seconds=2))["text"] == FINAL_TEXT
        else:
            with pytest.raises(TransportError) as error:
                session.propose(payload(), timeout_seconds=2)
            assert error.value.code == "codex_inference_failed"
            assert session.snapshot()["native_turns_completed"] == 0
        assert sum(row["method"] == "turn/start" for row in logged(processes)) == 1
    finally:
        session.close()
    assert_clean(session, processes, profile, runtimes, marker)

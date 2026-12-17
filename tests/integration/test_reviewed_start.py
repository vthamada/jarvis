"""Use the real launcher, model profiles, Core and workspace; intercept only the server."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from inference_service import codex_native_app_server_transport as native
from test_agent_codex_slot import roster
from test_durable_conversation_service import identity

from apps.jarvis_api import __main__ as api
from apps.jarvis_api import local_server
from apps.jarvis_api.local_conversation_profile import LocalConversationProfile
from apps.jarvis_api.native_conversation_profile import MODEL, NativeConversationProfile
from apps.jarvis_console import launch_jarvis, native_account
from apps.jarvis_console.launch_jarvis import build_args

STUDIO = "qwen/qwen3-1.7b"


def synthetic_config(private, *, second):
    root = private / "agent" if second else private
    report = root / "jarvis-reports" / "documentation.txt"
    report.parent.mkdir(parents=True)
    report.write_text("B synthetic source" if second else "A synthetic source", "utf-8")
    body = dict(
        schema_version="jarvis-native-conversation-profile-v3",
        model=MODEL,
        executable=str(private / "unopened-codex.exe"),
        profile_dir=str(root / "codex-native"),
        runtime_parent=str(root / "codex-setup-runtime"),
        model_catalog=str(root / "catalog.json"),
        account_binding_sha256=("b" if second else "a") * 64,
        interaction_scope="dialogue_tools",
        reports={"documentation": str(report)},
        timeout_seconds=20,
        max_application_turns=3 if second else 4,
        include_canonical_history=False,
        acknowledge_upstream_egress=True,
        acknowledge_native_internal_requests=True,
    )
    if second:
        body["native_slot"] = "agent"
    path = root / "conversation-v2.json"
    path.write_text(json.dumps(body), "utf-8")
    return path


@pytest.mark.parametrize("argv, primary, routes, login, adaptive", [
    (["--chat", "qwen"], "ollama-qwen", {"ollama-qwen"}, False, True),
    (["--chat", "qwen", "--second", "--web-login"], "ollama-qwen",
     {"ollama-qwen", "codex-agent"}, True, True),
    (["--chat", "codex"], "default", {"default"}, False, False),
    (["--chat", "codex", "--web-login"], "default", {"default"}, True, False),
    (["--chat", "codex", "--second"], "default", {"default", "codex-agent"}, False, False),
    (["--chat", "codex", "--second", "--qwen-agents", "--studio", STUDIO, "--web-login",
      "--adaptive"], "default", {"default", "codex-agent", "ollama-qwen", "lmstudio"}, True, True),
])
def test_launch_reaches_api_without_inference(
    argv, primary, routes, login, adaptive, tmp_path, monkeypatch, capsys,
):
    private = tmp_path / "private"
    configs = {
        "default": synthetic_config(private, second=False),
        "codex-agent": synthetic_config(private, second=True),
    }
    originals = {path: path.read_bytes() for path in configs.values()}
    examples = tmp_path / "examples"
    examples.mkdir()
    sources = {examples / name for name in ("recebimento.txt", "saida.txt")}
    for path in sources:
        path.write_text("Synthetic test data.", "utf-8")

    def forbidden(*args, **kwargs):
        pytest.fail("unexpected model, account, browser or non-workspace runtime")

    monkeypatch.setattr(native, "_PROFILE", private / "codex-native")
    monkeypatch.setattr(native.NativeSession, "start", forbidden)
    monkeypatch.setattr(native_account, "check_profile", forbidden)
    monkeypatch.setattr(native_account.webbrowser, "open", forbidden)
    monkeypatch.setattr(NativeConversationProfile, "_provider", forbidden)
    monkeypatch.setattr(LocalConversationProfile, "_provider", forbidden)
    monkeypatch.setattr(api, "create_owned_runtime", forbidden)
    received = []

    def capture(service, port, **options):
        assert not options
        profiles = {name: binding[0] for name, binding in (
            ("codex-agent", service._native_agent_route),
            ("ollama-qwen", service._local_agent_route),
            ("lmstudio", service._studio_agent_route),
        ) if binding is not None}
        if not service.local_dialogue_enabled:
            profiles["default"] = service._conversation_profile
        assert all(service._agent_profile(ref) is profile for ref, profile in profiles.items())
        received.append((service, profiles))
        return SimpleNamespace(server_port=0, serve_forever=lambda: None, server_close=lambda: None,
                               auth=SimpleNamespace(pairing_secret="test", close=lambda: None))

    monkeypatch.setattr(local_server, "create_server", capture)
    args = build_args(argv, private=private, examples=examples)
    assert type(args) is list and all(isinstance(item, str) for item in args)
    assert args.count("--conversation-workspace") == args.count("--agent-profiles") == 1
    workspace = Path(args[args.index("--conversation-workspace") + 1]).resolve()
    assert workspace != private and workspace.is_relative_to(private)
    for area in ("codex-native", "codex-setup-runtime", "agent", "jarvis-reports"):
        assert not workspace.is_relative_to(private / area)
    for route, flag in (("default", "--native-conversation-profile"),
                        ("codex-agent", "--native-agent-profile")):
        assert args.count(flag) == int(route in routes)
        if route in routes:
            assert Path(args[args.index(flag) + 1]) == configs[route]
    assert api.main(args) == 0
    (service, profiles), = received
    assert service.runtime_dir.parent == workspace
    assert service.agent_profiles_enabled
    assert service.native_accounts_enabled is login
    assert service.adaptive_dialogue_enabled is adaptive
    assert set(profiles) == routes
    assert service._conversation_profile is profiles[primary]
    for ref, profile in profiles.items():
        assert profile.application_turns_reserved == 0
        assert profile.model_ref == ref
        if ref in configs:
            folder = configs[ref].parent
            assert profile._account == ("b" if ref == "codex-agent" else "a") * 64
            assert profile._paths[1:] == (
                folder / "codex-native", folder / "codex-setup-runtime", folder / "catalog.json",
            )
            expected_report = folder / "jarvis-reports" / "documentation.txt"
            assert profile._reports == (("documentation", expected_report),)
            assert profile._maximum == (3 if ref == "codex-agent" else 4)
        else:
            assert profile._maximum == 6
            assert profile.model == ("qwen3:4b-instruct" if ref == "ollama-qwen" else STUDIO)
            assert {path for _, path in profile._reports} == sources
    if {"default", "codex-agent"} <= routes:
        assert profiles["codex-agent"].separate_from(profiles["default"])
    assert all(path.read_bytes() == original for path, original in originals.items())
    out = capsys.readouterr()
    assert not out.err and ("Account controls:" in out.out) is login
    for token in (str(private), "a" * 64, "b" * 64, "synthetic source"):
        assert token not in out.out



def test_restarting_and_switching_the_team(monkeypatch, tmp_path, capsys,
                                           synthetic_launch_directory):
    """Reopen after changing B: never inherit another team's roster or sessions."""
    private = tmp_path / "private"
    synthetic_config(private, second=False)
    path = synthetic_config(private, second=True)
    original = path.read_text(encoding="utf-8")
    changed = original.replace("b" * 64, "c" * 64)
    assert changed != original

    def forbidden(*args, **kwargs):
        pytest.fail("unexpected provider access")

    monkeypatch.setattr(native, "_PROFILE", private / "codex-native")
    monkeypatch.setattr(native.NativeSession, "start", forbidden)
    monkeypatch.setattr(NativeConversationProfile, "_provider", forbidden)
    synthetic_launch_directory(private)
    monkeypatch.setattr(launch_jarvis, "_check_qwen", forbidden)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    replies = iter(["", "INICIAR", "INICIAR", "INICIAR", "INICIAR"])
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    observed = []

    def capture(service, port, **options):
        owner = identity("abcd"[len(observed)])
        if not observed:
            roster(service, owner)
        snapshot = service.agent_profiles(owner)
        observed.append((
            service.runtime_dir,
            service.conversation_list(owner)["conversations"],
            snapshot["agents"], snapshot["groups"],
        ))
        return SimpleNamespace(server_port=0, serve_forever=lambda: None, server_close=lambda: None,
                               auth=SimpleNamespace(pairing_secret="mock", close=lambda: None))

    monkeypatch.setattr(local_server, "create_server", capture)
    args = ["--chat", "codex", "--second", "--run"]
    assert launch_jarvis.main(args) == 2
    assert not observed and not (private / "start-workspaces").exists()
    assert launch_jarvis.main(args) == 0
    assert launch_jarvis.main(args + ["--web-login"]) == 0
    path.write_text(changed, encoding="utf-8")
    assert launch_jarvis.main(args) == 0
    path.write_text(original, encoding="utf-8")
    assert launch_jarvis.main(args) == 0
    first, restart, other, restored = observed
    assert first == restart == restored
    assert len(first[1]) == len(first[2]) == 2 and len(first[3]) == 1
    assert first[0] != other[0] and other[1:] == ([], [], [])
    out = capsys.readouterr().out
    for sensitive in (str(private), "a" * 64, "b" * 64, "c" * 64):
        assert sensitive not in out

"""The LM Studio agent route must stay explicit, finite and separate at startup."""

from types import SimpleNamespace

import pytest
from test_durable_conversation_service import identity
from test_local_agent_startup import options

from apps.jarvis_api import __main__ as startup
from apps.jarvis_api import local_server, native_conversation_profile

MODEL = "qwen/qwen3-1.7b"


def studio(tmp_path):
    return ["--lmstudio-agent-model", MODEL, "--lmstudio-turns", "7",
            "--lmstudio-report", "inventory", str(tmp_path / "unopened.txt"),
            "--acknowledge-lmstudio-egress"]


def native(tmp_path, monkeypatch, scope):
    def disabled():
        pytest.fail("unexpected native provider")

    profile = native_conversation_profile.NativeConversationProfile(
        authorized=True, model=native_conversation_profile.MODEL, executable=tmp_path / "no.exe",
        profile_dir=tmp_path / "unopened", runtime_parent=tmp_path / "private-runtime",
        model_catalog=tmp_path / "no-catalog.json", account_binding_sha256="a" * 64,
        reports={} if scope == "dialogue" else {"docs": tmp_path / "native.txt"},
        interaction_scope=scope, timeout_seconds=15, max_application_turns=3,
        include_canonical_history=False, acknowledge_upstream_egress=True,
        acknowledge_native_internal_requests=True, port_factory=disabled,
    )
    monkeypatch.setattr(native_conversation_profile, "load_native_conversation_profile",
                        lambda *_: profile)
    return ["--enable-native-conversation", "--native-conversation-profile",
            str(tmp_path / "unopened.json")]


@pytest.mark.parametrize(("primary", "ollama"), [
    ("ollama", True), ("dialogue", False), ("dialogue_tools", True),
])
def test_host_selects_studio_and_preserves_primary(
    tmp_path, monkeypatch, capsys, primary, ollama,
):
    args = options(tmp_path)
    if not ollama:
        args = args[:args.index("--enable-local-agents")]
    if primary == "ollama":
        args += ["--enable-local-dialogue", "--enable-adaptive-dialogue"]
    else:
        args += native(tmp_path, monkeypatch, primary)
    args += studio(tmp_path) + ["--lmstudio-report", "second", str(tmp_path / "second.txt")]
    captured = []

    def before_listen(service, port, **kwargs):
        owner = identity("e")
        snapshot = service.agent_profiles(owner)
        captured.append({model["model_ref"] for model in snapshot["models"]})
        entry = {"model_ref": "lmstudio", "label": "LM Studio local · " + MODEL}
        assert entry in snapshot["models"]
        assert service.local_dialogue_enabled is (primary == "ollama")
        selected = service._agent_profile("lmstudio")
        assert selected is not service._conversation_profile
        assert selected.model == MODEL and selected.resource_ids == ("inventory", "second")
        assert selected._maximum == 7 and selected.application_turns_reserved == 0
        if ollama:
            local = service._agent_profile("ollama-qwen")
            assert local.resource_ids == ("documents",) and local._maximum == 5
        return SimpleNamespace(auth=SimpleNamespace(pairing_secret="demo", close=lambda: None),
                               server_port=0, serve_forever=lambda: None, server_close=lambda: None)

    monkeypatch.setattr(local_server, "create_server", before_listen)
    assert startup.main(args) == 0
    expected = {"lmstudio"}
    if primary != "ollama":
        expected.add("default")
    if ollama:
        expected.add("ollama-qwen")
    assert captured == [expected]
    output = capsys.readouterr().out
    assert "LM Studio" in output and "unopened" not in output and "second.txt" not in output


@pytest.mark.parametrize("invalid", [
    "model", "turns", "report", "consent", "workspace", "agents", "primary", "reports_only",
    "duplicate", "third", "relative", "zero", "above_limit", "url", "double_model",
    "double_budget",
])
def test_invalid_studio_setup_stops_before_workspace(tmp_path, monkeypatch, capsys, invalid):
    args = options(tmp_path) + ["--enable-local-dialogue", "--enable-adaptive-dialogue"]
    extra = studio(tmp_path)
    if invalid == "model":
        del extra[:2]
    elif invalid == "turns":
        del extra[2:4]
    elif invalid == "report":
        del extra[4:7]
    elif invalid == "consent":
        extra.pop()
    elif invalid == "workspace":
        del args[1:3]
    elif invalid == "agents":
        args.remove("--agent-profiles")
        args.remove("--enable-local-agents")
    elif invalid == "primary":
        args = args[:4]
    elif invalid == "reports_only":
        args = args[:4] + native(tmp_path, monkeypatch, "reports")
    elif invalid == "duplicate":
        extra.extend(extra[4:7])
    elif invalid == "third":
        for name in ("two", "three"):
            extra += ["--lmstudio-report", name, str(tmp_path / (name + ".txt"))]
    elif invalid == "relative":
        extra[6] = "relative.txt"
    elif invalid in ("zero", "above_limit"):
        extra[3] = "0" if invalid == "zero" else "65"
    elif invalid == "url":
        extra[1] = "https://example.invalid"
    elif invalid == "double_model":
        extra += ["--lmstudio-agent-model", "other"]
    elif invalid == "double_budget":
        extra += ["--lmstudio-turns", "30"]

    def refused(*args, **kwargs):
        pytest.fail("invalid studio options reached runtime")

    monkeypatch.setattr(startup, "create_owned_runtime", refused)
    monkeypatch.setattr(local_server, "create_server", refused)
    assert startup.main(args + extra) == 2
    assert not (tmp_path / "workspace").exists()
    assert capsys.readouterr().err == "invalid_local_web_options\n"

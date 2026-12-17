"""Paired, idle metadata. No provider startup, account query, or budget reservation."""
import json

import pytest
from test_agent_provider_routes import create, service_at
from test_durable_conversation_service import ask, identity
from test_local_dialogue_tools_web import GREETING
from test_local_native_conversation_web import configured as reports
from test_studio_destinations import start
from test_web_local_conversation import GREETING as LOCAL_GREETING
from test_web_local_conversation import _respond

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.native_conversation_profile import _BoundedConversationProfile


def info(service, owner):
    return service.agent_profiles(owner, include_destinations=True)["destinations"]


def test_info_keeps_legacy_shape_and_never_opens_profile_or_calls_provider(tmp_path, monkeypatch):
    service, cloud, local, studio, _ = start(tmp_path)
    owner = identity("c")

    def unexpected(*args, **kwargs):
        raise AssertionError("profile must not acquire a provider to show its local budget")

    try:
        before = service.agent_profiles(owner)
        assert "destinations" not in before
        monkeypatch.setattr(_BoundedConversationProfile, "ensure_available", unexpected)
        for ref in ("default", "ollama-qwen", "lmstudio"):
            monkeypatch.setattr(type(service._agent_profile(ref)), "_provider", unexpected)
        rows = info(service, owner)
        assert rows == [
            dict(model_ref=ref, kind=kind, state="configured", remaining=6, test_transport=True)
            for ref, kind in (("default", "codex_native"), ("ollama-qwen", "ollama"),
                              ("lmstudio", "lmstudio"))
        ]
        assert tmp_path.name not in json.dumps(rows)
        assert service.agent_profiles(owner) == before
        assert not cloud.payloads and not local.payloads and not studio.payloads
    finally:
        service.close()


def test_only_selected_profile_spends_and_stopped_is_not_available(tmp_path):
    service, cloud, local, studio, _ = start(tmp_path, maximum=1)
    owner = identity("d")
    try:
        before = info(service, owner)
        assert before[-1]["remaining"] == 1
        create(service, owner, "lmstudio")
        ask(service, owner, GREETING)
        after = info(service, owner)
        assert after[:2] == before[:2]
        assert after[-1] == dict(before[-1], state="exhausted", remaining=0)
        service._agent_profile("default").stop()
        assert info(service, owner)[0] == dict(before[0], state="stopped")
        assert not cloud.payloads and not local.payloads and len(studio.payloads) == 1
    finally:
        service.close()


@pytest.mark.parametrize("report_only", [True, False])
def test_default_label_does_not_imply_dialogue_or_login(tmp_path, report_only):
    profile, opened = None, []
    if report_only:
        unused, profile, _, _, opened = reports(tmp_path)
        unused.close()
    store = ConversationWorkspace(tmp_path / "owned", authorized=True)
    service = AnalysisService(store.runtime_dir, conversation_workspace=store,
                              conversation_profile=profile, enable_agent_profiles=True)
    try:
        row, = info(service, identity("a"))
        assert row == dict(model_ref="default", remaining=None, test_transport=report_only,
                           state="not_dialogue" if report_only else "unavailable",
                           kind="codex_native" if report_only else "unconfigured")
        assert not opened
    finally:
        service.close()


@pytest.mark.parametrize("direct", [True, False])
def test_local_personal_and_agent_budget_are_shared_not_added(tmp_path, direct):
    service, _, local = service_at(tmp_path, remote=False, maximum=1)
    owner = identity("c")
    try:
        row, = info(service, owner)
        assert row["remaining"] == 1 and row["kind"] == "ollama"
        # The default scripted peer selects a read. With only one proposal
        # it cannot finish that turn, so the profile must stop, not just empty.
        if direct:
            local.after = _respond
        _, result = ask(service, owner, LOCAL_GREETING)
        assert result["dialogue_tools_status"] == ("completed" if direct else "not_completed")
        state = "exhausted" if direct else "stopped"
        assert info(service, owner) == [dict(row, remaining=0, state=state)]
        assert len(local.payloads) == 1
    finally:
        service.close()

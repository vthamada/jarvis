"""Local Web is an explicit, finite, read-only option."""
from threading import Event

import pytest


def _options(tmp_path):
    return dict(authorized=True, reports={"a": tmp_path / "x.txt"}, timeout_seconds=85,
                max_application_turns=3, include_canonical_history=True,
                acknowledge_upstream_egress=True)


@pytest.mark.parametrize("options", [
    {"authorized": 1}, {"acknowledge_upstream_egress": False},
    {"reports": {}}, {"timeout_seconds": 86}, {"max_application_turns": True},
    {"include_canonical_history": 1}, {"max_application_turns": 0},
])
def test_refuses_invalid_local_scope(tmp_path, options):
    from apps.jarvis_api.local_conversation_profile import LocalConversationProfile

    with pytest.raises(ValueError):
        LocalConversationProfile(**(_options(tmp_path) | options))


def test_live_local_constructs_without_account_socket_or_read(tmp_path, monkeypatch):
    import socket

    from apps.jarvis_api.local_conversation_profile import LocalConversationProfile

    def refuse(*args, **kwargs):
        pytest.fail("unexpected socket")

    monkeypatch.setattr(socket, "socket", refuse)
    profile = LocalConversationProfile(**_options(tmp_path))
    config = profile.config_for(Event())
    assert config.model == "qwen3:4b-instruct"
    assert config.expected_provider_id == "chat_completions_local"
    assert config.report_tools.max_tool_calls == 1
    assert profile._port is None
    assert profile._provider().evidence_mode == "live"
    assert profile.application_turns_reserved == 0
    assert not (tmp_path / "x.txt").exists()
    profile.model = "other"
    with pytest.raises(ValueError):
        profile.ensure_available()


def test_wrong_transport_burns_once_and_stops(tmp_path):
    from test_native_conversation_profile import Backend, request

    from apps.jarvis_api.local_conversation_profile import LocalConversationProfile

    wrong = Backend()
    profile = LocalConversationProfile(**_options(tmp_path), port_factory=lambda: wrong)
    config = profile.config_for(Event())
    result = config.port.infer(request(model=config.model))
    assert result.status == "failed" and not wrong.calls
    assert profile.application_turns_reserved == 1
    with pytest.raises(ValueError):
        profile.ensure_available()

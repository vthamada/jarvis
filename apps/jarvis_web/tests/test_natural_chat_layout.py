"""Authored chat layout safety, separate from rendered/browser acceptance."""

from apps.jarvis_web.tests.test_cinematic_ui_contract import ROOT, document


def test_chat_log_precedes_composer_and_contains_no_authored_conversation():
    page = document("live-index.html")
    chat = page.ids["live-chat"]
    log = page.ids["live-chat-messages"]
    empty = page.ids["live-chat-empty"]
    assert chat.tag == "section" and log in page.nodes
    assert chat in log.ancestors and chat in empty.ancestors
    assert log.attrs.get("role") == "log"
    assert log.attrs.get("aria-live") == "polite"
    assert log.attrs.get("aria-relevant") == "additions text"
    assert not log.text
    assert page.nodes.index(chat) < page.nodes.index(page.ids["live-form"])
    assert not any(node.tag == "details" for node in chat.ancestors)
    assert "análise" in empty.text.casefold()


def test_response_sources_and_technical_metadata_start_collapsed_not_deleted():
    page = document("live-index.html")
    result = page.ids["live-result"]
    details = page.ids["live-response-details"]
    assert result in details.ancestors and details.tag == "details"
    assert "open" not in details.attrs
    assert "hidden" in result.attrs
    assert "Fontes e detalhes da resposta" in page.ids["live-response-summary"].text
    for identifier in (
        "live-metadata", "live-governance", "live-result-query", "live-projection",
        "live-conversation-projection", "live-final", "live-canonical-details",
    ):
        assert details in page.ids[identifier].ancestors
    assert page.ids["live-final"].tag == "pre"
    assert not page.ids["live-final"].text


def test_egress_and_memory_consent_stay_visible_before_submission():
    page = document("live-index.html")
    for identifier in (
        "live-query-help", "live-generative-consent", "live-generative-help",
        "live-conversation-consent", "live-conversation-help", "live-send",
    ):
        node = page.ids[identifier]
        assert "hidden" not in node.attrs
        assert not any(node.tag == "details" for node in node.ancestors)
    for identifier in ("live-generative-consent", "live-conversation-consent"):
        assert "checked" not in page.ids[identifier].attrs
        assert "disabled" in page.ids[identifier].attrs
    assert "memória canônica" in page.ids["live-query-help"].text
    assert "podem sair para o Codex" in page.ids["live-conversation-help"].text


def test_optional_voice_setup_is_collapsed_without_automatic_capture_or_speech():
    page = document("live-index.html")
    options = page.ids["live-voice-options"]
    assert options.tag == "details" and "open" not in options.attrs
    for identifier in ("live-auto-speak", "live-voice-play", "live-voice-review"):
        assert options in page.ids[identifier].ancestors
    assert "checked" not in page.ids["live-auto-speak"].attrs
    assert "disabled" in page.ids["live-auto-speak"].attrs
    assert not any(node.tag == "details" for node in page.ids["live-voice-status"].ancestors)
    assert not any(node.tag == "details" for node in page.ids["live-mic-start"].ancestors)
    assert not any("autoplay" in node.attrs for node in page.nodes)


def test_chat_css_is_scoped_readable_and_keeps_document_scrolling():
    css = (ROOT / "cinematic.css").read_text(encoding="utf-8")
    assert '.cinematic-interface #live-shell[data-chat="active"]' in css
    assert ".chat-message-body" in css and ".chat-message[data-role=\"user\"]" in css
    assert "white-space: pre-wrap" in css
    assert "overflow-wrap: anywhere" in css
    assert "@media (max-width: 560px)" in css
    assert "chat-thread" in css
    assert ".chat-message-actions" in css
    assert "@import" not in css and "url(" not in css

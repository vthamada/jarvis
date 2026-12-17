"""Private JSON activation -> HTTP/Core -> distant USER recall, without migration.

Only the inference factory is replaced. Profile loading, files, consent, tools,
canonical persistence and ticket recovery use their real implementations.
"""

import json

import pytest
from test_local_dialogue_tools_web import NativeMixedPeer, turn
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_query_aware_dialogue_history import FACT, QUERY, seed

from apps.jarvis_api import native_conversation_profile as native
from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.dialogue_tools_projection import dialogue_tools_narration
from apps.jarvis_console.voice_pilot import _isolated_core


def load_synthetic_profile(path, monkeypatch, *, lexical, history=True, maximum=5):
    paths = {name: path.parent / (name + ".txt")
             for name in ("documentation", "observability")}
    paths["documentation"].write_text("Documentation has 13 reviewed items.", encoding="utf-8")
    paths["observability"].write_text("Observability p95 is 170ms.", encoding="utf-8")
    data = {
        "schema_version": "jarvis-native-conversation-profile-v3",
        "interaction_scope": "dialogue_tools", "model": "gpt-6.1-sol",
        "executable": str(path.parent / "unopened-cli.exe"),
        "profile_dir": str(path.parent / "unopened-account"),
        "runtime_parent": str(path.parent / "native-runtimes"),
        "model_catalog": str(path.parent / "unopened-catalog.json"),
        "account_binding_sha256": "a" * 64,
        "reports": {name: str(value) for name, value in paths.items()},
        "timeout_seconds": 15, "max_application_turns": maximum,
        "include_canonical_history": history, "include_lexical_history": lexical,
        "acknowledge_upstream_egress": True, "acknowledge_native_internal_requests": True,
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    peer, factories = NativeMixedPeer(), []
    original = native.NativeConversationProfile

    def compose(**options):
        assert options["include_lexical_history"] is lexical
        assert options["include_canonical_history"] is history
        return original(**options, port_factory=lambda: factories.append(True) or peer)

    with monkeypatch.context() as injection:
        injection.setattr(native, "NativeConversationProfile", compose)
        profile = native.load_native_conversation_profile(path, path.parent / "workspace")
    assert type(profile) is original
    assert profile.application_turns_reserved == 0 and factories == []
    return profile, peer, factories


@pytest.mark.parametrize("lexical", [False, True], ids=["recent", "lexical"])
def test_json_activation_preserves_same_store_across_tools_memory_and_control(
    running, tmp_path, monkeypatch, lexical,
):
    selected, peer, factories = load_synthetic_profile(
        tmp_path / "selected-profile.json", monkeypatch, lexical=lexical,
    )
    service = AnalysisService(tmp_path / "shared-core", conversation_profile=selected)
    running["server"].analysis_service = service
    _, identity = pair(running)
    control = None
    try:
        turn(running, "Olá, JARVIS!")
        core = service._core
        repository = core.memory_service.repository
        greeting = repository.fetch_recent_turns(identity["session_ref"], 1)[0]
        seed(repository, subject=greeting.user_id, session=identity["session_ref"])
        originals = repository.fetch_recent_turns(identity["session_ref"], 100)
        assert len(originals) == 13 and greeting in originals

        _, report = turn(
            running, "Compare documentation and observability pilot reports for Aurora.",
        )
        assert report["dialogue_tools_reply_kind"] == "report_analysis"
        assert report["dialogue_tools_observation_count"] == 2
        assert "13 reviewed items" in dialogue_tools_narration(report)
        ticket, remembered = turn(running, QUERY)
        records = peer.payloads[-1]["conversation_recall"]["records"]
        admitted_users = [row["content"] for row in records if row["speaker"] == "user"]
        assert (FACT in admitted_users) is lexical
        if lexical:
            assert "Safira" in dialogue_tools_narration(remembered)
        assert selected.application_turns_reserved == len(peer.payloads) == 5
        assert factories == [True]

        code, _, body = request(running, "GET", "/api/results/" + ticket)
        assert code == 200 and json.loads(body)["result"] == remembered
        assert len(peer.payloads) == 5
        service._worker.join(timeout=2)

        empty, other, _ = load_synthetic_profile(
            tmp_path / "control-profile.json", monkeypatch,
            lexical=False, history=False, maximum=1,
        )
        control = AnalysisService(tmp_path / "control-runtime", conversation_profile=empty,
                                  core_factory=lambda _runtime: core)
        running["server"].analysis_service = control
        _, hidden = turn(running, QUERY)
        assert empty.application_turns_reserved == len(other.payloads) == 1
        assert other.payloads[0].get("history", []) == []
        assert other.payloads[0]["conversation_recall"]["records"] == []
        assert "Safira" not in dialogue_tools_narration(hidden)
        assert control._core is service._core is core
        rows = repository.fetch_recent_turns(identity["session_ref"], 100)
        assert len(rows) == 16 and rows[:13] == originals
        restarted = _isolated_core(service.runtime_dir)
        assert restarted.memory_service.repository.fetch_recent_turns(
            identity["session_ref"], 100,
        ) == rows
    finally:
        service.close()
        if control is not None:
            control.close()

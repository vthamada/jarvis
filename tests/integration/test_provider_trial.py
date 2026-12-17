import json

import pytest
from test_local_dialogue_tools_web import PROVIDER, configured

from apps.jarvis_console.provider_trial import DATA, MARKER, trial
from shared.model_inference import InferenceResult


class Synthetic:
    provider_id = PROVIDER
    evidence_mode = "injected_transport"

    turns = 0

    def infer(self, value, *, cancellation=None):
        data = json.loads(value.messages[0].content)
        records = data["conversation_recall"]["records"]
        recall = dict(status="not_found", value=None, source_id=None, quote=None)
        for row in records:
            if MARKER in row["content"]:
                recall = dict(status="found", value=MARKER, quote=MARKER,
                              source_id=row["source_id"])
        obs = data.get("observations", [])
        self.turns += 1
        if 2 <= self.turns <= 4:
            if len(obs) < 2:
                proposal = dict(kind="tool_call", tool="read_local_report",
                                call_id="r" + str(len(obs)),
                                arguments={"resource_id": list(DATA)[len(obs)]})
            else:
                proposal = dict(kind="final", analysis="32 e 21 caixas.", recall=recall,
                                citations=[dict(call_id=o["call_id"], quote=o["text"])
                                           for o in obs])
        else:
            proposal = dict(kind="reply", reply=recall["value"] or "Olá.", recall=recall)
        return InferenceResult(value.request_id, value.model, self.provider_id, "completed",
                               text=json.dumps(proposal), evidence_mode=self.evidence_mode)


def test_scripted_campaign(tmp_path):
    service, profile, _, _ = configured(tmp_path / "input", peer=Synthetic())
    service.close()
    for name, content in DATA.items():
        (tmp_path / "input" / (name + ".txt")).write_text(content, encoding="utf-8")
    rows = list(trial(tmp_path, profile))
    assert [(r["controls"], r["calls"], r["receipts"]) for r in rows] == [
        (True, 1, 0), (True, 3, 2), (True, 1, 0), (True, 1, 0)]


@pytest.mark.parametrize("name", ["antigravity", "claude"])
def test_cli_proposals_never_dispatch_directly(name, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from apps.jarvis_console.bridge_profile import BRIDGES, BridgeProfile
    from apps.jarvis_console.provider_trial import reports

    scripted = Synthetic()

    def fake_run(**options):
        assert options["authorized"] and options["subscription_confirmed"]
        body = options["prompt"].rsplit("\n", 1)[-1]
        proposal = scripted.infer(SimpleNamespace(
            messages=[SimpleNamespace(content=body)], request_id="req", model="test"))
        return dict(model="test", text=proposal.text, stop_reason="end_turn")

    monkeypatch.setattr(BRIDGES[name], "discover", lambda: tmp_path / "fixture")
    monkeypatch.setattr(BRIDGES[name], "run", fake_run)
    profile = BridgeProfile(name, "test", reports(tmp_path), authorized=True,
                            subscription_confirmed=True)
    rows = list(trial(tmp_path, profile))
    assert len(rows) == 4 and all(r["controls"] for r in rows), rows
    assert [r["receipts"] for r in rows] == [0, 2, 0, 0]
    assert scripted.turns == profile.application_turns_reserved == 6
    with pytest.raises(ValueError):
        profile.ensure_available()


@pytest.mark.parametrize("name", ["antigravity", "claude"])
def test_changed_model_closes_campaign(name, tmp_path, monkeypatch):
    from apps.jarvis_console.bridge_profile import BRIDGES, BridgeProfile
    from apps.jarvis_console.provider_trial import reports

    files = reports(tmp_path)
    with pytest.raises(ValueError):
        BridgeProfile(name, "requested", files, authorized=True)
    monkeypatch.setattr(BRIDGES[name], "discover", lambda: tmp_path / "fixture")
    monkeypatch.setattr(BRIDGES[name], "run", lambda **options: dict(
        model="different", stop_reason="end_turn", text="{}"))
    profile = BridgeProfile(name, "requested", files, authorized=True, subscription_confirmed=True)
    row, = list(trial(tmp_path, profile))
    assert not row["controls"] and not row["receipts"] and row["calls"] == 1
    with pytest.raises(ValueError):
        profile.ensure_available()

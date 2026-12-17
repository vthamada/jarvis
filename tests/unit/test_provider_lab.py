import pytest

from apps.jarvis_console import provider_lab as lab

ALL = dict.fromkeys(lab.MODELS, True)


def test_never_resolve_ambiguous_tool_argument():
    from apps.jarvis_console.bridge_profile import _unique

    with pytest.raises(ValueError, match="duplicate_field"):
        _unique([("resource_id", "documentation"), ("resource_id", "other")])


def test_route_by_policy_not_by_account_presence():
    assert lab.choose(ALL, ()) is None
    assert lab.choose(ALL, ["codex"]) is None
    assert lab.choose(ALL, ALL, subscriptions=True) == "qwen"
    assert lab.choose(ALL, ALL, subscriptions=True, capability="acp") == "antigravity"
    assert lab.choose(ALL, ALL, subscriptions=True, capability="native") == "codex"
    assert lab.choose(ALL, ["claude"], subscriptions=True) == "claude"
    assert lab.choose({}, ALL, subscriptions=True) is None
    assert lab.choose(ALL, ALL, subscriptions=True, capability="publish") is None


def test_no_grant_by_selection_or_wrong_provider(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "inventory", lambda: ALL)
    monkeypatch.setattr(lab, "create_profile", lambda *args: pytest.fail("unexpected call"))
    dest = tmp_path / "out"
    args = ["--allow", "qwen", "--allow", "codex", "--subscription", "--output", str(dest)]
    assert lab.main(args) == 0
    with pytest.raises(SystemExit):
        lab.main([*args, "--confirm", "codex"])
    with pytest.raises(SystemExit):
        lab.main(["--allow", "claude", "--confirm", "claude", "--output", str(dest)])
    assert not dest.exists()


def test_failed_launch_does_not_change_account_or_overwrite(tmp_path, monkeypatch):
    calls = []

    def fail(name, *args):
        calls.append(name)
        raise ValueError

    monkeypatch.setattr(lab, "inventory", lambda: ALL)
    monkeypatch.setattr(lab, "create_profile", fail)
    args = ["--allow", "claude", "--allow", "codex", "--subscription", "--confirm", "codex",
            "--profile", "placeholder", "--output", str(tmp_path / "new")]
    assert lab.main(args) == lab.main(args) == 1
    assert calls == ["codex"]


@pytest.mark.parametrize("name", ["antigravity", "claude"])
def test_ephemeral_check_is_explicit_and_separate(monkeypatch, name):
    calls = []
    monkeypatch.setattr(lab, "inventory", lambda: ALL)
    monkeypatch.setattr(lab, "_check_session",
                        lambda provider, inventory: calls.append(provider) or 0)
    monkeypatch.setattr(lab, "create_profile", lambda *args: pytest.fail("unexpected inference"))
    args = ["--check-session", name, "--allow", name]
    for extra in [[], ["--subscription", "--confirm", name], ["--subscription", "--allow", "codex"],
                  ["--subscription", "--panel", "out.html"]]:
        with pytest.raises(SystemExit):
            lab.main([*args, *extra])
    assert not calls
    assert lab.main([*args, "--subscription"]) == 0
    assert calls == [name]


def test_panel_no_raw_text_or_overwrite(tmp_path, monkeypatch):
    import json

    monkeypatch.setattr(lab, "inventory", lambda: ALL)
    path, output = tmp_path / "summary.jsonl", tmp_path / "panel.html"
    row = dict(case="hello", provider="demo", model="test", mode="injected_transport",
               adaptive=True, controls=False, status="failed", elapsed_ms=3, calls=1,
               receipts=0, artifact="a" * 64, fields=["PRIVATE<script>"])
    path.write_text(json.dumps(row), encoding="ascii")
    args = ["--panel", str(output), "--result", str(path)]
    assert lab.main(args) == 0
    html = output.read_text(encoding="utf-8")
    assert "PRIVATE" not in html and "Simulado" in html and "0/4" in html
    with pytest.raises(SystemExit):
        lab.main(args)
    with pytest.raises(SystemExit):
        lab.main([*args, "--confirm", "qwen"])
    path.write_text(json.dumps({**row, "model": "<script>"}), encoding="ascii")
    with pytest.raises(SystemExit):
        lab.main(["--panel", str(tmp_path / "new.html"), "--result", str(path)])

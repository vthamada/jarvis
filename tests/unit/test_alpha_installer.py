"""Private Alpha: activation only after checking the installed copy."""
import json

import pytest

from tools.private_alpha import build, manage


def bundle(root, name):
    root.mkdir()
    (root / "entry.py").write_text(name)
    manifest = {"system": "windows-x64" if manage.WINDOWS else "linux",
                "files": manage.inventory(root)}
    (root / manage.MANIFEST).write_text(json.dumps(manifest))
    return manage.verify(root)


def test_reinstall_restore_and_migrate_no_data(tmp_path, monkeypatch):
    base = tmp_path / "alpha"
    source = tmp_path / "original"
    update = tmp_path / "candidate"
    first = bundle(source, "first")
    second = bundle(update, "second")
    checks = []

    def probe(path, check):
        assert check and path.parent == base
        checks.append(manage.verify(path))

    monkeypatch.setattr(manage, "execute", probe)
    manage.install(source, base)
    manage.install(update, base)
    manage.install(update, base)
    assert manage.active(base) == (second, first)
    manage.install(update, base, rollback=True)
    assert checks == [first, second, second, first]
    assert manage.active(base) == (first, second)


@pytest.mark.parametrize("case", ["extra", "edit", "remove", "bad_smoke", "locked", "foreign"])
def test_preserve_active_if_install_fails(tmp_path, monkeypatch, case):
    source, base = tmp_path / "src", tmp_path / "app"
    key = bundle(source, "good")
    monkeypatch.setattr(manage, "execute", lambda *a, **kw: None)
    current = manage.install(source, base)
    update = tmp_path / "new"
    bundle(update, "update")
    if case == "extra":
        (update / "other").touch()
    if case == "edit":
        (update / "entry.py").write_text("unexpected")
    if case == "remove":
        (update / "entry.py").unlink()
    if case == "bad_smoke":
        def fail(*a, **kw):
            raise ValueError
        monkeypatch.setattr(manage, "execute", fail)
    if case == "locked":
        (base / ".install-lock").mkdir()
    if case == "foreign":
        current.write_text("preserve this")
    before = current.read_bytes()
    with pytest.raises((ValueError, OSError, IndexError)):
        manage.install(update, base)
    assert current.read_bytes() == before
    assert manage.verify(base / key, key) == key


def test_inventory_offline_identical_and_local_only(tmp_path):
    assert build.build(tmp_path / "one.zip") == build.build(tmp_path / "two.zip")
    with build.zipfile.ZipFile(tmp_path / "one.zip") as z:
        names = z.namelist()
        assert "JARVIS-Alpha/app/apps/jarvis_web/live-index.html" in names
        assert "JARVIS-Alpha/app/apps/jarvis_web/live-browser-missions.mjs" in names
        assert not any(name.endswith(("/browser_delegation.py", "/browser_missions.py",
                                      "/browser_mission.py", "/browser_broker.py"))
                       for name in names)
        assert not any(name.endswith((".db", ".sqlite", ".wav", ".pyc", ".jsonl", ".env"))
                       or "codex_native_app_server_transport" in name for name in names)


def test_unknown_python_never_packaged(tmp_path):
    runtime = tmp_path / "wrong.zip"
    runtime.write_bytes(b"not the pinned runtime")
    with pytest.raises(ValueError, match="unexpected Python"):
        build.build(tmp_path / "package.zip", runtime)
    assert not (tmp_path / "package.zip").exists()

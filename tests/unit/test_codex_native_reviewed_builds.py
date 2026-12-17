"""Offline admission for explicitly reviewed native builds; no installed CLI IO.

The expected digests come from independent local protocol review receipts. Only
synthetic profile/catalog/executable bytes are opened, and no process is started.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import inference_service.codex_native_app_server_transport as MODULE
import pytest

LEGACY = "3097c909fb6d5cd63510d44aceb1d42df9f6e85722a3e447e477def1ecf60e16"
PREVIOUS_NATIVE = "925c7d0665ffa49b0dcf748e034a805a04da984164ac92301432073b47789b99"
NOVEMBER_5_NATIVE = "4c771af345a7f0c02aca6294008ee0f74078481020f6113641833005b5049305"
CURRENT_NATIVE = "4b3286e35d7fe866c6b0eb3f07d7a4cdb5e96489576170dfd6b3a15aa1c67382"
NOVEMBER_16_NATIVE = "094d4db493de22025712cc5963854e7654b7c97f4cee795e3e986270a0f4f6b4"
DECEMBER_12_NATIVE = "c30054e1e11e6362f1f4f30ae50b0100cfc37fc5c5ff47a81ba541532fbbd8ef"
DECEMBER_13_NATIVE = "1b282960b16ec4295ca060ea1dd3f7db6825f6d4c5f030c8e63fb78ab717c418"
DECEMBER_16_NATIVE = "99abe8e68b162c0fea1b4ebd536bd71d15bfb573f5fd884bc1782c8b2cbc1a44"
CATALOG = "3ec9eea4a4401a40887243c732dd70a5184a546d315d89ca8010206666c7afee"


def test_reviewed_native_builds_are_explicit_without_changing_legacy_or_catalog_pins():
    assert MODULE.CLI_SHA256 == LEGACY
    assert MODULE.REVIEWED_CATALOG_SHA256 == CATALOG
    assert MODULE._REVIEWED_NATIVE_PATCH_SHA256 == {
        PREVIOUS_NATIVE, NOVEMBER_5_NATIVE, CURRENT_NATIVE, NOVEMBER_16_NATIVE,
        DECEMBER_12_NATIVE, DECEMBER_13_NATIVE, DECEMBER_16_NATIVE,
    }


@pytest.mark.parametrize(
    ("digest", "admitted"),
    [
        (LEGACY, True),
        (PREVIOUS_NATIVE, True),
        (NOVEMBER_5_NATIVE, True),
        (CURRENT_NATIVE, True),
        (NOVEMBER_16_NATIVE, True),
        (DECEMBER_12_NATIVE, True),
        (DECEMBER_13_NATIVE, True),
        (DECEMBER_16_NATIVE, True),
        (DECEMBER_16_NATIVE[:-1] + "5", False),
        (DECEMBER_13_NATIVE[:-1] + "1", False),
        (DECEMBER_12_NATIVE[:-1] + "0", False),
        (NOVEMBER_16_NATIVE[:-1] + "6", False),
        (CURRENT_NATIVE[:-1] + "6", False),
        ("0" * 64, False),
    ],
    ids=["legacy", "previous-native", "november-5-native", "reviewed-current",
         "november-16-native", "december-12-native", "december-13-native",
         "december-16-native", "modified-december-16-native",
         "modified-december-13-native", "modified-december-12-native",
         "modified-november-16-native",
         "modified-current", "unreviewed"],
)
def test_reviewed_build_admission_is_exact_before_any_process_or_credentials(
    tmp_path, monkeypatch, digest, admitted
):
    profile, runtime = tmp_path / "empty-synthetic-profile", tmp_path / "runtime"
    profile.mkdir()
    runtime.mkdir()
    marker = profile / ".jarvis-native-profile.json"
    marker.write_text(json.dumps({
        "schema_version": "jarvis-codex-native-profile-v1",
        "profile_id": "native-0123456789abcdef0123456789abcdef",
        "auth_mode": "chatgpt_native",
    }), encoding="utf-8")
    catalog, executable = tmp_path / "catalog.json", tmp_path / "synthetic-cli.exe"
    catalog.write_bytes(b'{"models":[]}')
    executable_bytes = b"synthetic CLI bytes; installed executable is never opened"
    executable.write_bytes(executable_bytes)
    original_sha256, original_open = hashlib.sha256, Path.open

    class ReviewedDigest:
        def hexdigest(self):
            return digest

    def hash_boundary(body):
        return ReviewedDigest() if body == executable_bytes else original_sha256(body)

    def forbid_process(*_args, **_kwargs):
        pytest.fail("pin validation must not launch a subprocess")

    def local_open(path, *args, **kwargs):
        if path == profile / "auth.json":
            pytest.fail("pin validation must not read credentials")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(MODULE, "_PROFILE", profile)
    monkeypatch.setattr(MODULE, "REVIEWED_CATALOG_SHA256",
                        original_sha256(catalog.read_bytes()).hexdigest())
    monkeypatch.setattr(MODULE.hashlib, "sha256", hash_boundary)
    monkeypatch.setattr(MODULE.subprocess, "Popen", forbid_process)
    monkeypatch.setattr(Path, "open", local_open)
    session = MODULE.NativeSession(executable, profile, runtime, catalog, authorized=True)
    if admitted:
        actual_parent, actual_catalog = session._validate_profile()
        assert actual_parent == runtime.resolve(strict=True)
        assert actual_catalog == catalog.read_bytes()
    else:
        with pytest.raises(MODULE.CodexAppServerTransportError) as error:
            session._validate_profile()
        assert error.value.code == "codex_unsupported_version"
    assert session.snapshot()["native_turns_started"] == 0
    assert list(runtime.iterdir()) == []
    assert sorted(path.name for path in profile.iterdir()) == [marker.name]

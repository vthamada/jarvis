"""Host-owned batch-local conditioning reuse; no SDK/model process is executed."""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from apps.jarvis_api import voice_profile
from apps.jarvis_console import persistent_tts
from apps.jarvis_voice_lab import lab_batch
from apps.jarvis_voice_lab.batch_audio import segment_text
from tests.unit import test_persistent_tts as baseline

# Reuse the existing real SQLite/Core fixtures, not a second voice/Core harness.
config = baseline.config
turn = baseline.turn


def document(config, *, include=True, value=False):
    tts = {
        "engine": config.engine, "reference_path": str(config.reference_path),
        "model_dir": str(config.model_dir),
        "python_executable": str(config.python_executable),
        "reference_duration_seconds": config.reference_duration_seconds,
    }
    if include:
        tts["reuse_voice_prompt"] = value
    return {"schema_version": "jarvis-local-voice-profile-v1", "asr": None, "tts": tts}


def write_profile(config, value):
    path = config.workspace_root.parent / "host-voice.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def result_for(config, text, *, mode):
    run_id = "prompt-reuse-fixture"
    directory = config.workspace_root.parent / f"jarvis-voice-lab-{run_id}-owned"
    directory.mkdir()
    output = directory / "sample.wav"
    baseline.wav(output, seconds=0.1)
    chunks = segment_text(text)
    return lab_batch.BatchLabResult(
        status="completed",
        reason="fixture_only" if mode == "fixture" else "local_sample_generated",
        run_id=run_id, engine=config.engine, evidence_mode=mode,
        output_path=str(output), sample_rate=16000, duration_seconds=0.1,
        output_digest=hashlib.sha256(output.read_bytes()).hexdigest(),
        voice_profile=config.voice_profile,
        reference_transcript_reviewed=config.transcript_confirmed
        if config.voice_profile in {"qwen_icl", "qwen_icl_draft"} else None,
        part_count=len(chunks), completed_parts=len(chunks),
        text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        part_text_sha256=tuple(hashlib.sha256(part.encode("utf-8")).hexdigest()
                               for part in chunks),
    )


def test_reuse_is_off_by_default(config):
    assert config.reuse_voice_prompt is False
    persistent_tts.validate_local_tts_config(config)


@pytest.mark.parametrize("value", [None, 0, 1, "true", [], {}], ids=[
    "none", "zero", "one", "text", "list", "mapping",
])
def test_reuse_requires_exact_bool_before_filesystem(config, monkeypatch, value):
    monkeypatch.setattr(persistent_tts, "_plain_path",
                        lambda *_args, **_kwargs: pytest.fail("Filesystem access"))
    with pytest.raises(ValueError, match="^local_tts_config_refused$"):
        persistent_tts.validate_local_tts_config(
            replace(config, batch_mode=True, reuse_voice_prompt=value))


@pytest.mark.parametrize("engine,batch", [
    ("qwen3_tts", False), ("chatterbox_pt_br", True), ("chatterbox_pt_br", False),
])
def test_reuse_true_requires_qwen_batch(config, engine, batch):
    with pytest.raises(ValueError, match="^local_tts_config_refused$"):
        persistent_tts.validate_local_tts_config(
            replace(config, engine=engine, batch_mode=batch, reuse_voice_prompt=True))


@pytest.mark.parametrize("engine", ["qwen3_tts", "chatterbox_pt_br"])
@pytest.mark.parametrize("batch", [False, True])
def test_false_preserves_existing_modes(config, engine, batch):
    persistent_tts.validate_local_tts_config(
        replace(config, engine=engine, batch_mode=batch, reuse_voice_prompt=False))


@pytest.mark.parametrize("include,value", [(False, False), (True, False), (True, True)])
def test_host_profile_opt_in_has_no_model_or_process_io(config, monkeypatch, include, value):
    path = write_profile(config, document(config, include=include, value=value))
    monkeypatch.setattr(subprocess, "Popen",
                        lambda *_args, **_kwargs: pytest.fail("Model/process started"))
    loaded = voice_profile.load_voice_profile(path, config.workspace_root)
    assert loaded.tts.reuse_voice_prompt is value
    assert loaded.tts.batch_mode is True
    assert loaded.tts.reference_path == config.reference_path


@pytest.mark.parametrize("value", [None, 0, 1, "true", [], {}])
def test_host_profile_rejects_nonbool(config, value):
    path = write_profile(config, document(config, value=value))
    with pytest.raises(ValueError, match="^invalid_voice_profile$"):
        voice_profile.load_voice_profile(path, config.workspace_root)


def test_host_profile_rejects_chatterbox_reuse(config):
    selected = replace(config, engine="chatterbox_pt_br")
    path = write_profile(config, document(selected, value=True))
    with pytest.raises(ValueError, match="^invalid_voice_profile$"):
        voice_profile.load_voice_profile(path, config.workspace_root)


@pytest.mark.parametrize("reuse", [False, True])
def test_web_synthesis_forwards_opt_in_and_exact_segment_bindings(config, monkeypatch, reuse):
    selected = replace(config, batch_mode=True, reuse_voice_prompt=reuse)
    text = "  Fala exata com café e e\u0301.\r\n" * 40
    expected = result_for(selected, text, mode="model_real")
    seen = []

    def cancelled():
        return False

    def runner(**kwargs):
        # The SDK boundary is synthetic. Existing artifact validation remains real.
        seen.append(kwargs)
        assert kwargs["text"] == text
        assert kwargs["cancelled"] is cancelled
        assert kwargs["reference_path"] == selected.reference_path
        assert kwargs.get("reuse_voice_prompt", False) is reuse
        assert ("reuse_voice_prompt" in kwargs) is reuse
        return expected

    monkeypatch.setattr(lab_batch, "run_voice_lab_batch", runner)
    raw = voice_profile.synthesize_bytes(selected, text, cancelled)
    assert raw == Path(expected.output_path).read_bytes()
    assert len(seen) == 1 and expected.part_count >= 2
    assert "".join(segment_text(text)) == text
    assert expected.text_sha256 == hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_web_opt_in_keeps_manifest_rejection(config, monkeypatch):
    selected = replace(config, batch_mode=True, reuse_voice_prompt=True)
    text = "  Final exata.\r\n" * 45
    expected = result_for(selected, text, mode="model_real")
    bad = replace(expected, part_text_sha256=("0" * 64,) * expected.part_count)
    monkeypatch.setattr(lab_batch, "run_voice_lab_batch", lambda **_kwargs: bad)
    with pytest.raises(ValueError, match="^voice_unavailable$"):
        voice_profile.synthesize_bytes(selected, text, lambda: False)


@pytest.mark.parametrize("reuse", [False, True])
def test_persistent_core_final_forwards_only_opt_in_without_second_core_turn(
    config, turn, reuse,
):
    selected = replace(config, batch_mode=True, reuse_voice_prompt=reuse)
    port, request, final = turn
    expected = result_for(selected, final.text, mode="fixture")
    seen = []

    def runner(**kwargs):
        seen.append(kwargs)
        assert kwargs["text"] == final.text
        assert kwargs["evidence_mode"] == "fixture"
        assert kwargs.get("reuse_voice_prompt", False) is reuse
        assert ("reuse_voice_prompt" in kwargs) is reuse
        return expected

    result = persistent_tts.speak_persisted_final(
        config=selected, port=port, request=request, final=final, lab_runner=runner)
    assert result.status == "completed" and result.output_path == expected.output_path
    assert result.audit_event_recorded and len(seen) == 1
    assert port.response.response_text == final.text
    assert "reuse_voice_prompt" not in result.metadata()
    repeated = persistent_tts.speak_persisted_final(
        config=selected, port=port, request=request, final=final, lab_runner=runner)
    assert repeated.reason == "final_tts_already_attempted" and len(seen) == 1


def test_canonical_final_cannot_be_replaced_by_reuse_flag(config, turn):
    selected = replace(config, batch_mode=True, reuse_voice_prompt=True)
    port, request, final = turn
    result = persistent_tts.speak_persisted_final(
        config=selected, port=port, request=request,
        final=replace(final, text="Unbound replacement"),
        lab_runner=lambda **_kwargs: pytest.fail("Unbound final reached runner"),
    )
    assert result.reason == "core_final_binding_refused"

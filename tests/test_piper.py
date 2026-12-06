"""Piper TTS tests: discovery, model listing, language inference, fallback."""
from __future__ import annotations

import json

import pytest

from app.voice_engine import piper, tts


def _make_model(directory, stem: str, voice: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    onnx = directory / f"{stem}.onnx"
    onnx.write_bytes(b"0" * 1024)
    (directory / f"{stem}.onnx.json").write_text(
        json.dumps({"espeak": {"voice": voice}, "language": {"name": "test"}}),
        encoding="utf-8",
    )


def test_status_reports_missing_binary_and_reason(monkeypatch):
    monkeypatch.setattr(piper, "find_piper", lambda: None)
    report = piper.status()
    assert report["installed"] is False
    assert "Piper is not installed" in report["error"]


def test_models_are_discovered_with_language(monkeypatch, tmp_path):
    models = tmp_path / "models"
    _make_model(models, "en_US-lessac-medium", "en-us")
    _make_model(models, "hi_IN-pratham-medium", "hi")
    monkeypatch.setenv("DOCUFLOW_PIPER_MODELS", str(models))

    found = piper.list_models()
    assert len(found) == 2
    languages = {model["language"] for model in found}
    assert languages == {"en", "hi"}
    assert all(model["has_config"] for model in found)

    hindi = piper.voices_for("hi")
    assert len(hindi) == 1
    assert hindi[0]["id"] == "hi_IN-pratham-medium"


def test_unknown_model_is_not_invented(monkeypatch, tmp_path):
    monkeypatch.setenv("DOCUFLOW_PIPER_MODELS", str(tmp_path / "empty"))
    assert piper.list_models() == []
    assert piper.resolve_model("en_US-does-not-exist") is None
    assert piper.voices_for("en") == []


def test_synthesize_refuses_without_binary(monkeypatch, tmp_path):
    monkeypatch.setattr(piper, "find_piper", lambda: None)
    with pytest.raises(RuntimeError, match="not installed"):
        piper.synthesize("hello", "en_US-lessac-medium", tmp_path / "out.wav")


def test_tts_falls_back_to_edge_when_piper_has_no_models(monkeypatch, tmp_path):
    from app.core import db

    previous = db.get_setting("tts_provider", "edge")
    db.set_setting("tts_provider", "piper")
    monkeypatch.setenv("DOCUFLOW_PIPER_MODELS", str(tmp_path / "none"))
    monkeypatch.setattr(piper, "find_piper", lambda: None)
    try:
        status = tts.provider_status()
        assert status["provider"] == "piper"
        assert status["available"] is False
        assert status["piper"]["installed"] is False

        # A configured-but-empty Piper must not offer voices it cannot produce.
        voices = tts.available_voices("en")
        assert voices and all(voice["id"].startswith("en-") for voice in voices)
    finally:
        db.set_setting("tts_provider", previous)

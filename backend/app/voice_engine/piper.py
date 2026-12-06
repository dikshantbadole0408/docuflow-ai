"""Piper TTS provider (fully offline neural voices).

Piper is a standalone binary plus one ``.onnx`` voice model per language. This
module never downloads anything: it reports which models the user already has,
and refuses to invent a voice that is not on disk.

Expected layout (default, override with DOCUFLOW_PIPER_MODELS):

    storage/models/piper/en_US-lessac-medium.onnx
    storage/models/piper/en_US-lessac-medium.onnx.json
    storage/models/piper/hi_IN-pratham-medium.onnx
    storage/models/piper/hi_IN-pratham-medium.onnx.json

Binary discovery: PIPER_PATH env var, then PATH, then common Windows folders.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ..core.config import STORAGE_DIR
from ..core.logging import get_logger

log = get_logger(__name__)

_WINDOWS_HINTS = (
    r"D:\piper\piper.exe",
    r"C:\piper\piper.exe",
    r"D:\DocuFlowAI\tools\piper\piper.exe",
    r"C:\Program Files\piper\piper.exe",
)


def find_piper() -> str | None:
    explicit = os.getenv("PIPER_PATH") or os.getenv("DOCUFLOW_PIPER_PATH")
    if explicit and Path(explicit).exists():
        return str(Path(explicit))
    found = shutil.which("piper") or shutil.which("piper.exe")
    if found:
        return found
    for hint in _WINDOWS_HINTS:
        if Path(hint).exists():
            return hint
    return None


def models_dir() -> Path:
    raw = os.getenv("DOCUFLOW_PIPER_MODELS")
    return Path(raw).expanduser().resolve() if raw else (STORAGE_DIR / "models" / "piper")


def _language_from_config(onnx: Path) -> str | None:
    cfg_path = onnx.with_suffix(onnx.suffix + ".json")
    if not cfg_path.exists():
        return None
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    candidates: list[str] = []
    espeak = data.get("espeak") or {}
    if isinstance(espeak, dict) and espeak.get("voice"):
        candidates.append(str(espeak["voice"]))
    language = data.get("language") or {}
    if isinstance(language, dict):
        candidates.extend(str(v) for v in language.values() if v)
    joined = " ".join(candidates).lower()
    if joined.startswith("hi") or "hindi" in joined:
        return "hi"
    if joined.startswith("en") or "english" in joined:
        return "en"
    return None


def _language_from_name(stem: str) -> str | None:
    name = stem.lower()
    if name.startswith("hi") or "hindi" in name or "_in-" in name:
        return "hi"
    if name.startswith("en") or "english" in name:
        return "en"
    return None


def list_models() -> list[dict[str, Any]]:
    directory = models_dir()
    if not directory.exists():
        return []
    models: list[dict[str, Any]] = []
    for onnx in sorted(directory.glob("*.onnx")):
        language = _language_from_config(onnx) or _language_from_name(onnx.stem)
        has_config = onnx.with_suffix(onnx.suffix + ".json").exists()
        models.append({
            "id": onnx.stem,
            "label": onnx.stem.replace("_", " ").replace("-", " "),
            "path": str(onnx),
            "language": language or "unknown",
            "has_config": has_config,
            "size_mb": round(onnx.stat().st_size / (1024 * 1024), 1),
        })
    return models


def voices_for(language: str) -> list[dict[str, str]]:
    rows = []
    for model in list_models():
        if model["language"] != language:
            continue
        rows.append({
            "id": model["id"],
            "label": f"{model['label']} (Piper, offline)",
            "style": "Deep documentary",
        })
    return rows


def resolve_model(voice_id: str) -> Path | None:
    if not voice_id:
        return None
    direct = Path(voice_id)
    if direct.suffix == ".onnx" and direct.exists():
        return direct
    for model in list_models():
        if model["id"] == voice_id:
            return Path(model["path"])
    return None


def status() -> dict[str, Any]:
    binary = find_piper()
    models = list_models()
    directory = models_dir()
    if not binary:
        return {
            "installed": False,
            "path": None,
            "version": None,
            "models": models,
            "models_dir": str(directory),
            "languages": sorted({m["language"] for m in models if m["language"] != "unknown"}),
            "error": "Piper is not installed. Download the piper binary, put it on PATH or set "
                     "PIPER_PATH, then add .onnx voice models.",
        }
    version = None
    try:
        result = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=20)
        version = ((result.stdout or "") + (result.stderr or "")).strip().splitlines()
        version = version[0] if version else None
    except Exception as exc:  # noqa: BLE001 - status must not raise
        return {
            "installed": True,
            "path": binary,
            "version": None,
            "models": models,
            "models_dir": str(directory),
            "languages": [],
            "error": f"Piper was found but could not be started: {exc}",
        }
    return {
        "installed": True,
        "path": binary,
        "version": version,
        "models": models,
        "models_dir": str(directory),
        "languages": sorted({m["language"] for m in models if m["language"] != "unknown"}),
        "error": None if models else f"No Piper voice models found in {directory}",
    }


def synthesize(text: str, voice_id: str, out_path: Path,
               length_scale: float | None = None) -> Path:
    binary = find_piper()
    if not binary:
        raise RuntimeError("Piper is not installed")
    model = resolve_model(voice_id)
    if model is None:
        raise RuntimeError(f"Piper model '{voice_id}' was not found in {models_dir()}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    command = [binary, "--model", str(model), "--output_file", str(out_path)]
    if length_scale and abs(length_scale - 1.0) > 0.001:
        command += ["--length_scale", f"{length_scale:.3f}"]
    result = subprocess.run(
        command, input=text, capture_output=True, text=True, timeout=600,
    )
    if result.returncode != 0 or not out_path.exists() or out_path.stat().st_size < 1000:
        tail = (result.stderr or result.stdout or "")[-400:].strip()
        raise RuntimeError(f"Piper synthesis failed: {tail or 'no output'}")
    return out_path

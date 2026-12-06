"""Final MP4 validation.

A render is only reported as successful when the produced file passes these
checks. Nothing here trusts the renderer's own bookkeeping: every value comes
from ffprobe / ffmpeg on the finished file.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from ..core.config import FFPROBE_BIN, require_ffmpeg
from ..core.logging import get_logger
from . import ffmpeg_utils

log = get_logger(__name__)

MEAN_VOLUME_RE = re.compile(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB")
MAX_VOLUME_RE = re.compile(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB")


class ValidationError(RuntimeError):
    def __init__(self, message: str, report: dict[str, Any] | None = None):
        super().__init__(message)
        self.report = report or {}


def measure_volume(path: Path) -> dict[str, float]:
    ffmpeg, _ = require_ffmpeg()
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostdin", "-i", str(path), "-map", "0:a:0",
         "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True, timeout=600,
    )
    stderr = result.stderr or ""
    mean = MEAN_VOLUME_RE.search(stderr)
    peak = MAX_VOLUME_RE.search(stderr)
    return {
        "mean_db": float(mean.group(1)) if mean else -99.0,
        "max_db": float(peak.group(1)) if peak else -99.0,
    }


def validate_mp4(path: str | Path, expected_seconds: float | None = None,
                 expected_size: tuple[int, int] | None = None,
                 check_audio_levels: bool = True) -> dict[str, Any]:
    """Return a report with one entry per check plus an overall `ok` flag."""
    target = Path(path)
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str, hard: bool = True) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail, "hard": hard})

    if not target.exists():
        add("file_exists", False, "Output file is missing")
        return {"ok": False, "checks": checks, "duration": 0.0, "width": 0, "height": 0}
    add("file_exists", True, f"{target.name} ({target.stat().st_size / 1048576:.1f} MB)")

    size_bytes = target.stat().st_size
    add("file_size", size_bytes > 10_000, f"{size_bytes} bytes")

    try:
        info = ffmpeg_utils.probe(target)
    except Exception as exc:  # noqa: BLE001
        add("probe", False, f"ffprobe could not read the file: {exc}")
        return {"ok": False, "checks": checks, "duration": 0.0, "width": 0, "height": 0}
    add("probe", True, "ffprobe read the container")

    streams = info.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)

    add("video_stream", bool(video), (video or {}).get("codec_name", "missing"))
    add("audio_stream", bool(audio), (audio or {}).get("codec_name", "missing"))

    duration = float((info.get("format") or {}).get("duration") or 0.0)
    add("duration", duration > 0.5, f"{duration:.2f}s")

    width = int((video or {}).get("width") or 0)
    height = int((video or {}).get("height") or 0)
    add("resolution", width > 0 and height > 0, f"{width}x{height}")
    if expected_size:
        add(
            "resolution_matches",
            (width, height) == tuple(expected_size),
            f"expected {expected_size[0]}x{expected_size[1]}, got {width}x{height}",
        )

    codec = (video or {}).get("codec_name")
    add("video_codec", codec in ("h264", "hevc", "vp9"), str(codec))

    if expected_seconds and expected_seconds > 0:
        delta = abs(duration - expected_seconds)
        add(
            "duration_matches_plan",
            delta <= max(2.0, expected_seconds * 0.03),
            f"planned {expected_seconds:.1f}s, got {duration:.1f}s (Δ{delta:.1f}s)",
        )

    if audio and check_audio_levels:
        try:
            levels = measure_volume(target)
            add(
                "audio_not_silent",
                levels["mean_db"] > -55.0,
                f"mean {levels['mean_db']:.1f} dB, peak {levels['max_db']:.1f} dB",
            )
            add(
                "audio_not_clipping",
                levels["max_db"] < -0.2,
                f"peak {levels['max_db']:.1f} dB",
                hard=False,
            )
        except Exception as exc:  # noqa: BLE001
            add("audio_not_silent", False, f"volume analysis failed: {exc}", hard=False)

    hard_failures = [c for c in checks if c["hard"] and not c["ok"]]
    report = {
        "ok": not hard_failures,
        "checks": checks,
        "duration": round(duration, 2),
        "width": width,
        "height": height,
        "size_bytes": size_bytes,
        "failures": [c["name"] for c in hard_failures],
        "warnings": [c["name"] for c in checks if not c["hard"] and not c["ok"]],
    }
    return report


def assert_valid(report: dict[str, Any]) -> None:
    if not report.get("ok"):
        failed = ", ".join(report.get("failures") or ["unknown"])
        raise ValidationError(
            f"The rendered file failed validation: {failed}.", report
        )

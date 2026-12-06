"""Thin, well-tested wrappers around ffmpeg / ffprobe."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any, Callable, Sequence

from ..core.config import require_ffmpeg
from ..core.logging import get_logger

log = get_logger(__name__)

TIME_RE = re.compile(r"out_time_ms=(\d+)")


class FFmpegError(RuntimeError):
    def __init__(self, message: str, stderr: str = ""):
        super().__init__(message)
        self.stderr = stderr


def run_ffmpeg(args: Sequence[str], timeout: int = 900,
               on_progress: Callable[[float], None] | None = None,
               total_seconds: float | None = None) -> str:
    """Run ffmpeg with -progress parsing.

    Returns the last ~200 lines of stderr for diagnostics. Raises FFmpegError.
    """
    ffmpeg, _ = require_ffmpeg()
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-y", *args]
    log.debug("ffmpeg %s", " ".join(cmd))
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
    )
    tail: list[str] = []
    assert proc.stdout is not None
    try:
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                tail.append(line)
                if len(tail) > 200:
                    tail.pop(0)
            if on_progress and total_seconds:
                match = TIME_RE.search(line)
                if match:
                    seconds = int(match.group(1)) / 1_000_000
                    pct = max(0.0, min(1.0, seconds / max(total_seconds, 0.1)))
                    on_progress(pct)
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise FFmpegError("FFmpeg timed out", "\n".join(tail[-20:])) from None
    if proc.returncode != 0:
        stderr = "\n".join(tail[-30:])
        last = next((line for line in reversed(tail) if line.strip()), "").strip()
        raise FFmpegError(f"FFmpeg failed: {last[:400]}", stderr)
    return "\n".join(tail)


def probe(path: str | Path) -> dict[str, Any]:
    _, ffprobe = require_ffmpeg()
    cmd = [
        ffprobe, "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise FFmpegError(f"Cannot probe {path}", result.stderr[-500:])
    return json.loads(result.stdout or "{}")


def probe_duration(path: str | Path) -> float:
    try:
        info = probe(path)
        duration = info.get("format", {}).get("duration")
        if duration is None:
            for stream in info.get("streams", []):
                if stream.get("duration"):
                    return float(stream["duration"])
            return 0.0
        return float(duration)
    except Exception as exc:  # noqa: BLE001
        log.warning("probe_duration failed for %s: %s", path, exc)
        return 0.0


def video_size(path: str | Path) -> tuple[int, int]:
    try:
        info = probe(path)
        for stream in info.get("streams", []):
            if stream.get("codec_type") == "video":
                return int(stream.get("width") or 0), int(stream.get("height") or 0)
    except Exception:  # noqa: BLE001
        pass
    return (0, 0)


def has_audio(path: str | Path) -> bool:
    try:
        info = probe(path)
        return any(s.get("codec_type") == "audio" for s in info.get("streams", []))
    except Exception:  # noqa: BLE001
        return False


def escape_filter_path(path: str | Path) -> str:
    """Escape an absolute path for use inside an ffmpeg filter argument.

    FFmpeg's filter parser treats `:` as an option separator (Windows drive
    letters included) and needs `\\`, `'`, `[`, `]`, `,` escaped as well.
    """
    text = str(Path(path).resolve()).replace("\\", "/")
    for ch in (":", "'", "[", "]", ",", ";"):
        text = text.replace(ch, "\\" + ch)
    return text


def silence_wav(path: Path, seconds: float, sample_rate: int = 48000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg([
        "-f", "lavfi", "-i", f"anullsrc=r={sample_rate}:cl=mono",
        "-t", f"{max(0.1, seconds):.3f}", "-c:a", "pcm_s16le", str(path),
    ], timeout=120)
    return path


def make_wav(src: Path, dst: Path, sample_rate: int = 48000, loudnorm: bool = True) -> Path:
    """Convert any audio file to normalised mono WAV."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    args = ["-i", str(src), "-ac", "1", "-ar", str(sample_rate)]
    if loudnorm:
        args += ["-af", "loudnorm=I=-16:TP=-1.5:LRA=11"]
    args += ["-c:a", "pcm_s16le", str(dst)]
    run_ffmpeg(args, timeout=300)
    return dst

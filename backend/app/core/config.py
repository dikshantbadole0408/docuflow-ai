"""Central configuration for DocuFlow AI.

Everything path- or binary-related is resolved here so the rest of the code
never has to guess. Windows-friendly: FFmpeg is auto-detected from PATH, from
the usual install folders, or from an explicit environment variable.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

# backend/app/core/config.py -> backend/app/core -> backend/app -> backend -> <root>
BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


def _load_dotenv() -> None:
    """Load <root>/.env if python-dotenv is available (never fatal)."""
    try:
        from dotenv import load_dotenv
    except Exception:  # pragma: no cover
        return
    for candidate in (ROOT_DIR / ".env", ROOT_DIR / ".env.local"):
        if candidate.exists():
            load_dotenv(candidate, override=False)
            break


_load_dotenv()

APP_NAME = "DocuFlow AI"
APP_VERSION = "1.0.0"
ENV = os.getenv("DOCUFLOW_ENV", "development").lower()
IS_DEV = ENV in ("development", "dev", "local")


def _path_from_env(var: str, default: Path) -> Path:
    raw = os.getenv(var)
    return Path(raw).expanduser().resolve() if raw else default.resolve()


def _default_storage() -> Path:
    """Where generated media lives when nothing is configured.

    On Windows the D: drive is preferred so multi-GB renders and the scene
    cache do not fill the system drive. Every location stays overridable with
    DOCUFLOW_STORAGE_DIR.
    """
    if os.name == "nt":
        try:
            if Path("D:/").exists():
                return Path("D:/DocuFlowAI/storage")
        except OSError:  # removable drive that is not ready
            pass
    return ROOT_DIR / "storage"


STORAGE_DIR = _path_from_env("DOCUFLOW_STORAGE_DIR", _default_storage())
PROJECTS_DIR = STORAGE_DIR / "projects"
MEDIA_DIR = STORAGE_DIR / "media"
VOICE_DIR = STORAGE_DIR / "voiceovers"
EXPORTS_DIR = STORAGE_DIR / "exports"
THUMBNAILS_DIR = STORAGE_DIR / "thumbnails"
TEMP_DIR = STORAGE_DIR / "temp"
MUSIC_DIR = STORAGE_DIR / "music"
FONTS_DIR = STORAGE_DIR / "fonts"
LOGS_DIR = STORAGE_DIR / "logs"
UPLOADS_DIR = STORAGE_DIR / "uploads"

DB_PATH = _path_from_env("DOCUFLOW_DB_PATH", STORAGE_DIR / "docuflow.db")

ALL_DIRS = [
    STORAGE_DIR, PROJECTS_DIR, MEDIA_DIR, VOICE_DIR, EXPORTS_DIR,
    THUMBNAILS_DIR, TEMP_DIR, MUSIC_DIR, FONTS_DIR, LOGS_DIR, UPLOADS_DIR,
]


def ensure_dirs() -> None:
    for d in ALL_DIRS:
        d.mkdir(parents=True, exist_ok=True)


def project_dir(project_id: int) -> Path:
    d = PROJECTS_DIR / f"project_{project_id:04d}"
    for sub in ("images", "audio", "subtitles", "video", "music"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    return d


# --------------------------------------------------------------------------
# Binary discovery (FFmpeg / FFprobe)
# --------------------------------------------------------------------------
_WINDOWS_HINTS = (
    r"D:\ffmpeg\bin",
    r"C:\ffmpeg\bin",
    r"D:\DocuFlowAI\tools\ffmpeg\bin",
    r"C:\Program Files\ffmpeg\bin",
)


def find_binary(name: str, env_var: str) -> str | None:
    """Locate a binary. Order: explicit env var -> PATH -> known install dirs."""
    explicit = os.getenv(env_var)
    if explicit and Path(explicit).exists():
        return str(Path(explicit))

    found = shutil.which(name)
    if found:
        return found

    exe = f"{name}.exe" if os.name == "nt" else name
    hints = list(_WINDOWS_HINTS)
    local_tools = ROOT_DIR / "tools" / "ffmpeg" / "bin"
    hints.append(str(local_tools))
    exe_name = f"{name}.exe"
    for hint in hints:
        candidate = Path(hint) / exe_name
        if candidate.exists():
            return str(candidate)
    # last resort: a bundled copy next to the project
    for candidate in (ROOT_DIR / exe, ROOT_DIR / "bin" / exe, ROOT_DIR / "tools" / exe):
        if candidate.exists():
            return str(candidate)
    return None


FFMPEG_BIN = find_binary("ffmpeg", "FFMPEG_PATH")
FFPROBE_BIN = find_binary("ffprobe", "FFPROBE_PATH")


def require_ffmpeg() -> tuple[str, str]:
    if not FFMPEG_BIN or not FFPROBE_BIN:
        raise RuntimeError(
            "FFmpeg/FFprobe not found. Install FFmpeg and make sure both binaries "
            "are on PATH, or set FFMPEG_PATH and FFPROBE_PATH in your .env file. "
            "Windows: download the 'essentials' build from https://www.gyan.dev/ffmpeg/builds/ "
            "and extract it to D:\\ffmpeg, then add D:\\ffmpeg\\bin to PATH."
        )
    return FFMPEG_BIN, FFPROBE_BIN


# --------------------------------------------------------------------------
# Domain constants
# --------------------------------------------------------------------------
LANGUAGES = {"en": "English", "hi": "Hindi"}

LANGUAGE_ALIASES = {"english": "en", "hindi": "hi", "en": "en", "hi": "hi"}

# Words per minute used to budget script length (documentary pacing).
WORDS_PER_MINUTE = {"en": 142, "hi": 128}

CATEGORIES = [
    "Ancient History", "Indian History", "World History", "Science", "Technology",
    "Mystery", "Biography", "Crime History", "Geography", "Space", "Mythology",
    "Educational", "Custom",
]

NARRATION_STYLES = [
    "Deep documentary", "Natural conversational", "Educational",
    "Dramatic storytelling", "Historical narration",
]

RESOLUTIONS = {
    "480p": (854, 480),
    "720p": (1280, 720),
    "1080p": (1920, 1080),
}

# width x height for each supported aspect ratio at a given base resolution
ASPECTS = ("16:9", "9:16", "1:1")

TRANSITIONS = ("fade", "fadeblack", "dissolve", "smoothleft", "wipeleft", "slideup")

MUSIC_MOODS = ["dramatic", "historical", "mystery", "educational", "emotional", "ambient"]

PROJECT_STATUSES = [
    "draft", "researched", "scripted", "scenes_ready", "narrated",
    "visuals_ready", "subtitled", "rendering", "rendered", "published", "failed",
]

MAX_UPLOAD_MB = int(os.getenv("DOCUFLOW_MAX_UPLOAD_MB", "300"))

DEFAULT_SETTINGS = {
    "theme": "dark",
    "default_language": "en",
    "default_voice_en": "en-US-GuyNeural",
    "default_voice_hi": "hi-IN-MadhurNeural",
    "default_resolution": "720p",
    "default_aspect_ratio": "16:9",
    "default_narration_style": "Deep documentary",
    "tts_provider": os.getenv("DOCUFLOW_TTS_PROVIDER", "edge"),
    "music_volume": 0.10,
    "burn_subtitles": True,
    "add_intro_outro": True,
    "use_wikimedia": True,
    "wikipedia_enabled": True,
    "llm_provider": os.getenv("DOCUFLOW_LLM_PROVIDER", "none"),
    "llm_base_url": os.getenv("DOCUFLOW_LLM_BASE_URL", "http://127.0.0.1:11434/v1"),
    "llm_model": os.getenv("DOCUFLOW_LLM_MODEL", "llama3.2"),
    "temp_retention_hours": 48,
    "voice_speed": 0,
    "voice_volume": 0,
    "voice_speed_mode": "auto",
    "voice_max_speed": 1.20,
    "render_preset": "veryfast",
    "render_crf": 23,
    "render_fps": 24,
    "scene_effects": ["grain", "vignette"],
    "auto_graphics": True,
    "multi_shot": True,
    "use_openverse": True,
    "visual_effects_strength": "subtle",
    "subtitle_font_size": 44,
    "subtitle_highlight": False,
    "subtitle_position": "bottom",
}

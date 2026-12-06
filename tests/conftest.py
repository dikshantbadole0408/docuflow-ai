"""Shared fixtures.

The environment is redirected to a throw-away storage directory *before* the
application modules are imported, so tests never touch the real database,
narration files or renders.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TESTS_DIR.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

TMP_ROOT = Path(tempfile.mkdtemp(prefix="docuflow-tests-"))
os.environ["DOCUFLOW_STORAGE_DIR"] = str(TMP_ROOT / "storage")
os.environ["DOCUFLOW_DB_PATH"] = str(TMP_ROOT / "storage" / "docuflow.db")
os.environ.setdefault("DOCUFLOW_TTS_PROVIDER", "edge")
os.environ.setdefault("DOCUFLOW_LLM_PROVIDER", "none")

from app.core import db  # noqa: E402
from app.core.config import ensure_dirs  # noqa: E402

ensure_dirs()
db.init_db()


def pytest_sessionfinish(session, exitstatus):  # pragma: no cover - cleanup hook
    shutil.rmtree(TMP_ROOT, ignore_errors=True)


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def project(client):
    response = client.post(
        "/api/projects",
        json={
            "title": "Test Documentary",
            "topic": "The ancient city of Mohenjo Daro",
            "language": "en",
            "duration_minutes": 3,
            "category": "Ancient History",
            "narration_style": "Deep documentary",
            "resolution": "720p",
        },
    )
    assert response.status_code in (200, 201), response.text
    return response.json()


@pytest.fixture()
def make_scene(project):
    def factory(scene_no: int = 1, narration: str = "A short narration line for testing.",
                duration: float = 10.0, voice_duration: float | None = 8.0, **extra):
        payload = {
            "created_at": db.utcnow(),
            "updated_at": db.utcnow(),
            "project_id": project["id"],
            "scene_no": scene_no,
            "title": extra.pop("title", f"Scene {scene_no}"),
            "narration": narration,
            "duration_sec": duration,
            "voice_duration": voice_duration if voice_duration is not None else duration - 1,
        }
        payload.update(extra)
        columns = ", ".join(payload)
        placeholders = ", ".join("?" for _ in payload)
        scene_id = db.execute(
            f"INSERT INTO scenes ({columns}) VALUES ({placeholders})",
            tuple(payload.values()),
        )
        return db.query_one("SELECT * FROM scenes WHERE id = ?", (scene_id,))

    return factory


@pytest.fixture()
def audio_file(tmp_path):
    from app.video_engine import ffmpeg_utils

    path = tmp_path / "tone.wav"
    ffmpeg_utils.run_ffmpeg([
        "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=44100:duration=3",
        "-c:a", "pcm_s16le", str(path),
    ], timeout=60)
    return path


@pytest.fixture()
def image_file(tmp_path):
    from PIL import Image

    path = tmp_path / "still.jpg"
    Image.new("RGB", (1280, 720), (24, 32, 48)).save(path, quality=90)
    return path

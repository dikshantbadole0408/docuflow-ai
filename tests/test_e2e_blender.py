"""End-to-end pipeline test, including the Blender animation stage.

The previous version of this file called the `project` fixture as a function and
posted to routes that do not exist, so it never executed its body. This version
uses real fixtures, real routes, and treats a missing Blender install as a
reported condition (503 + reason), not a failure.
"""
from __future__ import annotations

import pytest

from app.services import blender_engine

# Both tests drive the real pipeline (and the Blender stage when it is installed), so
# `make test-fast` leaves them out.
pytestmark = pytest.mark.slow


def test_e2e_documentary_pipeline(client, project, make_scene):
    first = make_scene(
        scene_no=1,
        narration="In ancient India, universities like Nalanda and Takshashila were centres of learning.",
        voice_duration=6.0,
        duration=10.0,
    )
    make_scene(
        scene_no=2,
        narration="Students travelled from across Asia to study grammar, logic and astronomy.",
        voice_duration=8.0,
        duration=12.0,
    )

    scenes = client.get(f"/api/scenes/{project['id']}")
    assert scenes.status_code == 200, scenes.text
    rows = scenes.json()["scenes"]
    assert len(rows) == 2
    assert rows[0]["narration"].startswith("In ancient India")

    # Shared timeline must reflect both scenes plus intro/outro.
    timeline = client.get(f"/api/render/timeline/{project['id']}")
    assert timeline.status_code == 200, timeline.text
    body = timeline.json()
    assert body["total"] > 15
    kinds = [segment["kind"] for segment in body["segments"]]
    assert kinds.count("scene") == 2

    # Preflight reports what is missing instead of pretending a render is ready.
    preflight = client.get(f"/api/render/preflight/{project['id']}")
    assert preflight.status_code == 200
    assert preflight.json()["scene_count"] == 2

    # Animation status is honest about the machine it runs on.
    status = client.get("/api/animation/status")
    assert status.status_code == 200
    report = status.json()
    assert isinstance(report["installed"], bool)
    if not report["installed"]:
        assert report["error"]

    # Requesting a 3D render either queues a job or explains why it cannot.
    response = client.post(f"/api/animation/scene/{first['id']}", json={"camera": "orbit"})
    assert response.status_code in (200, 503), response.text
    if response.status_code == 503:
        assert "Blender" in response.json()["detail"]
    else:
        job_id = response.json()["job_id"]
        job = client.get(f"/api/animation/job/{job_id}")
        assert job.status_code == 200
        assert job.json()["project_id"] == project["id"]


@pytest.mark.skipif(
    not blender_engine.status()["installed"],
    reason="Blender is not installed on this machine",
)
def test_blender_render_produces_a_video(client, project, make_scene):
    """Only runs where Blender exists: a real render must produce a real file."""
    from pathlib import Path

    from app.core.timeline import scene_duration
    from app.services.visual_engine import output_size

    scene = make_scene(scene_no=1, voice_duration=3.0, duration=3.0)
    result = blender_engine.render_scene(
        project,
        scene,
        output_size(project["aspect_ratio"], project["resolution"]),
        24,
        scene_duration(scene),
        {"camera": "static", "samples": 8, "resolution_percentage": 50},
    )
    assert result["ok"], result["error"]
    path = Path(result["path"])
    assert path.exists() and path.stat().st_size > 10_000

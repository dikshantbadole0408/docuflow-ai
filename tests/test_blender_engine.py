"""Blender engine tests: script validity, inference, honest failure, clip lifecycle."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.core import db
from app.services import blender_engine


def test_status_always_reports_truthfully():
    report = blender_engine.status()
    for key in ("installed", "path", "version", "engine", "error"):
        assert key in report
    assert isinstance(report["installed"], bool)
    if report["installed"]:
        assert report["path"]
    else:
        assert report["error"]


def test_generated_script_is_valid_python():
    source = blender_engine.build_script()
    compile(source, "docuflow_blender_scene.py", "exec")
    assert "bpy.ops.render.render" in source
    assert "RENDER_OK:" in source


def test_generated_script_avoids_removed_and_invalid_calls():
    """The previous generator used APIs Blender does not have; never regress."""
    source = blender_engine.build_script()
    assert "node_nodes" not in source
    assert "primitive_capsule_add" not in source
    assert 'select_all(action="DELETE")' not in source
    assert "_create_space_material" not in source or "def _create_space_material" in source


def test_scene_config_infers_character_and_environment():
    project = {"id": 1, "topic": "The history of Nalanda university", "category": "Education"}
    scene = {"id": 5, "scene_no": 2, "title": "A scholar in the lecture hall", "visual_prompt": ""}
    config = blender_engine.scene_config(project, scene, (1280, 720), 24, 8.0,
                                         Path("/tmp/out"), None)
    assert config["character"] == "academic"
    assert config["environment"] == "academic"
    assert config["width"] == 1280 and config["height"] == 720
    assert config["fps"] == 24
    assert config["camera"] == "orbit"


def test_scene_config_detects_space_and_history():
    space = blender_engine.scene_config(
        {"id": 1, "topic": "The Voyager probe leaves the solar system", "category": "Space"},
        {"id": 2, "scene_no": 1, "title": "Deep space", "visual_prompt": ""},
        (1280, 720), 24, 5.0, Path("/tmp/o"), None,
    )
    assert space["character"] == "space"
    history = blender_engine.scene_config(
        {"id": 1, "topic": "The battle of Panipat", "category": "World History"},
        {"id": 3, "scene_no": 1, "title": "The battlefield", "visual_prompt": ""},
        (1280, 720), 24, 5.0, Path("/tmp/o"), None,
    )
    assert history["character"] == "historical"


def test_scene_config_rejects_unknown_options():
    config = blender_engine.scene_config(
        {"id": 1, "topic": "x", "category": "Custom"},
        {"id": 1, "scene_no": 1, "title": "x", "visual_prompt": ""},
        (640, 360), 24, 4.0, Path("/tmp/o"),
        {"character": "dragon", "environment": "moonbase", "camera": "teleport",
         "samples": 999, "resolution_percentage": 1},
    )
    assert config["character"] == "generic"
    assert config["environment"] == "generic"
    assert config["camera"] == "orbit"
    assert config["samples"] == 64
    assert config["resolution_percentage"] == 50


@pytest.mark.skipif(blender_engine.status()["installed"],
                    reason="Blender is installed; this checks the missing-engine path")
def test_render_scene_explains_missing_blender(project, make_scene):
    scene = make_scene(scene_no=1)
    result = blender_engine.render_scene(project, scene, (640, 360), 24, 3.0, {})
    assert result["ok"] is False
    assert result["path"] is None
    assert "Blender" in (result["error"] or "")


def test_clear_clip_resets_engine_and_removes_file(client, project, make_scene, tmp_path):
    scene = make_scene(scene_no=1)
    clip = tmp_path / "scene.mp4"
    clip.write_bytes(b"0" * 2048)
    db.execute(
        "UPDATE scenes SET render_engine = 'blender', blender_clip_path = ? WHERE id = ?",
        (str(clip), scene["id"]),
    )
    result = blender_engine.clear_clip(scene["id"])
    assert result["ok"] is True
    assert not clip.exists()
    row = db.query_one("SELECT render_engine, blender_clip_path FROM scenes WHERE id = ?",
                       (scene["id"],))
    assert row["render_engine"] == "ffmpeg"
    assert row["blender_clip_path"] is None


def test_animation_api_reports_engine_and_clips(client, project, make_scene):
    make_scene(scene_no=1)
    response = client.get(f"/api/animation/project/{project['id']}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"]["installed"] in (True, False)
    assert len(body["clips"]) == 1
    assert body["clips"][0]["engine"] in ("ffmpeg", "blender")
    assert body["clips"][0]["duration"] > 0


def test_animation_job_404(client):
    assert client.get("/api/animation/job/999999").status_code == 404

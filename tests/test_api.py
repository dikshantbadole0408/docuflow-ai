"""HTTP contract tests against a throw-away database and storage directory."""

from __future__ import annotations


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "ffmpeg" in str(body).lower() or "storage" in str(body).lower()


def test_project_creation_and_reopen(client, project):
    listed = client.get("/api/projects")
    assert listed.status_code == 200
    body = listed.json()
    items = body.get("items", []) if isinstance(body, dict) else body
    assert any(item["id"] == project["id"] for item in items)

    reopened = client.get(f"/api/projects/{project['id']}")
    assert reopened.status_code == 200
    assert reopened.json()["topic"] == "The ancient city of Mohenjo Daro"


def test_project_creation_validation(client):
    bad = client.post("/api/projects", json={"title": "x", "topic": "y"})
    assert bad.status_code == 422


def test_project_update(client, project):
    response = client.put(f"/api/projects/{project['id']}", json={"title": "Renamed Documentary"})
    assert response.status_code == 200
    assert client.get(f"/api/projects/{project['id']}").json()["title"] == "Renamed Documentary"


def test_missing_project_returns_404(client):
    assert client.get("/api/projects/999999").status_code == 404


def test_script_save_and_read(client, project):
    content = "# Title\n\nA script written by the test suite with enough characters."
    saved = client.put(f"/api/scripts/{project['id']}", json={"content": content})
    assert saved.status_code == 200
    fetched = client.get(f"/api/scripts/{project['id']}")
    assert fetched.status_code == 200
    assert "test suite" in fetched.text


def test_scene_crud_and_timeline(client, project):
    created = client.post(
        f"/api/scenes?project_id={project['id']}",
        json={
            "title": "First scene",
            "narration": "A narration line long enough for the subtitle engine.",
            "duration_sec": 8,
        },
    )
    assert created.status_code in (200, 201), created.text
    payload = created.json()
    scenes = payload.get("scenes", []) if isinstance(payload, dict) else payload
    assert scenes
    scene_id = scenes[0]["id"]

    updated = client.put(f"/api/scenes/{scene_id}", json={"title": "Renamed scene"})
    assert updated.status_code == 200

    listed = client.get(f"/api/scenes/{project['id']}")
    assert listed.status_code == 200
    assert any(item["title"] == "Renamed scene" for item in listed.json()["scenes"])

    timeline = client.get(f"/api/scenes/{project['id']}/timeline")
    assert timeline.status_code == 200
    assert timeline.json().get("total_duration", 0) > 0


def test_voice_status_is_honest(client):
    response = client.get("/api/voice/status")
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body.get("available"), bool)
    assert body.get("provider")


def test_pacing_report_and_sync(client, project, make_scene):
    make_scene(scene_no=1, narration="word " * 40, duration=10, voice_duration=8)
    report = client.get(f"/api/voice/{project['id']}/pacing")
    assert report.status_code == 200
    assert report.json()["scenes"]

    synced = client.post(f"/api/voice/{project['id']}/pacing", json={"scene_ids": None, "rebuild_subtitles": True})
    assert synced.status_code == 200


def test_subtitle_generation_endpoint(client, project, make_scene):
    make_scene(scene_no=1, narration="A caption needs real narration text to exist.", duration=8, voice_duration=6)
    generated = client.post(f"/api/subtitles/generate?project_id={project['id']}", json={})
    assert generated.status_code == 200, generated.text
    assert generated.json().get("srt_url")

    stored = client.get(f"/api/subtitles/{project['id']}")
    assert stored.status_code == 200
    cues = stored.json().get("cues", [])
    assert cues
    assert cues[0]["end"] > cues[0]["start"]


def test_timeline_and_preflight(client, project, make_scene):
    make_scene(scene_no=1, narration="word " * 30, duration=9, voice_duration=7)
    timeline = client.get(f"/api/render/timeline/{project['id']}")
    assert timeline.status_code == 200
    assert timeline.json()["fps"] in (24, 25, 30)

    preflight = client.get(f"/api/render/preflight/{project['id']}")
    assert preflight.status_code == 200
    assert "can_render" in preflight.json()


def test_unknown_render_job_is_404(client):
    assert client.get("/api/render/999999/status").status_code == 404
    assert client.get("/api/render/999999/validate").status_code == 404


def test_unknown_automation_run_is_404(client):
    assert client.get("/api/automation/999999").status_code == 404


def test_automation_stages_are_exposed(client, project):
    response = client.get(f"/api/automation/project/{project['id']}")
    assert response.status_code == 200
    body = response.json()
    assert [stage["key"] for stage in body["stages"]][:2] == ["research", "script"]
    assert body["runs"] == []


def test_exports_list_is_empty_for_new_project(client, project):
    response = client.get(f"/api/exports/{project['id']}")
    assert response.status_code == 200
    body = response.json()
    items = body.get("exports", []) if isinstance(body, dict) else body
    assert items == []


def test_media_library_lists_without_network(client):
    response = client.get("/api/media/library")
    assert response.status_code == 200

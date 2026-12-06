"""Contract tests for the pieces that must never drift apart again."""
from __future__ import annotations

from app.core import timeline
from app.video_engine import renderer
from app.voice_engine import tts


def test_scene_tail_pad_has_one_definition():
    """The constant exists once; tts must import it, not redeclare it."""
    assert tts.SCENE_TAIL_PAD == timeline.SCENE_TAIL_PAD
    assert tts.SCENE_TAIL_PAD is timeline.SCENE_TAIL_PAD
    source = open(tts.__file__, encoding="utf-8").read()
    assert "SCENE_TAIL_PAD = 0.75" not in source


def test_plan_total_matches_arithmetic():
    scenes = [
        {"id": 1, "scene_no": 1, "voice_duration": 6.0, "duration_sec": 10.0},
        {"id": 2, "scene_no": 2, "voice_duration": 8.0, "duration_sec": 12.0},
    ]
    segments, total = timeline.build_plan(scenes, include_intro=True, include_outro=True)
    expected = sum(segment["duration"] for segment in segments) - timeline.XFADE * (len(segments) - 1)
    assert total == round(expected, 3)
    assert [segment["kind"] for segment in segments] == ["intro", "scene", "scene", "outro"]


def test_second_scene_starts_after_the_crossfade():
    scenes = [{"id": 1, "scene_no": 1, "voice_duration": 5.0, "duration_sec": 5.0},
              {"id": 2, "scene_no": 2, "voice_duration": 5.0, "duration_sec": 5.0}]
    segments, _ = timeline.build_plan(scenes, include_intro=False, include_outro=False)
    first, second = segments
    assert second["start"] == round(first["end"] - timeline.XFADE, 3)


def test_scene_duration_never_cuts_its_own_narration():
    assert timeline.scene_duration({"voice_duration": 12.0, "duration_sec": 4.0}) == 12.75
    assert timeline.scene_duration({"voice_duration": 0, "duration_sec": 1.0}) == 3.0


def test_renderer_uses_dissolve_clips_not_xfade_for_assembly():
    assert hasattr(renderer, "_dissolve_join")
    assert hasattr(renderer, "_transition_clip")
    source = open(renderer.__file__, encoding="utf-8").read()
    header = source.split('"""')[1]
    assert "joined with `xfade`" not in header
    assert "dissolve" in header.lower()


def test_open_folder_is_local_only(client):
    response = client.post("/api/render/13/open-folder")
    assert response.status_code == 403, response.text
    assert "this machine" in response.json()["detail"]

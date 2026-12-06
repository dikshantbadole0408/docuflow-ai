"""Timeline maths, animation, scene assembly, joining and MP4 validation."""

from __future__ import annotations

import json

import pytest

from app.core.timeline import (
    DEFAULT_FPS,
    INTRO_SECONDS,
    OUTRO_SECONDS,
    SCENE_TAIL_PAD,
    XFADE,
    build_plan,
    format_timeline,
    scene_duration,
)
from app.video_engine import ffmpeg_utils, motion, renderer, validate
from app.video_engine.ffmpeg_utils import FFmpegError


def _scene(scene_no, duration, **extra):
    data = {
        "id": 100 + scene_no,
        "scene_no": scene_no,
        "title": f"Scene {scene_no}",
        "duration_sec": duration,
        "narration": "words " * 20,
        "ken_burns": "in",
    }
    data.update(extra)
    return data


def _stream(path, codec_type="video"):
    for stream in ffmpeg_utils.probe(path)["streams"]:
        if stream.get("codec_type") == codec_type:
            return stream
    return None


def _fps(path):
    numerator, _, denominator = (_stream(path)["r_frame_rate"]).partition("/")
    return float(numerator) / float(denominator or 1)


def test_scene_duration_is_greater_than_narration():
    assert scene_duration({"duration_sec": 10, "voice_duration": 9.4}) >= 9.4 + SCENE_TAIL_PAD - 0.01


def test_plan_offsets_are_contiguous_and_ordered():
    scenes = [_scene(index, 6 + index) for index in range(1, 5)]
    segments, total = build_plan(scenes, include_intro=True, include_outro=True)

    assert [segment["kind"] for segment in segments] == ["intro", "scene", "scene", "scene", "scene", "outro"]
    for previous, current in zip(segments, segments[1:]):
        # Segments overlap by exactly one crossfade at each boundary.
        assert current["start"] == pytest.approx(previous["start"] + previous["duration"] - XFADE, abs=1e-6)

    assert 0 < segments[1]["start"] <= INTRO_SECONDS
    assert total == pytest.approx(
        sum(segment["duration"] for segment in segments) - XFADE * (len(segments) - 1),
        abs=1e-6,
    )
    assert total > sum(scene_duration(scene) for scene in scenes)


def test_plan_without_intro_starts_at_zero():
    segments, _ = build_plan([_scene(1, 8)], include_intro=False, include_outro=False)
    assert len(segments) == 1
    assert segments[0]["start"] == 0.0


def test_plan_respects_explicit_scene_duration():
    scene = _scene(1, 12, voice_duration=4.0)
    segments, _ = build_plan([scene], False, False)
    assert segments[0]["duration"] == pytest.approx(scene_duration(scene), abs=0.01)


def test_format_timeline_reports_rows():
    segments, _ = build_plan([_scene(1, 8)], include_intro=True, include_outro=True)
    rows = format_timeline(segments)
    assert rows[0]["kind"] == "intro"
    assert rows[1]["scene_no"] == 1
    assert all("duration" in row for row in rows)


def test_cache_key_changes_when_a_shot_changes(project, make_scene, image_file):
    scene = make_scene(scene_no=1, duration=15, voice_duration=13)
    scene["ken_burns"] = "in"
    scene["effects"] = "[]"
    shots = [{"shot_no": 1, "motion": "in", "duration": 15.0, "path": str(image_file)}]
    first = renderer._cache_key(project, scene, shots, 15.0, (1280, 720), 24, [])
    shots[0]["motion"] = "out"
    assert first != renderer._cache_key(project, scene, shots, 15.0, (1280, 720), 24, [])


def test_animation_filters_cover_every_motion():
    for name in ("in", "out", "pan_left", "pan_right", "up", "down", "push", "pull", "drift"):
        chain = motion.motion_filter((1280, 720), DEFAULT_FPS, 4.0, name)
        assert "zoompan" in chain or "crop" in chain
        assert "1280" in chain


@pytest.mark.slow
def test_image_shot_renders_at_requested_fps(image_file, tmp_path):
    output = tmp_path / "shot.mp4"
    motion.render_image_shot(image_file, 2.0, (640, 360), 24, "in", ["grain"], output)
    assert ffmpeg_utils.video_size(output) == (640, 360)
    assert _fps(output) == pytest.approx(24, abs=0.1)
    assert ffmpeg_utils.probe_duration(output) == pytest.approx(2.0, abs=0.2)
    assert output.stat().st_size > 2000


@pytest.mark.slow
def test_scene_render_joins_video_and_audio(image_file, audio_file, tmp_path):
    shot = tmp_path / "shot.mp4"
    motion.render_image_shot(image_file, 2.5, (640, 360), 24, "in", [], shot)
    scene_video = tmp_path / "scene.mp4"
    motion.finish_scene(shot, audio_file, 2.5, (640, 360), 24, scene_video)
    assert ffmpeg_utils.has_audio(scene_video)
    assert ffmpeg_utils.probe_duration(scene_video) == pytest.approx(2.5, abs=0.15)
    report = validate.validate_mp4(scene_video, expected_seconds=2.5, expected_size=(640, 360))
    assert report["ok"], report["failures"]


@pytest.mark.slow
def test_crossfade_join_keeps_duration_and_frame_rate(image_file, tmp_path):
    segments = []
    for index in range(2):
        clip = tmp_path / f"clip{index}.mp4"
        motion.render_image_shot(image_file, 3.0, (640, 360), 24, "in", [], clip)
        segments.append({"kind": "scene", "path": clip, "duration": 3.0, "transition": "fade"})

    output = tmp_path / "joined.mp4"
    renderer._crossfade_video(segments, output, 24, None, (10, 20))
    assert _fps(output) == pytest.approx(24, abs=0.1)
    assert ffmpeg_utils.probe_duration(output) == pytest.approx(6.0 - XFADE, abs=0.25)


@pytest.mark.slow
def test_join_falls_back_to_hard_cuts(image_file, tmp_path, monkeypatch):
    segments = []
    for index in range(2):
        clip = tmp_path / f"cut{index}.mp4"
        motion.render_image_shot(image_file, 2.0, (480, 270), 24, "none", [], clip)
        segments.append({"kind": "scene", "path": clip, "duration": 2.0})

    def failing(*_args, **_kwargs):
        raise FFmpegError("dissolve failed on purpose", "simulated")

    monkeypatch.setattr(renderer, "_transition_clip", failing)
    output = tmp_path / "fallback.mp4"
    renderer._crossfade_video(segments, output, 24, None, (10, 20))
    assert ffmpeg_utils.probe_duration(output) == pytest.approx(4.0, abs=0.25)
    assert _fps(output) == pytest.approx(24, abs=0.1)


def test_validate_rejects_missing_streams(tmp_path):
    empty = tmp_path / "empty.mp4"
    empty.write_bytes(b"not a video")
    report = validate.validate_mp4(empty)
    assert not report["ok"]
    assert report.get("checks")


@pytest.mark.slow
def test_validation_report_is_json_serialisable(image_file, tmp_path):
    clip = tmp_path / "clip.mp4"
    motion.render_image_shot(image_file, 1.5, (320, 180), 12, "none", [], clip)
    report = validate.validate_mp4(clip, expected_seconds=1.5, check_audio_levels=False)
    assert json.loads(json.dumps(report))["width"] == 320

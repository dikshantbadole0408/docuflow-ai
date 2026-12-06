"""Automatic narration pacing: analysis, safe atempo chains and applied speed."""

from __future__ import annotations

import math
import wave

import pytest

from app.core.db import set_setting
from app.video_engine import ffmpeg_utils
from app.voice_engine import pacing


def test_atempo_chain_handles_extreme_factors():
    assert pacing.atempo_chain(1.0) == "anull"
    for factor in (0.5, 0.85, 1.2, 2.4, 5.0):
        chain = pacing.atempo_chain(factor)
        steps = [float(part.split("=")[1]) for part in chain.split(",")]
        product = math.prod(steps)
        assert 0.5 <= min(steps) and max(steps) <= 2.0
        assert product == pytest.approx(factor, rel=0.02)


def test_analyse_scene_speeds_up_long_narration(make_scene):
    scene = make_scene(scene_no=1, narration="word " * 120, duration=10, voice_duration=14)
    report = pacing.analyse_scene(scene)
    assert report["required_speed"] > 1.4
    assert report["speed"] == pytest.approx(pacing.SAFE_MAX)
    assert report["fits"] is False


def test_analyse_scene_keeps_natural_speed_when_narration_fits(make_scene):
    scene = make_scene(scene_no=2, narration="word " * 40, duration=12, voice_duration=8)
    report = pacing.analyse_scene(scene)
    assert report["speed"] == pytest.approx(1.0)
    assert report["fits"] is True
    assert report["scene_seconds"] == pytest.approx(12, abs=0.01)


def test_analyse_scene_without_narration(make_scene):
    scene = make_scene(scene_no=3, duration=6, voice_duration=0)
    report = pacing.analyse_scene(scene)
    assert report["fits"] is False
    assert report["speed"] == 1.0
    assert "narration" in report["reason"]


@pytest.mark.slow
def test_apply_speed_preserves_duration_target(audio_file, tmp_path):
    output = tmp_path / "fast.wav"
    pacing.apply_speed(audio_file, output, 1.25)
    original = ffmpeg_utils.probe_duration(audio_file)
    assert ffmpeg_utils.probe_duration(output) == pytest.approx(original / 1.25, abs=0.08)


@pytest.mark.slow
def test_chained_atempo_reaches_fast_speed(audio_file, tmp_path):
    output = tmp_path / "very_fast.wav"
    pacing.apply_speed(audio_file, output, 2.5)
    assert ffmpeg_utils.probe_duration(output) == pytest.approx(3.0 / 2.5, abs=0.1)


def test_speed_presets_are_within_safe_limits():
    for name, value in pacing.SPEED_PRESETS.items():
        assert pacing.SAFE_MIN <= value <= pacing.SAFE_MAX, name


def test_scene_speed_prefers_manual_override(make_scene):
    set_setting("voice_speed_mode", "natural")
    scene = make_scene(scene_no=4, duration=8, voice_duration=7, voice_speed=1.12)
    assert pacing.scene_speed(scene) == pytest.approx(1.12)
    scene["voice_speed"] = None
    assert pacing.scene_speed(scene) == pytest.approx(pacing.SPEED_PRESETS["natural"])


@pytest.mark.slow
def test_waveform_returns_normalised_buckets(make_scene, audio_file, tmp_path, project):
    import shutil

    scene = make_scene(scene_no=5, duration=6, voice_duration=3)
    target = tmp_path / "scene_voice.wav"
    shutil.copy(audio_file, target)
    from app.core.db import execute

    execute("UPDATE scenes SET voice_path = ?, voice_base_path = ? WHERE id = ?",
            (str(target), str(target), scene["id"]))
    result = pacing.waveform(int(project["id"]), int(scene["id"]), buckets=40)
    series = next((value for value in result.values() if isinstance(value, list)), [])
    assert len(series) == 40
    assert max(series) <= 1.0
    assert result.get("duration", 0) > 0

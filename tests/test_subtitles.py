"""Subtitle timing must follow the rendered timeline, not the raw scene sum."""

from __future__ import annotations

import pytest

from app.core.timeline import XFADE
from app.services import subtitle_engine as subs


def _project(project):
    return project


def test_cues_are_monotonic_and_inside_scene_windows(project, make_scene):
    make_scene(scene_no=1, narration="word " * 60, duration=12, voice_duration=10)
    make_scene(scene_no=2, narration="word " * 40, duration=9, voice_duration=7)

    cues = subs.build_cues(_project(project))
    assert cues
    for previous, current in zip(cues, cues[1:]):
        assert current["start"] >= previous["end"] - 0.001, (previous, current)

    windows = subs.scene_windows(_project(project))
    for cue in cues:
        window = next(item for item in windows if int(item["scene"]["scene_no"]) == cue["scene_no"])
        assert cue["start"] >= window["start"] - 0.001
        assert cue["end"] <= window["start"] + window["duration"] + 0.001


def test_first_cue_follows_intro_offset(project, make_scene):
    make_scene(scene_no=1, narration="The city rose from the river plain.", duration=10, voice_duration=6)
    cues = subs.build_cues(_project(project), include_intro=True)
    windows = subs.scene_windows(_project(project), include_intro=True)
    assert cues[0]["start"] >= windows[0]["start"] - 0.001
    assert cues[0]["start"] < windows[0]["start"] + 1.0


def test_cues_shift_when_narration_speed_changes(project, make_scene):
    scene = make_scene(scene_no=1, narration="word " * 60, duration=20, voice_duration=18)
    before = subs.build_cues(_project(project), include_intro=False)

    from app.core.db import execute

    execute("UPDATE scenes SET voice_duration = ? WHERE id = ?", (12.0, scene["id"]))
    after = subs.build_cues(_project(project), include_intro=False)

    assert len(before) == len(after)
    assert after[-1]["end"] < before[-1]["end"]
    assert after[-1]["end"] <= 12.0 + 0.4


def test_split_long_sentences_into_readable_chunks(project, make_scene):
    narration = (
        "In nineteen forty seven, after decades of struggle, the subcontinent gained "
        "independence and two nations were born amid partition and violence."
    )
    make_scene(scene_no=1, narration=narration, duration=15, voice_duration=12)
    cues = subs.build_cues(_project(project), include_intro=False)
    assert len(cues) >= 2
    assert all(len(cue["text"].split()) <= 12 for cue in cues)
    joined = " ".join(cue["text"] for cue in cues)
    for word in ("independence", "partition", "violence."):
        assert word in joined


def test_hindi_text_is_preserved(project, make_scene):
    narration = "मोहनजोदड़ो की खोज ने सिंधु घाटी सभ्यता के बारे में हमारी समझ बदल दी।"
    make_scene(scene_no=1, narration=narration, duration=10, voice_duration=8)
    cues = subs.build_cues(_project(project), include_intro=False)
    assert cues
    assert "मोहनजोदड़ो" in " ".join(cue["text"] for cue in cues)
    srt = subs.cues_to_srt(cues)
    assert "मोहनजोदड़ो" in srt


def test_srt_vtt_and_ass_are_well_formed(project, make_scene):
    make_scene(scene_no=1, narration="A single line of narration for the caption test.", duration=8, voice_duration=6)
    cues = subs.build_cues(_project(project), include_intro=False)

    srt = subs.cues_to_srt(cues)
    assert "-->" in srt and srt.strip().endswith("caption test.")
    parsed = subs.parse_srt(srt)
    assert len(parsed) == len(cues)
    assert parsed[0]["text"] == cues[0]["text"]

    vtt = subs.cues_to_vtt(cues)
    assert vtt.startswith("WEBVTT")

    ass = subs.build_ass(cues)
    assert "[Script Info]" in ass and "[Events]" in ass
    assert "Dialogue: 0," in ass


def test_generate_subtitles_writes_all_formats(project, make_scene):
    make_scene(scene_no=1, narration="Narration written to disk for subtitle generation.", duration=8, voice_duration=6)
    subs.generate_subtitles(_project(project))
    for fmt in ("srt", "vtt"):
        path = subs.export_path(int(project["id"]), fmt)
        assert path and path.exists() and path.stat().st_size > 20, fmt
    ass = subs.ass_for_render(_project(project))
    assert ass and ass.exists() and ass.stat().st_size > 20


def test_no_cues_without_narration(project):
    assert subs.build_cues(_project(project), include_intro=False) == []


def test_timeline_offsets_match_plan(project, make_scene):
    make_scene(scene_no=1, narration="word " * 30, duration=10, voice_duration=8)
    make_scene(scene_no=2, narration="word " * 30, duration=10, voice_duration=8)
    windows = subs.scene_windows(_project(project), include_intro=True)
    assert windows[0]["start"] > 0
    assert windows[1]["start"] == pytest.approx(windows[0]["start"] + windows[0]["duration"] - XFADE, abs=1e-3)

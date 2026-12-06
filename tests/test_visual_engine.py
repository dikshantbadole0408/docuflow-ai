"""Visual planning: prompts, shot lists, motion graphics and atmosphere."""

from __future__ import annotations

import pytest

from app.services import visual_planner
from app.video_engine import motion


PROJECT = {
    "id": 1,
    "title": "The Lost City",
    "topic": "Mohenjo Daro and the Indus Valley Civilisation",
    "category": "Ancient History",
    "visual_style": "cinematic historical",
    "language": "en",
}

SCENE = {
    "id": 11,
    "scene_no": 3,
    "title": "The World Before",
    "narration": "In 1875, archaeologists uncovered a city of brick and water.",
    "duration_sec": 30,
    "voice_duration": 27,
    "visual_prompt": "",
}

SCENE["duration_sec"] = 30


def test_keywords_drop_stopwords_and_keep_entities():
    words = visual_planner.keywords("The city of Mohenjo Daro was discovered by archaeologists in 1922.")
    joined = " ".join(words).lower()
    assert "mohenjo" in joined
    assert "the" not in words


def test_visual_prompt_is_descriptive_and_cinematic():
    prompt = visual_planner.build_visual_prompt(PROJECT, SCENE)
    assert "Mohenjo" in prompt or "Mohenjo" in visual_planner.scene_subject(PROJECT, SCENE)
    assert "cinematic" in prompt.lower()
    assert len(prompt.split()) >= 8


def test_shot_count_scales_with_duration():
    short = dict(SCENE, duration_sec=8, voice_duration=7)
    medium = dict(SCENE, duration_sec=18, voice_duration=16)
    long_scene = dict(SCENE, duration_sec=40, voice_duration=38)
    assert visual_planner.plan_shot_count(short) == 1
    assert visual_planner.plan_shot_count(medium) == 2
    assert visual_planner.plan_shot_count(long_scene) == 3
    assert visual_planner.plan_shot_count(long_scene, multi_shot=False) == 1


def test_plan_shots_tiles_the_scene():
    shots = visual_planner.plan_shots(PROJECT, SCENE)
    assert 1 < len(shots) <= 3
    assert shots[0]["start"] == 0
    assert all(shot["duration"] > 0 for shot in shots)
    assert all(shot["prompt"] for shot in shots)
    assert len({shot["query"] for shot in shots}) >= 1
    assert {shot["shot_no"] for shot in shots} == set(range(1, len(shots) + 1))


def test_plan_shots_is_deterministic():
    first = visual_planner.plan_shots(PROJECT, SCENE)
    second = visual_planner.plan_shots(PROJECT, SCENE)
    assert first == second


def test_graphics_detect_year_and_title():
    graphics = visual_planner.graphics_for_scene(PROJECT, SCENE)
    assert graphics["title"]
    assert "1875" in str(graphics.get("date") or "") + str(graphics.get("date_label") or "")


def test_lower_third_and_chapter_card_render(tmp_path):
    lower = motion.lower_third("The World Before", "Mohenjo Daro", (1280, 720), (212, 175, 55), "en",
                              tmp_path / "lower.png")
    chapter = motion.chapter_card(2, "The World Before", (1280, 720), (212, 175, 55), "en",
                                  tmp_path / "chapter.png")
    from PIL import Image

    for path in (lower, chapter):
        assert path.exists() and path.stat().st_size > 1000
        assert Image.open(path).size == (1280, 720)


def test_atmosphere_overlay_has_transparency(tmp_path):
    path = motion.atmosphere_overlay("fog", (640, 360), 7, tmp_path / "fog.png")
    from PIL import Image

    image = Image.open(path)
    assert image.size == (640, 360)
    assert image.mode in ("RGBA", "LA")


def test_effect_filter_ignores_unknown_effects():
    chain = motion.effect_filter(["grain", "vignette", "not-a-real-effect"])
    assert "noise" in chain
    assert motion.effect_filter([]) == ""
    assert motion.effect_filter(["not-a-real-effect"]) == ""


@pytest.mark.slow
def test_every_effect_is_renderable(tmp_path):
    from PIL import Image

    image = tmp_path / "still.jpg"
    Image.new("RGB", (640, 360), (40, 60, 80)).save(image)
    for effect in ("grain", "vignette", "warm", "cool", "letterbox", "leak", "fog", "dust"):
        out = tmp_path / f"{effect}.mp4"
        motion.render_image_shot(image, 2.0, (640, 360), 24, "in", [effect], out)
        assert out.stat().st_size > 2000, effect


def test_motion_choices_are_varied():
    picks = [motion.pick_motion(scene_no, 0, 1) for scene_no in range(1, 6)]
    assert len(set(picks)) > 1
    assert motion.pick_motion(1, 0, 1, requested="push") == "push"

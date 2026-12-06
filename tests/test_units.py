"""Unit checks that need no server, no network and no FFmpeg.

Run from the project root:
    python -m unittest tests.test_units -v
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.ai_engine import script_engine  # noqa: E402
from app.ai_engine.text_bank import BANK  # noqa: E402
from app.core.security import ValidationError, safe_join, validate_upload  # noqa: E402
from app.core.utils import (  # noqa: E402
    ass_time,
    estimate_caption_duration,
    split_words,
    srt_time,
    vtt_time,
    word_count,
    write_docx,
)
from app.services import music_engine, subtitle_engine  # noqa: E402
from app.voice_engine import tts  # noqa: E402


class TextUtilsTests(unittest.TestCase):
    def test_word_count_handles_devanagari(self):
        self.assertEqual(word_count("एक दो तीन"), 3)
        self.assertEqual(word_count("hello world"), 2)

    def test_split_words_respects_limit_and_keeps_text(self):
        text = (
            "The record is not a single document but a stack of them. "
            "Historians return to the same handful of sources and still disagree. "
            "What survives in the archive is rarely what mattered most."
        )
        chunks = split_words(text, 10)
        self.assertTrue(chunks)
        self.assertTrue(all(len(chunk.split()) <= 10 for chunk in chunks))
        self.assertEqual(word_count(" ".join(chunks)), word_count(text))

    def test_time_formatters(self):
        self.assertEqual(srt_time(0), "00:00:00,000")
        self.assertEqual(srt_time(3661.5), "01:01:01,500")
        self.assertEqual(vtt_time(61.25), "00:01:01.250")
        self.assertEqual(ass_time(61.25), "0:01:01.25")

    def test_estimate_caption_duration(self):
        english = estimate_caption_duration("word " * 142, "en")
        hindi = estimate_caption_duration("शब्द " * 128, "hi")
        self.assertAlmostEqual(english, 60, delta=2)
        self.assertAlmostEqual(hindi, 60, delta=2)


class ScriptTests(unittest.TestCase):
    def setUp(self):
        self.project = {
            "id": 1,
            "title": "Test",
            "topic": "the Indus Valley",
            "language": "en",
            "duration_minutes": 5,
            "category": "Ancient History",
            "target_audience": "adults",
            "narration_style": "Deep documentary",
            "visual_style": "cinematic",
            "resolution": "720p",
            "aspect_ratio": "16:9",
        }

    def test_format_then_parse_round_trip(self):
        scenes = [
            {"title": "Cold Open", "narration": "First line here.", "visual_prompt": "",
             "music_mood": "dramatic", "transition": "fade", "source_refs": []},
            {"title": "Closing", "narration": "Second line here.", "visual_prompt": "",
             "music_mood": "ambient", "transition": "fade", "source_refs": []},
        ]
        content = script_engine.format_script_text(self.project, scenes)
        parsed = script_engine.parse_script_text(content)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["title"], "Cold Open")
        self.assertIn("First line here.", parsed[0]["narration"])
        self.assertIn("Second line here.", parsed[1]["narration"])

    def test_sources_footer_is_not_parsed_as_narration(self):
        scenes = [{"title": "S", "narration": "Body text.", "visual_prompt": "",
                   "music_mood": "dramatic", "transition": "fade",
                   "source_refs": [{"title": "Wikipedia", "url": "https://example.org"}]}]
        content = script_engine.format_script_text(self.project, scenes)
        parsed = script_engine.parse_script_text(content)
        self.assertEqual(len(parsed), 1)
        self.assertNotIn("SOURCES", parsed[0]["narration"])

    def test_rewrite_shorten_reduces_length(self):
        long_text = "One sentence. Two sentence. Three sentence. Four sentence."
        short = script_engine.rewrite_scene(self.project, long_text, "shorten", seed=3)
        self.assertLess(len(short), len(long_text))

    def test_rewrite_expand_increases_length(self):
        long_text = "One short sentence."
        expanded = script_engine.rewrite_scene(self.project, long_text, "expand", seed=3)
        self.assertGreater(word_count(expanded), word_count(long_text))

    def test_both_languages_have_all_chapter_pools(self):
        required = ["hook", "background", "investigation", "turning_point", "human_element",
                    "evidence", "impact", "legacy", "conclusion", "elaboration"]
        for language in ("en", "hi"):
            for kind in required:
                self.assertGreaterEqual(len(BANK[language][kind]), 5, f"{language}/{kind}")

    def test_templates_only_use_known_placeholders(self):
        allowed = {"{topic}", "{category}", "{audience}"}
        import re

        for language in ("en", "hi"):
            for kind, sentences in BANK[language].items():
                for sentence in sentences:
                    for token in re.findall(r"\{[a-z]+\}", sentence):
                        self.assertIn(token, allowed, f"unknown placeholder {token} in {kind}")


class SubtitleTests(unittest.TestCase):
    def test_srt_round_trip_and_ass(self):
        cues = [
            {"index": 1, "start": 0.0, "end": 2.5, "text": "नमस्ते दुनिया"},
            {"index": 2, "start": 2.5, "end": 5.0, "text": "Second caption"},
        ]
        srt = subtitle_engine.cues_to_srt(cues)
        parsed = subtitle_engine.parse_srt(srt)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["text"], "नमस्ते दुनिया")
        self.assertAlmostEqual(parsed[1]["end"], 5.0, places=3)

        ass = subtitle_engine.build_ass(parsed, offset_seconds=3.4)
        self.assertIn("[V4+ Styles]", ass)
        self.assertIn("0:00:03.40", ass)
        self.assertIn("नमस्ते दुनिया", ass)

    def test_parse_srt_rejects_garbage(self):
        self.assertEqual(subtitle_engine.parse_srt("not subtitles at all"), [])


class SecurityTests(unittest.TestCase):
    def test_safe_join_blocks_traversal(self):
        base = ROOT / "storage"
        base.mkdir(parents=True, exist_ok=True)
        self.assertTrue(str(safe_join(base, "projects")).startswith(str(base)))
        with self.assertRaises(ValidationError):
            safe_join(base, "..", "..", "etc")

    def test_validate_upload(self):
        self.assertEqual(validate_upload("clip.MP4", 1000, {"video"}), ".mp4")
        with self.assertRaises(ValidationError):
            validate_upload("payload.exe", 1000)
        with self.assertRaises(ValidationError):
            validate_upload("huge.mp4", 10_000 * 1024 * 1024 * 1024)


class DocxTests(unittest.TestCase):
    def test_docx_is_a_valid_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_docx(Path(tmp) / "script.docx", "Title", ["Paragraph one", "Paragraph two"])
            self.assertTrue(path.exists())
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                self.assertIn("word/document.xml", names)
                document = archive.read("word/document.xml").decode("utf-8")
                self.assertIn("Paragraph one", document)
                self.assertIn("Title", document)


class ProviderCatalogTests(unittest.TestCase):
    def test_voice_catalog_is_non_empty_and_unique(self):
        for language in ("en", "hi"):
            voices = tts.EDGE_VOICES[language]
            self.assertTrue(voices)
            ids = [voice["id"] for voice in voices]
            self.assertEqual(len(ids), len(set(ids)))

    def test_music_recipes_have_required_keys(self):
        for mood, recipe in music_engine.RECIPES.items():
            for key in ("a", "b", "lowpass", "depth", "rate", "noise"):
                self.assertIn(key, recipe, f"{mood} missing {key}")
            self.assertGreater(recipe["a"], 0)
            self.assertGreater(recipe["b"], 0)

    def test_settings_defaults_are_json_serialisable(self):
        from app.core.config import DEFAULT_SETTINGS

        json.dumps(DEFAULT_SETTINGS)


if __name__ == "__main__":
    unittest.main(verbosity=2)

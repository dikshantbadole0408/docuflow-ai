"""Regression contract for the shape automation depends on.

`generate_script` returns {"script": <row>, "scenes": [...], ...}. The automation
service used to treat that outer dict as the row and crashed with KeyError
'content' at the scenes stage of every run.
"""
from __future__ import annotations

from app.ai_engine import script_engine


def test_generate_script_returns_a_row_with_content(client, project):
    result = script_engine.generate_script(project, regenerate=True, use_llm=False)
    assert isinstance(result, dict)
    assert "script" in result, "automation unwraps result['script']"
    row = result["script"]
    assert isinstance(row, dict)
    assert isinstance(row.get("content"), str) and len(row["content"]) > 100
    assert row.get("word_count", 0) > 50


def test_generated_content_parses_into_scenes(client, project):
    result = script_engine.generate_script(project, regenerate=True, use_llm=False)
    parsed = script_engine.parse_script_text(result["script"]["content"])
    assert len(parsed) >= 3
    for scene in parsed:
        assert scene.get("title")
        assert scene.get("narration")

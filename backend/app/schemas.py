"""Pydantic request/response schemas (validation for every endpoint)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from .core.config import (
    ASPECTS,
    CATEGORIES,
    LANGUAGES,
    NARRATION_STYLES,
    RESOLUTIONS,
)


class ProjectCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    topic: str = Field(min_length=3, max_length=400)
    language: Literal["en", "hi"] = "en"
    duration_minutes: int = Field(default=5, ge=1, le=60)
    category: str = "Educational"
    target_audience: str = Field(default="general audience", max_length=120)
    tone: str = Field(default="Deep documentary", max_length=80)
    narration_style: str = Field(default="Deep documentary", max_length=80)
    script_complexity: Literal["simple", "standard", "detailed"] = "standard"
    visual_style: str = Field(default="cinematic", max_length=60)
    aspect_ratio: Literal["16:9", "9:16", "1:1"] = "16:9"
    resolution: Literal["480p", "720p", "1080p"] = "720p"
    voice: str | None = None

    @field_validator("category")
    @classmethod
    def _category_ok(cls, v: str) -> str:
        if v not in CATEGORIES:
            raise ValueError(f"category must be one of {', '.join(CATEGORIES)}")
        return v

    @field_validator("narration_style")
    @classmethod
    def _style_ok(cls, v: str) -> str:
        if v not in NARRATION_STYLES:
            raise ValueError(f"narration_style must be one of {', '.join(NARRATION_STYLES)}")
        return v

    @field_validator("aspect_ratio")
    @classmethod
    def _aspect_ok(cls, v: str) -> str:
        if v not in ASPECTS:
            raise ValueError(f"aspect_ratio must be one of {', '.join(ASPECTS)}")
        return v

    @field_validator("resolution")
    @classmethod
    def _res_ok(cls, v: str) -> str:
        if v not in RESOLUTIONS:
            raise ValueError(f"resolution must be one of {', '.join(RESOLUTIONS)}")
        return v


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=160)
    topic: str | None = Field(default=None, min_length=3, max_length=400)
    language: Literal["en", "hi"] | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=60)
    category: str | None = None
    target_audience: str | None = Field(default=None, max_length=120)
    tone: str | None = Field(default=None, max_length=80)
    narration_style: str | None = Field(default=None, max_length=80)
    script_complexity: Literal["simple", "standard", "detailed"] | None = None
    visual_style: str | None = Field(default=None, max_length=60)
    aspect_ratio: Literal["16:9", "9:16", "1:1"] | None = None
    resolution: Literal["480p", "720p", "1080p"] | None = None
    voice: str | None = None
    status: str | None = None


class ResearchRequest(BaseModel):
    refresh: bool = False


class ScriptRequest(BaseModel):
    regenerate: bool = False
    seed: int | None = None
    use_llm: bool = True


class ScriptUpdate(BaseModel):
    content: str = Field(min_length=10)


class SceneCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    narration: str = Field(min_length=1)
    visual_prompt: str = ""
    music_mood: str = "dramatic"
    transition: str = "fade"
    duration_sec: float = Field(default=12.0, ge=1, le=600)


class SceneUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    narration: str | None = None
    visual_prompt: str | None = None
    music_mood: str | None = None
    transition: str | None = None
    duration_sec: float | None = Field(default=None, ge=1, le=600)
    ken_burns: str | None = None


class SceneReorder(BaseModel):
    scene_ids: list[int] = Field(min_length=1)


class VoiceRequest(BaseModel):
    scene_ids: list[int] | None = None
    force: bool = False


class SubtitleRequest(BaseModel):
    language: Literal["en", "hi"] | None = None
    font_size: int = Field(default=44, ge=16, le=96)
    font_name: str = "Noto Sans Devanagari"
    highlight_words: bool = False


class SubtitleUpdate(BaseModel):
    content: str = Field(min_length=1)


class MusicRequest(BaseModel):
    mood: str | None = None


class RenderRequest(BaseModel):
    resolution: Literal["480p", "720p", "1080p"] | None = None
    aspect_ratio: Literal["16:9", "9:16", "1:1"] | None = None
    burn_subtitles: bool = True
    add_music: bool = True
    add_intro_outro: bool = True
    watermark_text: str | None = Field(default=None, max_length=40)


class VisualRequest(BaseModel):
    scene_ids: list[int] | None = None
    strategy: Literal["auto", "stock", "generated"] = "auto"
    force: bool = False


class ThumbnailRequest(BaseModel):
    text: str | None = Field(default=None, max_length=60)
    subtext: str | None = Field(default=None, max_length=70)
    background_path: str | None = None
    use_scene_image: int | None = None
    font_size: int = Field(default=86, ge=28, le=180)
    text_color: str = "#FFFFFF"
    accent_color: str = "#F5B942"
    position: Literal["top", "center", "bottom"] = "bottom"


class SeoGenerateRequest(BaseModel):
    use_llm: bool = True


class SeoUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    hashtags: str | None = None
    keywords: list[str] | None = None
    thumbnail_text: str | None = None
    pinned_comment: str | None = None


class SettingsUpdate(BaseModel):
    values: dict[str, Any]


class YouTubeUploadRequest(BaseModel):
    title: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    privacy: Literal["private", "unlisted", "public"] = "private"
    category_id: str = "27"
    approved: bool = False


class StorageCleanupRequest(BaseModel):
    scope: Literal["temp", "orphans", "all"] = "temp"
    confirm: bool = False


class DuplicateRequest(BaseModel):
    title: str | None = None


class RegenerateSceneRequest(BaseModel):
    instruction: Literal["rewrite", "expand", "shorten"] = "rewrite"


class ApiMessage(BaseModel):
    ok: bool = True
    message: str = ""
    data: dict[str, Any] | None = None


LANGUAGE_LABELS = LANGUAGES

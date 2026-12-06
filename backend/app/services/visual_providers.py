"""Free visual providers.

Every provider is optional and replaceable. Order of preference is decided by
configuration, and any failure falls through to the next one. The last provider
always works offline, so a documentary can always be produced.

    wikimedia  - Wikimedia Commons, keyless, licence + author recorded
    openverse  - Openverse (CC search aggregator), keyless, licence recorded
    pexels     - optional, needs PEXELS_API_KEY (free tier)
    pixabay    - optional, needs PIXABAY_API_KEY (free tier)
    huggingface- optional, needs HF_TOKEN; hosted diffusion, may be unavailable
    local      - Pillow-generated cinematic art, always available

No provider is required and none is assumed to be unlimited.
"""
from __future__ import annotations

import html
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from ..core.config import project_dir
from ..core.db import get_setting
from ..core.logging import get_logger

log = get_logger(__name__)

USER_AGENT = (
    "DocuFlowAI/1.0 (local documentary production tool; "
    "https://github.com/dikshantbadole0408) httpx"
)

# Wikimedia asks clients to be gentle; a 429 is normal under bursty use.
_MIN_INTERVAL = 0.9
_last_request = [0.0]
WIKI_API = "https://commons.wikimedia.org/w/api.php"
OPENVERSE_API = "https://api.openverse.org/v1/images/"
PEXELS_API = "https://api.pexels.com/v1/search"
PIXABAY_API = "https://pixabay.com/api/"
HF_IMAGE_API = "https://api-inference.huggingface.co/models/{model}"


@dataclass
class Candidate:
    url: str | None
    source: str
    license: str
    credit: str
    page: str | None = None
    width: int | None = None
    height: int | None = None
    data: bytes | None = None
    extra: dict[str, Any] = field(default_factory=dict)


def _strip_html(value: str | None) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", value or "")).strip()


# --------------------------------------------------------------------------
# Keyless providers
# --------------------------------------------------------------------------
def wikimedia_search(query: str, limit: int = 6) -> list[Candidate]:
    params = {
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": "6", "gsrlimit": limit,
        "prop": "imageinfo", "iiprop": "url|size|extmetadata", "iiurlwidth": "1680",
    }
    with httpx.Client(timeout=15.0, headers={"User-Agent": USER_AGENT}) as client:
        response = client.get(WIKI_API, params=params)
        response.raise_for_status()
        pages = response.json().get("query", {}).get("pages", {})

    results: list[Candidate] = []
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        url = info.get("thumburl") or info.get("url")
        if not url:
            continue
        meta = info.get("extmetadata") or {}
        results.append(Candidate(
            url=url,
            source="wikimedia",
            license=_strip_html((meta.get("LicenseShortName") or {}).get("value"))
            or "See Commons page",
            credit=_strip_html((meta.get("Artist") or {}).get("value"))[:200] or "Unknown",
            page=info.get("descriptionurl"),
            width=info.get("width"),
            height=info.get("height"),
        ))
    return results


def openverse_search(query: str, limit: int = 6) -> list[Candidate]:
    params = {
        "q": query, "page_size": limit, "license_type": "commercial",
        "mature": "false", "extension": "jpg,png",
    }
    with httpx.Client(timeout=15.0, headers={"User-Agent": USER_AGENT}) as client:
        response = client.get(OPENVERSE_API, params=params)
        response.raise_for_status()
        payload = response.json()

    results: list[Candidate] = []
    for item in payload.get("results", []):
        url = item.get("url")
        if not url:
            continue
        license_name = (item.get("license") or "").upper()
        version = item.get("license_version") or ""
        results.append(Candidate(
            url=url,
            source="openverse",
            license=f"CC {license_name} {version}".strip(),
            credit=(item.get("creator") or "Unknown")[:200],
            page=item.get("foreign_landing_url"),
            width=item.get("width"),
            height=item.get("height"),
        ))
    return results


# --------------------------------------------------------------------------
# Optional keyed providers
# --------------------------------------------------------------------------
def pexels_search(query: str, limit: int = 6) -> list[Candidate]:
    key = os.getenv("PEXELS_API_KEY", "").strip()
    if not key:
        return []
    with httpx.Client(timeout=15.0, headers={"User-Agent": USER_AGENT}) as client:
        response = client.get(
            PEXELS_API, params={"query": query, "per_page": limit, "orientation": "landscape"},
            headers={"Authorization": key},
        )
        response.raise_for_status()
        payload = response.json()
    results = []
    for photo in payload.get("photos", []):
        src = (photo.get("src") or {}).get("large2x") or (photo.get("src") or {}).get("large")
        if not src:
            continue
        results.append(Candidate(
            url=src, source="pexels",
            license="Pexels License (free for commercial use, no attribution required)",
            credit=(photo.get("photographer") or "Pexels")[:200],
            page=photo.get("url"),
            width=photo.get("width"), height=photo.get("height"),
        ))
    return results


def pixabay_search(query: str, limit: int = 6) -> list[Candidate]:
    key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not key:
        return []
    with httpx.Client(timeout=15.0, headers={"User-Agent": USER_AGENT}) as client:
        response = client.get(PIXABAY_API, params={
            "key": key, "q": query, "image_type": "photo",
            "orientation": "horizontal", "per_page": max(3, limit), "safesearch": "true",
        })
        response.raise_for_status()
        payload = response.json()
    results = []
    for hit in payload.get("hits", []):
        url = hit.get("largeImageURL") or hit.get("webformatURL")
        if not url:
            continue
        results.append(Candidate(
            url=url, source="pixabay",
            license="Pixabay Content License (free for commercial use)",
            credit=(hit.get("user") or "Pixabay")[:200],
            page=hit.get("pageURL"),
            width=hit.get("imageWidth"), height=hit.get("imageHeight"),
        ))
    return results


def huggingface_image(prompt: str, model: str | None = None) -> list[Candidate]:
    """Hosted diffusion via the free inference API (only when HF_TOKEN is set)."""
    token = os.getenv("HF_TOKEN", "").strip()
    if not token:
        return []
    model = model or str(get_setting("hf_image_model", "black-forest-labs/FLUX.1-schnell"))
    try:
        with httpx.Client(timeout=90.0, headers={"User-Agent": USER_AGENT}) as client:
            response = client.post(
                HF_IMAGE_API.format(model=model),
                headers={"Authorization": f"Bearer {token}", "Accept": "image/png"},
                json={"inputs": prompt, "options": {"wait_for_model": True}},
            )
        content_type = response.headers.get("content-type", "")
        if response.status_code != 200 or not content_type.startswith("image"):
            log.warning("Hugging Face image request failed: %s %s",
                        response.status_code, response.text[:160])
            return []
        return [Candidate(
            url=None, source="huggingface", data=response.content,
            license=f"AI generated with {model} (license of the model applies)",
            credit=f"Hugging Face Inference API - {model}",
        )]
    except Exception as exc:  # noqa: BLE001
        log.warning("Hugging Face image provider unavailable: %s", exc)
        return []


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------
def provider_status() -> dict[str, Any]:
    return {
        "wikimedia": {
            "available": bool(get_setting("use_wikimedia", True)),
            "requires_key": False,
            "detail": "Wikimedia Commons - keyless, licence recorded per file",
        },
        "openverse": {
            "available": bool(get_setting("use_openverse", True)),
            "requires_key": False,
            "detail": "Openverse - keyless CC image search across many archives",
        },
        "pexels": {
            "available": bool(os.getenv("PEXELS_API_KEY")),
            "requires_key": True,
            "detail": "Pexels - free tier, set PEXELS_API_KEY to enable",
        },
        "pixabay": {
            "available": bool(os.getenv("PIXABAY_API_KEY")),
            "requires_key": True,
            "detail": "Pixabay - free tier, set PIXABAY_API_KEY to enable",
        },
        "huggingface": {
            "available": bool(os.getenv("HF_TOKEN")),
            "requires_key": True,
            "detail": "Hosted text-to-image - set HF_TOKEN; may be rate limited or unavailable",
        },
        "local": {
            "available": True,
            "requires_key": False,
            "detail": "Pillow cinematic art - offline fallback, always available",
        },
    }


def search_providers(query: str, limit: int = 6, allow_ai: bool = False) -> list[Candidate]:
    """Query the enabled providers in preference order."""
    candidates: list[Candidate] = []
    errors: list[str] = []

    if get_setting("use_wikimedia", True):
        try:
            candidates.extend(wikimedia_search(query, limit))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"wikimedia: {exc}")
    if get_setting("use_openverse", True):
        try:
            candidates.extend(openverse_search(query, limit))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"openverse: {exc}")
    if os.getenv("PEXELS_API_KEY"):
        try:
            candidates.extend(pexels_search(query, limit))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"pexels: {exc}")
    if os.getenv("PIXABAY_API_KEY"):
        try:
            candidates.extend(pixabay_search(query, limit))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"pixabay: {exc}")
    if allow_ai and os.getenv("HF_TOKEN"):
        try:
            candidates.extend(huggingface_image(query))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"huggingface: {exc}")

    if errors:
        log.info("Provider errors (falling back): %s", "; ".join(errors))
    return candidates


def _throttle() -> None:
    import time

    elapsed = time.monotonic() - _last_request[0]
    if elapsed < _MIN_INTERVAL:
        time.sleep(_MIN_INTERVAL - elapsed)
    _last_request[0] = time.monotonic()


def download(candidate: Candidate, destination: Path, retries: int = 2) -> Path:
    """Persist a candidate to disk (in-memory copy for AI images).

    Rate limits (429) are retried with backoff instead of silently discarding a
    perfectly good image; other errors propagate so the caller can fall back.
    """
    import time

    destination.parent.mkdir(parents=True, exist_ok=True)
    if candidate.data is not None:
        target = destination.with_suffix(".png")
        target.write_bytes(candidate.data)
        return target
    if not candidate.url:
        raise ValueError("Candidate has no URL and no data")

    last_error: Exception | None = None
    for attempt in range(retries + 1):
        _throttle()
        try:
            with httpx.Client(timeout=60.0, follow_redirects=True,
                              headers={"User-Agent": USER_AGENT}) as client:
                response = client.get(candidate.url)
            if response.status_code == 429:
                wait = float(response.headers.get("retry-after") or (1.5 * (attempt + 1)))
                log.info("Rate limited by %s, retrying in %.1fs", candidate.source, wait)
                time.sleep(min(8.0, wait))
                continue
            response.raise_for_status()
            destination.write_bytes(response.content)
            return destination
        except Exception as exc:  # noqa: BLE001 - retried, then surfaced
            last_error = exc
            time.sleep(0.4 * (attempt + 1))
    raise RuntimeError(f"Download failed for {candidate.source}: {last_error}")


def image_file_for(project_id: int, scene_no: int, shot_no: int, source: str) -> Path:
    directory = project_dir(project_id) / "images"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"scene_{scene_no:02d}_shot_{shot_no:02d}_{source}.jpg"

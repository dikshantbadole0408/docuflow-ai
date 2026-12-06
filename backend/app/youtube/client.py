"""YouTube channel integration (YouTube Data API v3 + OAuth 2.0).

Entirely optional: the module degrades cleanly when the Google libraries are not
installed or credentials are missing. Tokens are encrypted at rest with a local
Fernet key and never leave the backend.
"""
from __future__ import annotations

import json
import os
import secrets
import time
from pathlib import Path
from typing import Any

from ..core.config import STORAGE_DIR
from ..core.db import execute, log_activity, query_all, query_one, utcnow
from ..core.logging import get_logger
from ..core.security import read_secret_json, write_secret_json

log = get_logger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
TOKEN_DIR = STORAGE_DIR / "youtube"
STATE_TTL = 900  # 15 minutes

_PENDING_STATES: dict[str, float] = {}


class YouTubeError(RuntimeError):
    pass


def config() -> dict[str, Any]:
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "").strip() or "http://127.0.0.1:8000/api/youtube/callback"
    return {
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "configured": bool(client_id and client_secret),
    }


def libraries_installed() -> bool:
    try:
        import google_auth_oauthlib.flow  # noqa: F401
        import googleapiclient.discovery  # noqa: F401

        return True
    except Exception:  # noqa: BLE001
        return False


def account() -> dict[str, Any] | None:
    row = query_one("SELECT * FROM youtube_accounts ORDER BY id DESC LIMIT 1")
    if not row:
        return None
    row["token_exists"] = bool(row.get("token_path") and Path(row["token_path"]).exists())
    return row


def status() -> dict[str, Any]:
    cfg = config()
    acct = account()
    return {
        "configured": cfg["configured"],
        "libraries_installed": libraries_installed(),
        "connected": bool(acct and acct.get("token_exists")),
        "channel": {
            "id": acct["channel_id"],
            "title": acct["channel_title"],
            "thumbnail": acct.get("channel_thumbnail"),
        } if acct else None,
        "redirect_uri": cfg["redirect_uri"],
        "quota_note": (
            "YouTube Data API gives 10,000 quota units per day by default. "
            "A single video upload costs about 1,600 units, so expect roughly "
            "6 uploads per day before the quota resets at midnight Pacific Time."
        ),
        "setup_steps": [
            "Create a project at console.cloud.google.com",
            "Enable 'YouTube Data API v3'",
            "Create OAuth 2.0 credentials of type 'Desktop app'",
            "Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to .env",
            f"Add {cfg['redirect_uri']} as an authorised redirect URI",
            "Restart the backend, then click Connect channel",
        ],
    }


def _client_config() -> dict[str, Any]:
    cfg = config()
    return {
        "web": {
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [cfg["redirect_uri"]],
        }
    }


def authorization_url() -> dict[str, str]:
    if not libraries_installed():
        raise YouTubeError(
            "Google API libraries are not installed. Run: "
            "pip install -r backend/requirements-youtube.txt"
        )
    cfg = config()
    if not cfg["configured"]:
        raise YouTubeError(
            "YouTube is not configured yet. Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to .env."
        )

    from google_auth_oauthlib.flow import Flow

    flow = Flow.from_client_config(_client_config(), scopes=SCOPES,
                                   redirect_uri=cfg["redirect_uri"])
    state = secrets.token_urlsafe(24)
    _PENDING_STATES[state] = time.time() + STATE_TTL
    url, _ = flow.authorization_url(
        access_type="offline", include_granted_scopes="true",
        prompt="consent", state=state,
    )
    return {"authorization_url": url, "state": state}


def _cleanup_states() -> None:
    now = time.time()
    for state, expiry in list(_PENDING_STATES.items()):
        if expiry < now:
            _PENDING_STATES.pop(state, None)


def complete_oauth(code: str, state: str) -> dict[str, Any]:
    _cleanup_states()
    if state not in _PENDING_STATES:
        raise YouTubeError("This authorisation link has expired. Start the connection again.")

    from google_auth_oauthlib.flow import Flow

    cfg = config()
    flow = Flow.from_client_config(_client_config(), scopes=SCOPES,
                                   redirect_uri=cfg["redirect_uri"])
    flow.fetch_token(code=code)
    credentials = flow.credentials
    _PENDING_STATES.pop(state, None)

    from googleapiclient.discovery import build

    youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    response = youtube.channels().list(part="snippet", mine=True).execute()
    items = response.get("items") or []
    if not items:
        raise YouTubeError(
            "Authorisation succeeded but the Google account has no YouTube channel. "
            "Create a channel first, then connect again."
        )
    channel = items[0]
    channel_id = channel["id"]
    title = channel["snippet"]["title"]
    thumbnail = (channel["snippet"].get("thumbnails", {}).get("default") or {}).get("url")

    TOKEN_DIR.mkdir(parents=True, exist_ok=True)
    token_path = TOKEN_DIR / f"token_{channel_id}.enc"
    write_secret_json(token_path, credentials.to_json())

    execute("DELETE FROM youtube_accounts")
    now = utcnow()
    execute(
        "INSERT INTO youtube_accounts(channel_id, channel_title, channel_thumbnail, token_path,"
        " scopes, created_at, updated_at) VALUES(?,?,?,?,?,?,?)",
        (channel_id, title, thumbnail, str(token_path), " ".join(SCOPES), now, now),
    )
    log_activity(f"YouTube channel connected: {title}", "youtube")
    return {"channel_id": channel_id, "channel_title": title}


def disconnect() -> None:
    acct = account()
    if acct and acct.get("token_path"):
        Path(acct["token_path"]).unlink(missing_ok=True)
    execute("DELETE FROM youtube_accounts")
    log_activity("YouTube channel disconnected", "youtube")


def _credentials():
    acct = account()
    if not acct or not acct.get("token_exists"):
        raise YouTubeError("No YouTube channel is connected.")
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    data = json.loads(read_secret_json(Path(acct["token_path"])))
    creds = Credentials.from_authorized_user_info(data, SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        write_secret_json(Path(acct["token_path"]), creds.to_json())
    return creds


def upload_video(project: dict[str, Any], video_path: Path, options: dict[str, Any],
                 upload_id: int) -> dict[str, Any]:
    """Resumable upload with progress written to youtube_uploads."""
    if not options.get("approved"):
        raise YouTubeError(
            "Publishing requires explicit approval. Tick 'I approve this upload' first."
        )
    if not video_path.exists():
        raise YouTubeError("Rendered MP4 not found. Render the documentary first.")
    if not libraries_installed():
        raise YouTubeError(
            "Google API libraries are not installed. Run: "
            "pip install -r backend/requirements-youtube.txt"
        )

    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds = _credentials()
    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)

    body = {
        "snippet": {
            "title": (options.get("title") or project["title"])[:100],
            "description": (options.get("description") or "")[:4900],
            "tags": options.get("tags") or [],
            "categoryId": str(options.get("category_id") or "27"),
            "defaultLanguage": "hi" if project["language"] == "hi" else "en",
        },
        "status": {
            "privacyStatus": options.get("privacy") or "private",
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(video_path), chunksize=4 * 1024 * 1024, resumable=True,
                            mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    attempt = 0
    while response is None:
        attempt += 1
        try:
            progress, response = request.next_chunk()
            if progress:
                pct = int(progress.progress() * 100)
                execute(
                    "UPDATE youtube_uploads SET status=?, message=?, updated_at=? WHERE id=?",
                    ("uploading", f"Uploading… {pct}%", utcnow(), upload_id),
                )
        except Exception as exc:  # noqa: BLE001 - retry transient upload errors
            log.warning("Upload chunk failed (attempt %s): %s", attempt, exc)
            if attempt >= 5:
                raise YouTubeError(f"Upload failed after {attempt} attempts: {exc}") from exc
            time.sleep(min(30, 2 ** attempt))

    video_id = response.get("id")
    url = f"https://www.youtube.com/watch?v={video_id}" if video_id else None

    # thumbnail (best effort; can require a verified channel)
    thumbnail_note = ""
    thumb = query_one(
        "SELECT path FROM thumbnails WHERE project_id = ? ORDER BY id DESC LIMIT 1",
        (int(project["id"]),),
    )
    if thumb and thumb.get("path") and Path(thumb["path"]).exists():
        try:
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(thumb["path"], mimetype="image/jpeg"),
            ).execute()
            thumbnail_note = " Thumbnail uploaded."
        except Exception as exc:  # noqa: BLE001
            thumbnail_note = f" Thumbnail not set ({str(exc)[:120]})."
            log.warning("Thumbnail upload failed: %s", exc)

    execute(
        "UPDATE youtube_uploads SET video_id=?, video_url=?, status=?, message=?, updated_at=?"
        " WHERE id=?",
        (video_id, url, "completed", f"Published as {options.get('privacy', 'private')}.{thumbnail_note}",
         utcnow(), upload_id),
    )
    execute("UPDATE projects SET status='published', updated_at=? WHERE id=?",
            (utcnow(), int(project["id"])))
    log_activity(f"Uploaded to YouTube: {url or video_id}", "youtube", int(project["id"]))
    return {"video_id": video_id, "video_url": url, "privacy": options.get("privacy")}


def create_upload_record(project: dict[str, Any], options: dict[str, Any]) -> int:
    now = utcnow()
    return execute(
        "INSERT INTO youtube_uploads(project_id, title, privacy, status, message, approved,"
        " created_at, updated_at) VALUES(?,?,?,?,?,?,?,?)",
        (int(project["id"]), (options.get("title") or project["title"])[:200],
         options.get("privacy") or "private", "pending", "Waiting for approval",
         1 if options.get("approved") else 0, now, now),
    )


def uploads(project_id: int) -> list[dict[str, Any]]:
    return query_all(
        "SELECT * FROM youtube_uploads WHERE project_id = ? ORDER BY id DESC", (project_id,)
    )

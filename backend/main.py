"""DocuFlow AI - FastAPI application entry point.

Run from the project root:
    uvicorn backend.main:app --reload --port 8000
or from the backend folder:
    uvicorn main:app --reload --port 8000
"""
from __future__ import annotations

import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import api_router
from app.core.config import (
    APP_NAME,
    APP_VERSION,
    EXPORTS_DIR,
    FFMPEG_BIN,
    FFPROBE_BIN,
    MEDIA_DIR,
    MUSIC_DIR,
    PROJECTS_DIR,
    ROOT_DIR,
    STORAGE_DIR,
    TEMP_DIR,
    THUMBNAILS_DIR,
    UPLOADS_DIR,
    VOICE_DIR,
    ensure_dirs,
)
from app.core.db import init_db
from app.core.files import PUBLIC_FOLDERS
from app.core.logging import get_logger, setup_logging
from app.core.security import ValidationError

log = get_logger("docuflow.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    ensure_dirs()
    init_db()
    log.info("%s v%s starting", APP_NAME, APP_VERSION)
    if FFMPEG_BIN and FFPROBE_BIN:
        log.info("FFmpeg: %s", FFMPEG_BIN)
    else:
        log.warning("FFmpeg not found - rendering will be unavailable until it is installed")
    log.info("Storage: %s", STORAGE_DIR)
    yield
    log.info("%s shutting down", APP_NAME)


app = FastAPI(
    title=f"{APP_NAME} API",
    version=APP_VERSION,
    description="Automated YouTube documentary production: research → script → scenes → voice → "
                "visuals → subtitles → music → MP4 → SEO → YouTube.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173", "http://127.0.0.1:5173",
        "http://localhost:3000", "http://127.0.0.1:3000",
    ],
    allow_origin_regex=r"https?://([a-z0-9-]+\.)*(style\.dev|agent37\.app|localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def timing_middleware(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed = (time.perf_counter() - started) * 1000
    if request.url.path.startswith("/api") and elapsed > 1200:
        log.info("SLOW %s %s %.0fms", request.method, request.url.path, elapsed)
    response.headers["X-Process-Time"] = f"{elapsed:.0f}ms"
    return response


@app.exception_handler(ValidationError)
async def validation_error_handler(request: Request, exc: ValidationError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(RuntimeError)
async def runtime_error_handler(request: Request, exc: RuntimeError):
    log.warning("Runtime error on %s: %s", request.url.path, exc)
    return JSONResponse(status_code=400, content={"detail": str(exc)})


app.include_router(api_router)


@app.get("/api/health", tags=["system"])
def health() -> dict:
    return {
        "status": "ok",
        "app": APP_NAME,
        "version": APP_VERSION,
        "ffmpeg": bool(FFMPEG_BIN),
        "ffprobe": bool(FFPROBE_BIN),
        "storage": str(STORAGE_DIR),
    }


# --------------------------------------------------------------------------
# Static media (only the public media folders - never the database or keys)
# --------------------------------------------------------------------------
ensure_dirs()
_STATIC_MOUNTS = {
    "projects": PROJECTS_DIR,
    "exports": EXPORTS_DIR,
    "thumbnails": THUMBNAILS_DIR,
    "voiceovers": VOICE_DIR,
    "music": MUSIC_DIR,
    "media": MEDIA_DIR,
    "uploads": UPLOADS_DIR,
}
for name, directory in _STATIC_MOUNTS.items():
    if name in PUBLIC_FOLDERS:
        app.mount(f"/files/{name}", StaticFiles(directory=str(directory)), name=f"files-{name}")


@app.get("/files/temp/{path:path}", include_in_schema=False)
def deny_temp(path: str):
    return JSONResponse(status_code=403, content={"detail": "Temporary files are not public."})


# --------------------------------------------------------------------------
# Built frontend (optional): `npm run build` then open http://127.0.0.1:8000
# --------------------------------------------------------------------------
DIST_DIR = ROOT_DIR / "frontend" / "dist"
if DIST_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(DIST_DIR / "assets")), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        candidate = DIST_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(DIST_DIR / "index.html")
else:
    @app.get("/", include_in_schema=False)
    def root() -> dict:
        return {
            "message": f"{APP_NAME} backend is running.",
            "frontend": "Start the Vite dev server (npm run dev in frontend/) or build it with npm run build.",
            "docs": "/docs",
        }


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)

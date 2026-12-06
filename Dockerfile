# DocuFlow AI - single-container image (API + built studio UI on one origin).
#
# The image contains Python, the backend and the compiled frontend. It does NOT
# contain Blender, Piper or models: 3D animation and offline voices run on the
# user's own machine (see docs/DEPLOYMENT_PLAN.md). FFmpeg IS included because
# the API needs it for rendering, probing and 2D motion-graphic fallbacks.

# ---------- stage 1: build the studio UI ----------
FROM node:20-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------- stage 2: runtime ----------
FROM python:3.15-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DOCUFLOW_ENV=production \
    DOCUFLOW_STORAGE_DIR=/app/storage \
    PORT=8000

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg curl \
 && rm -rf /var/lib/apt/lists/* \
 && ffmpeg -hide_banner -version | head -1

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/ backend/
COPY --from=web /web/dist frontend/dist/

RUN mkdir -p /app/storage/projects /app/storage/exports /app/storage/logs
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS "http://127.0.0.1:${PORT}/api/health" || exit 1

CMD ["sh", "-c", "uvicorn main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000}"]

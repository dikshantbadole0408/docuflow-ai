# DocuFlow AI — Architecture

This document describes what the code in this repository actually does. It is not a design for a
future version; every component named here exists, and the places where a component is optional or
untested are marked.

- **Runtime:** Python 3.11+ / FastAPI on one origin, React 18 + TypeScript SPA served from the same
  process, SQLite beside the media it indexes, FFmpeg/FFprobe for every frame of video.
- **Model:** single-operator, local-first. There is no authentication and no multi-tenancy.

---

## 1. System context

```mermaid
flowchart LR
    subgraph Browser["Browser — one origin"]
        SPA["React 18 SPA<br/>14 studio screens<br/>src/lib/api.ts"]
    end

    subgraph Host["Operator machine (authoritative install)"]
        API["FastAPI app<br/>backend/main.py"]
        ROUTERS["API routers<br/>app/api/*"]
        ENG["Engines<br/>ai · research · voice · video"]
        SVC["Services<br/>scenes · subtitles · music · visuals<br/>jobs · storage · blender"]
        DB[("SQLite WAL<br/>storage/docuflow.db")]
        FS[["storage/<br/>projects · media · voiceovers<br/>exports · thumbnails · music · temp · logs"]]
        FF["FFmpeg + FFprobe"]
        BL["Blender 3.6+<br/>(optional)"]
        PIP["Piper + .onnx models<br/>(optional)"]
    end

    subgraph External["External, all optional"]
        WIKI["Wikipedia REST /<br/>Wikimedia Commons"]
        EDGE["Edge TTS<br/>(online, keyless)"]
        YT["YouTube Data API v3<br/>(operator OAuth client)"]
    end

    SPA -->|"fetch /api/* · poll 1–2 s"| API
    API --> ROUTERS --> ENG --> SVC
    ROUTERS --> DB
    SVC --> DB
    SVC --> FS
    SVC -->|"subprocess"| FF
    SVC -->|"subprocess, if installed"| BL
    ENG -->|"subprocess, if installed"| PIP
    ENG -->|"HTTPS"| WIKI
    ENG -->|"WSS"| EDGE
    ROUTERS -->|"OAuth 2.0 + resumable upload"| YT
    API -->|"serves frontend/dist"| SPA
```

Why one origin: the API returns media URLs rooted at `/files/...` on its own host
(`app/core/files.py::to_url`). Serving the UI from a different origin would break every thumbnail,
waveform and MP4 preview unless a proxy were added, so the backend serves `frontend/dist` when it
exists and both run on one port.

---

## 2. Module map

```mermaid
flowchart TD
    MAIN["main.py<br/>app factory · static mounts · SPA fallback · /api/health"]

    subgraph API["app/api — one router per module"]
        P[projects] --- R[research] --- S[scripts] --- SC[scenes]
        V[voice] --- M[media] --- SUB[subtitles] --- VID[video/render]
        TH[thumbnail] --- SEO[seo] --- YTUB[youtube] --- SET[settings]
        ANI[animation] --- DASH[dashboard]
    end

    subgraph CORE["app/core"]
        CFG[config] --- DBC[db + migrations] --- SEC[security: safe_join / safe_filename]
        FILES[files: /files URLs] --- LOG[logging] --- UTIL[utils]
    end

    subgraph PIPE["Pipeline engines"]
        RES[research_engine<br/>Wikipedia · Wikimedia] --> SCR[ai_engine<br/>script_engine · text_bank · llm]
        SCR --> SCN[services/scenes]
        SCN --> VOI[voice_engine<br/>edge · piper · espeak]
        SCN --> VIS[services/visuals<br/>wikimedia · generated · upload]
        VOI --> SUBE[services/subtitles<br/>SRT · VTT · ASS]
        VIS --> REN[video_engine/renderer]
        SUBE --> REN
        REN --> VAL[video_engine/validate<br/>FFprobe checks]
        SCN --> BLE[services/blender_engine<br/>script gen · render job]
        BLE --> REN
    end

    MAIN --> API
    API --> CORE
    API --> PIPE
    AUTO["automation runner<br/>11 stages, background thread"] --> PIPE
```

Every engine is importable and testable without a server; the routers are thin. A stage that needs a
missing binary (Blender, Piper) reports it through `GET /api/settings/environment` and degrades to
its documented fallback instead of failing silently.

---

## 3. Data model

SQLite in WAL mode, one file at `storage/docuflow.db`, created and migrated idempotently by
`app/core/db.py`. Twenty-one tables:

```mermaid
erDiagram
    projects ||--o{ research_sources : has
    projects ||--o{ research_notes : has
    projects ||--o{ scripts : has
    projects ||--o{ scenes : has
    scenes ||--o{ voiceovers : "narrated by"
    projects ||--o{ media_assets : has
    scenes ||--o{ scene_shots : "illustrated by"
    media_assets ||--o{ scene_shots : used_in
    projects ||--o{ subtitles : has
    projects ||--o{ music_assets : has
    projects ||--o{ render_jobs : renders
    render_jobs ||--o{ exports : produces
    projects ||--o{ exports : has
    projects ||--o{ animation_jobs : animates
    projects ||--o{ thumbnails : has
    projects ||--o{ seo_metadata : has
    projects ||--o{ automation_runs : runs
    youtube_accounts ||--o{ youtube_uploads : uploads
    projects ||--o{ youtube_uploads : publishes
    projects {
        int id PK
        text title
        text status
        text language
        int target_seconds
    }
    render_jobs {
        int id PK
        int project_id FK
        text status
        int progress
        text output_path
        text validation
    }
    animation_jobs {
        int id PK
        int project_id FK
        int scene_no
        text status
        text clip_path
    }
    automation_runs {
        int id PK
        int project_id FK
        text status
        text stage
    }
```

`application_settings` holds key/value preferences, `activity_log` feeds the dashboard, and `users`
exists in the schema for a single operator record — **there is no login flow, session or password
check anywhere in the code**, and no endpoint trusts a client-supplied identity.

Media files are never stored in the database as blobs: rows hold paths relative to
`DOCUFLOW_STORAGE_DIR`, which is why the database must live on the same disk as the media.

---

## 4. Production data flow

```mermaid
sequenceDiagram
    autonumber
    actor OP as Operator
    participant UI as React SPA
    participant API as FastAPI
    participant RES as research_engine
    participant SCR as script_engine
    participant TTS as voice_engine
    participant REN as renderer
    participant FF as FFmpeg
    participant DB as SQLite

    OP->>UI: Create project (topic, language, duration)
    UI->>API: POST /api/projects
    API->>DB: insert projects row + storage folders
    UI->>API: POST /api/research/run
    API->>RES: fetch Wikipedia + Wikimedia
    RES->>DB: research_sources (URL, date) + research_notes
    UI->>API: POST /api/scripts/generate
    API->>SCR: budget words from 142/128 wpm
    SCR->>DB: scripts row (EN or HI)
    UI->>API: POST /api/scenes/generate
    API->>DB: scenes rows (order, planned duration)
    UI->>API: POST /api/voice/generate (per scene)
    API->>TTS: synthesize narration
    TTS-->>API: real audio file + measured duration
    API->>DB: voiceovers row; scene duration = measured
    UI->>API: POST /api/video/render
    API->>REN: background thread, render_jobs row
    loop each scene
        REN->>FF: clip with Ken Burns motion + padded narration
    end
    REN->>FF: dissolve clips, concat, mix music, loudnorm, burn subtitles
    REN->>FF: FFprobe validation
    REN->>DB: job status, progress, validation, exports row
    UI->>API: GET /api/render/{job}/status (poll)
    API-->>UI: progress from FFmpeg -progress
    OP->>UI: watch MP4, download, or publish
```

Nothing in that chain requires an API key. The optional upgrades (a local LLM for prose, Pexels or
Pixabay for stock footage, YouTube for publishing) sit behind settings and are absent by default.

---

## 5. Render pipeline in detail

This is the part that has to be exact, because audio and video must stay aligned.

```mermaid
flowchart TD
    START["POST /api/video/render"] --> PRE{"Preflight<br/>FFmpeg present? scenes? project state?"}
    PRE -- no --> ERR["400 with the specific missing requirement"]
    PRE -- yes --> JOB["render_jobs row · worker thread · UI polls"]

    JOB --> PERS["Per scene, in order"]
    PERS --> HASBL{"Blender clip exists?"}
    HASBL -- yes --> CLIP["use the 3D clip"]
    HASBL -- no --> KEN["image → 2× upscale → zoompan (Ken Burns)"]

    KEN --> DUR["trim to narration duration + 0.75 s tail"]
    CLIP --> DUR2["trim to the same planned length"]
    DUR --> MUX["mux padded narration into the clip"]
    DUR2 --> MUX

    MUX --> BOUND{"Scene boundary"}
    BOUND --> DISS["render a short dissolve clip<br/>(xfade is rejected by this FFmpeg build)"]
    DISS --> CONCAT["concat demuxer once<br/>(hard concat as fallback)"]

    CONCAT --> AUDIO["narration placed at absolute positions<br/>adelay + amix normalize=0"]
    AUDIO --> MUSIC["looped music bed at low volume<br/>alimiter + loudnorm I=-16 LUFS"]
    MUSIC --> SUB{"Burn subtitles?"}
    SUB -- yes --> ASS["burn ASS (intro-card offset applied)"]
    SUB -- no --> WM{"Watermark?"}
    ASS --> WM
    WM -- yes --> DRAW["draw overlay"]
    WM -- no --> PROBE["FFprobe validation"]
    DRAW --> PROBE
    PROBE --> DONE["validation stored with the job<br/>exports row · MP4 downloadable"]
```

Three decisions worth knowing, because they are the reason the output is in sync:

1. **No `xfade` between scenes.** This FFmpeg build rejects the intermediate stream with
   *"The inputs needs to be a constant frame rate; current rate of 1/0 is invalid"*. Each boundary is
   rendered as its own short dissolve clip, bodies are trimmed to their exact planned length, and
   everything is joined once with the concat demuxer.
2. **Narration is never crossfaded.** Clips are placed at absolute timeline positions with `adelay`
   and summed with `amix normalize=0`, so no word is clipped at a join.
3. **Durations come from measurement.** Scene length is the measured audio duration, not the planned
   estimate, which is why `docs/TEST_REPORT.md` can cite a 0.1 s drift against the plan.

Validation (`video_engine/validate.py`) is not cosmetic: it re-opens the finished file with FFprobe
and stores container, codec, resolution, frame rate, duration and loudness, and the UI shows the
result next to the player.

---

## 6. Jobs, state and progress

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running: worker thread starts
    running --> running: FFmpeg -progress → percent
    running --> completed: validation passes
    running --> failed: FFmpeg error / validation error
    running --> cancelled: cancel requested
    completed --> [*]
    failed --> [*]: retry creates a new job row
    cancelled --> [*]
```

- `render_jobs`, `animation_jobs` and `automation_runs` are the three durable job tables; a restart
  reconciles rows that were `running` when the process died.
- Progress is parsed from FFmpeg's `-progress` output and from real counters inside the pipeline
  (scenes done, narration files written). No timer fabricates a percentage.
- Transport is **HTTP polling every 1–2 s**. There is no SSE or WebSocket endpoint; that is a design
  choice, not an omission, and it is why Cloudflare Quick Tunnels (which do not proxy SSE) are a
  usable way to expose the studio.

---

## 7. Storage layout

```
storage/
  docuflow.db            SQLite (WAL) + -shm/-wal
  projects/project_000N/ per-project working tree (script, scenes, audio, clips)
  media/                 downloaded or uploaded visual assets
  voiceovers/            narration audio
  exports/               final MP4s
  thumbnails/            1280×720 JPG + PNG
  music/                 synthesised beds
  temp/                  intermediate segments (explicitly NOT publicly mounted)
  logs/                  per-request and per-job logs
  models/piper/          operator-supplied .onnx voices (git-ignored)
```

Only `projects, exports, thumbnails, voiceovers, music, media, uploads` are mounted as public
`/files` folders. `temp/` is denied, and every path is built through `safe_join`, so a crafted
project name or upload name cannot escape `DOCUFLOW_STORAGE_DIR`.

---

## 8. Deployment shapes

```mermaid
flowchart LR
    subgraph A["A · Local studio (authoritative)"]
        PC["Windows PC<br/>uvicorn :8000"] --> LOCAL["http://127.0.0.1:8000"]
    end
    subgraph B["B · Temporary public URL"]
        PC2["same PC"] --> CFD["cloudflared quick tunnel"] --> URLB["https://&lt;random&gt;.trycloudflare.com"]
    end
    subgraph C["C · Always-on shell"]
        GH["GitHub repo"] --> RD["Render free Docker<br/>512 MB · ephemeral disk"] --> URLC["https://docuflow-ai.onrender.com"]
    end
    subgraph D["D · Stable + gated"]
        PC3["same PC"] --> NT["named tunnel"] --> ACCESS["Cloudflare Access policy"] --> URLD["https://studio.example.com"]
    end
```

The full reasoning, verified free-tier numbers and the security boundary are in
[`DEPLOYMENT_PLAN.md`](DEPLOYMENT_PLAN.md). The short version: the production engine needs a real
disk, minutes of CPU and binaries, so the authoritative install is the operator's machine; hosting
is for showing the app, not for storing films.

---

## 9. Where to read next

| Question | Document |
|---|---|
| Is feature X real? | [`FEATURE_STATUS.md`](FEATURE_STATUS.md) |
| What was tested, and what was not? | [`TEST_REPORT.md`](TEST_REPORT.md) |
| Install on Windows, step by step | [`WINDOWS_SETUP.md`](WINDOWS_SETUP.md) |
| Free hosting options and limits | [`DEPLOYMENT_PLAN.md`](DEPLOYMENT_PLAN.md) |
| How to drive every screen | [`USER_GUIDE.md`](USER_GUIDE.md) |

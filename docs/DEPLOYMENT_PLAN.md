# DocuFlow AI — Deployment Plan

**Written:** 2026-12-05
**Free-tier facts checked:** 2026-12-05 against the providers' own documentation (links in §2).
**Rule:** nothing here is deployed until it is tested. This document separates what a provider *offers*, what this repository *contains* for it, and what is still **waiting on the operator**.

---

## 1. What the application actually needs

DocuFlow AI is not a CRUD dashboard with a media button. The production line needs:

| Requirement | Why it cannot be dropped |
|---|---|
| A real filesystem with GBs of space | every scene is an encoded video clip; a 5-minute film is ~50 MB of intermediates and ~25 MB of output |
| FFmpeg + FFprobe binaries | the renderer, the validator and the music synthesis all shell out to them |
| Long-running CPU work (minutes per film) | a render is not a request; it is a job |
| Blender + Piper, optional but essential for 3D and offline voices | hundreds of MB of binaries and models, GPU/CPU heavy |
| A persistent database **next to** the media | SQLite rows point at absolute file paths on the same disk |
| Read/write access with no request timeout | FFmpeg runs for minutes, Blender for longer |

A free serverless platform (Workers, Vercel/Netlify functions, Cloudflare Pages Functions) cannot satisfy the first four. A free 512 MB container can run the API and FFmpeg for short renders, but its disk is **ephemeral**, so it cannot be where projects live.

**Design consequence:** DocuFlow AI is a *local-first studio with optional public exposure*, not a multi-tenant SaaS on free hosting. Everything below follows from that.

---

## 2. Verified free-tier facts (2026-12-05)

### Render — free Docker web service
Source: <https://render.com/docs/free>, <https://render.com/pricing>, <https://render.com/hosting/docker>

| Item | Reality |
|---|---|
| Price | $0 |
| Credit card | **Not required** |
| Compute | 512 MB RAM, 0.1 CPU, 750 instance hours/month per workspace |
| Sleep | spins down after **15 idle minutes**, wakes in ~1 minute, loading page shown |
| Filesystem | **ephemeral** — "any changes to its local filesystem are lost" on spin-down/redeploy |
| Persistent disk | paid plans only |
| Bandwidth | 5 GB/month (exceeding it suspends services when no card is on file) |
| Build minutes | 500/month |
| Docker | supported (Dockerfile or prebuilt image) |
| Render's own warning | "Do not use them for production applications" |

### Cloudflare Quick Tunnel
Source: <https://developers.cloudflare.com/tunnel/get-started/quick-tunnels>

| Item | Reality |
|---|---|
| Price | $0, **no Cloudflare account or domain needed** |
| How | `cloudflared tunnel --url http://127.0.0.1:8000` |
| URL | random `https://<words>.trycloudflare.com`, changes every run |
| Concurrency | up to 200 in-flight requests, then HTTP 429 |
| SSE | **not supported** (DocuFlow polls, so this does not matter) |
| Uptime | no guarantee; Cloudflare calls it "for testing and development" |
| Stops | when the cloudflared process stops |
| Access control | optional `--allowed-mail` email gate |

### Cloudflare Tunnel (named)
Source: <https://developers.cloudflare.com/tunnel> — available on all plans, 1,000 tunnels per account, needs a Cloudflare account and a domain you control. This is the stable-hostname option and it is what makes Cloudflare Access (free tier) possible in front of the studio.

### Cloudflare Pages (static only)
Source: <https://developers.cloudflare.com/pages/platform/limits>

500 builds/month, 1 concurrent, 20-minute build timeout, 20,000 files, 25 MiB per file, free unlimited static bandwidth, 100 custom domains.

> **Why Pages is not used for the UI by itself:** the API returns media URLs rooted at `/files/...` on the same origin (`backend/app/core/files.py::to_url`). Splitting the UI onto Pages would break every thumbnail, waveform and MP4 preview unless a proxy is added. Serving UI + API from the one FastAPI origin is simpler and is what both modes below do.

### Not selected, and why

| Option | Reason |
|---|---|
| Vercel / Netlify functions | 10 s–60 s execution limits, no binaries, no long FFmpeg job |
| Supabase free Postgres | would require rewriting the SQLite data layer; the DB must sit next to the media anyway |
| Render free Postgres | expires 30 days after creation |
| Oracle Always Free VM | free but requires card verification for the account |
| Fly.io / Railway | card required for sustained use |
| Hugging Face Spaces | 50 GB disk but sleeps and is public by default; no auth story here |

---

## 3. The three deployment modes

### Mode A — Local studio (authoritative, full features)

```
Windows PC ── uvicorn :8000 ── SQLite + media on D:\DocuFlowAI\storage
                     └── FFmpeg, Blender, Piper on the same machine
```

This is the mode that renders real films. No hosting, no limits, nothing leaves the machine except research requests and Edge TTS (or nothing at all with Piper).

### Mode B — Public HTTPS access to your own studio (free, no account)

```
Internet ── https://<random>.trycloudflare.com ──► cloudflared ──► 127.0.0.1:8000 (your PC)
```

```powershell
cd D:\DocuFlowAI
.\.venv\Scripts\Activate.ps1
cd frontend ; npm run build ; cd ..
cd backend  ; uvicorn main:app --port 8000
# second terminal:
.\scripts\tunnel.ps1
```

- Serves the **built UI and the API from one origin**, so no CORS and no proxy config.
- Real database, real renders, real MP4 downloads — because it is your PC answering.
- The URL is public to anyone who has it; treat it as a secret, or use `--allowed-mail you@example.com`.
- It stops when you close cloudflared or shut the PC.
- Anything that is still running (a render) is batch-visible: the URL dies but the job keeps writing to disk.

### Mode C — Always-on public shell on Render (free, ephemeral)

```
GitHub ──► Render (Dockerfile) ──► https://docuflow-ai.onrender.com
```

Use it to show the studio, the API docs and the workflow to someone when your PC is off.
**What it is not:** permanent storage. Projects, media and settings live on the container disk and are lost when it restarts (Render says so explicitly). Do not treat Mode C as the place where films live.

Deploy:

1. Push this repository to GitHub (already done — see `docs/AI_WORK_LOG.md`).
2. <https://dashboard.render.com> → **New → Blueprint** → select the repository → **Apply**.
3. Render reads `render.yaml`, builds `Dockerfile`, and health-checks `/api/health`.
4. The public URL is shown on the service page. First request after idle takes ~1 minute.

Environment variables are declared in `render.yaml`; nothing secret is needed for the core pipeline. Optional providers (LLM key, Pexels/Pixabay) are added in **Dashboard → Environment** and never in the repository.

### Mode D — Optional: named tunnel + Cloudflare Access

Only if you own a domain: create a named tunnel, point `studio.yourdomain.com` at `http://127.0.0.1:8000`, then put a Cloudflare Access policy (free for up to 50 users) in front of it. This gives a stable hostname and a real login gate without writing auth into the app. Not configured here: it needs your domain and account.

---

## 4. Security model — honest statement

| Boundary | What protects it |
|---|---|
| Repository | `.env` is git-ignored; `.env.example` holds names only; no key is ever committed; YouTube tokens encrypted at rest with a local Fernet key (`storage/.secret_key`, mode 600) |
| Public exposure | The app has **no built-in login**. Mode B/D exposure means "whoever holds the URL can use your studio". Close the tunnel when done; use `--allowed-mail` or Cloudflare Access for anything longer than a demo |
| Local files | Only `storage/{projects,exports,thumbnails,voiceovers,music,media,uploads}` are mounted; `temp/` is explicitly denied; `POST /api/render/{job}/open-folder` refuses non-loopback callers |
| Uploads | Extension + size allow-list (`DOCUFLOW_MAX_UPLOAD_MB`), streamed to temp, traversal-guarded paths |
| Secrets in CI | GitHub Actions runs tests and a build only. No deployment keys, no provider tokens, no `.env` |

**What I did not do:** I did not add fake authentication, and I did not claim the hosted instance is multi-user. Adding real auth is a project of its own; the tunnel boundary is the honest free option.

---

## 5. Free-tier limits you will actually hit

| Limit | Effect | Mitigation |
|---|---|---|
| Render sleeps after 15 min | first visit takes ~1 min | keep the UI local (Mode A/B) for real work |
| Render disk is ephemeral | projects vanish on restart | Mode A is authoritative; export MP4s to disk |
| Render 5 GB bandwidth/month | large MP4 downloads can exhaust it | download from the local instance |
| Render 512 MB RAM | 1080p renders may be OOM-killed | use 720p, or render locally |
| Quick tunnel random host + no uptime | links change | named tunnel (Mode D) for stability |
| Cloudflare Pages 25 MiB/file | 5-minute films exceed a single-file limit | not used for media |
| Edge TTS needs internet | offline narration needs Piper | install Piper models (`WINDOWS_SETUP.md` §5) |
| YouTube quota 10,000 units/day | ~6 uploads/day | batch uploads |

---

## 6. Remaining operator actions

These are the only steps that cannot be done from this workspace, because they need your account or your PC:

1. **Render (Mode C, permanent URL):** approve Render's access to your GitHub account, then New → Blueprint → apply this repo. Nothing to type: `render.yaml` carries the settings.
2. **Public studio (Mode B, full features now):** on your Windows PC run `scripts\tunnel.ps1` after the backend is up, and share the printed `https://….trycloudflare.com` URL.
3. **Optional:** Google Cloud OAuth client for YouTube upload, black box LLM/GPT-4o, Pexels/Pixabay keys — all in `.env` on your machine, never in the repo.

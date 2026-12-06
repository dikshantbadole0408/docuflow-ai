# DocuFlow AI — Windows Setup Guide

Target machine: Windows 10/11, 8 GB RAM, integrated graphics. Storage on `D:`.
Everything below is free. Nothing needs a credit card, an API key or an account except
optional extras that are marked as such.

---

## 1. Install the three prerequisites

### Python 3.11 or newer
```powershell
winget install --id Python.Python.3.12 -e
python --version      # must print 3.11+ ; reopen the terminal after installing
```

### Node.js 20 or newer
```powershell
winget install --id OpenJS.NodeJS.LTS -e
node --version
npm --version
```

### FFmpeg + FFprobe (required for any render)
```powershell
winget install --id Gyan.FFmpeg -e
ffmpeg -version
ffprobe -version
```
If `winget` is unavailable, download the "essentials" build from
<https://www.gyan.dev/ffmpeg/builds/>, extract it to `D:\ffmpeg`, and add `D:\ffmpeg\bin`
to PATH. Verify by opening a **new** terminal and running `ffmpeg -version`.

---

## 2. Get the code

```powershell
mkdir D:\DocuFlowAI
cd D:\DocuFlowAI
git clone https://github.com/dikshantbadole0408/docuflow-ai.git .
```

## 3. Python environment and dependencies

```powershell
cd D:\DocuFlowAI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```
If PowerShell blocks the activation script:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

## 4. Configure storage so C: never fills up

```powershell
Copy-Item .env.example .env
notepad .env
```

Minimum for this machine:

```ini
DOCUFLOW_STORAGE_DIR=D:/DocuFlowAI/storage
FFMPEG_PATH=D:/ffmpeg/bin/ffmpeg.exe
FFPROBE_PATH=D:/ffmpeg/bin/ffprobe.exe
DOCUFLOW_TTS_PROVIDER=edge
```

`D:\DocuFlowAI\storage` will hold the database, every clip, every MP4 and the logs.
Without `DOCUFLOW_STORAGE_DIR` the app already prefers `D:/DocuFlowAI/storage` on Windows
when a `D:` drive exists, but setting it explicitly is safer.

## 5. Optional: Piper (offline neural voices)

Piper gives fully local narration in English and Hindi with no internet.

1. Download the Windows build from <https://github.com/rhasspy/piper/releases>
   (the `piper_windows_amd64.zip` asset), extract to `D:\piper`.
2. Create `D:\DocuFlowAI\storage\models\piper` and put voice models there. Each voice needs
   **two** files: `en_US-lessac-medium.onnx` and `en_US-lessac-medium.onnx.json`
   (models: <https://huggingface.co/rhasspy/piper-voices>).
   Suggested voices: `en_US-lessac-medium` (English, male-ish neutral),
   `hi_IN-pratham-medium` (Hindi).
3. In `.env`:
   ```ini
   DOCUFLOW_TTS_PROVIDER=piper
   PIPER_PATH=D:/piper/piper.exe
   DOCUFLOW_PIPER_MODELS=D:/DocuFlowAI/storage/models/piper
   ```
4. Settings → Voice engine must list Piper as **available** and show the model count.
   Only models that physically exist are offered — the app never invents a voice.

If a language has no model, DocuFlow falls back to Edge TTS for that language and says so.

## 6. Optional: Blender (3D animation)

1. Install Blender 3.6 or newer (4.x is fine): <https://www.blender.org/download/>
2. Either add it to PATH, or in `.env`:
   ```ini
   BLENDER_PATH=C:/Program Files/Blender Foundation/Blender 4.2/blender.exe
   ```
   (Quote the path if it contains spaces when setting it by hand; inside `.env` no quotes
   are needed.)
3. Restart the backend. Animation Studio shows the detected version, otherwise it explains
   that Blender was not found and 2D motion graphics will be used.

**First render is a real test:** pick a project → Blender Animation → Render scene. The
first run compiles the procedural scene and may take several minutes on integrated
graphics. The job progress is read from Blender's own output, and the finished clip path is
shown under the scene. If Blender fails, the log tail is displayed and the scene keeps using
the 2D fallback — a failed 3D render never destroys an existing film.

## 7. Optional: richer writing (local LLM)

Install Ollama (<https://ollama.com>) and pull a model, then in `.env`:

```ini
DOCUFLOW_LLM_PROVIDER=ollama
DOCUFLOW_LLM_BASE_URL=http://127.0.0.1:11434/v1
DOCUFLOW_LLM_MODEL=llama3.2
```

Nothing breaks without it: the built-in writer is deterministic and never invents facts.

## 8. Start the studio

```powershell
.\scripts\dev.ps1
```
That opens the backend on <http://127.0.0.1:8000> and the UI on
<http://localhost:3000>. API docs: <http://127.0.0.1:8000/docs>.

The UI port is the Vite dev-server port from `PORT` (default 3000, proxying `/api` to 8000).

Single-port production mode:

```powershell
cd D:\DocuFlowAI\frontend ; npm install ; npm run build ; cd ..
cd D:\DocuFlowAI\backend  ; uvicorn main:app --port 8000
```
Then <http://127.0.0.1:8000> is the whole application.

## 9. Share it temporarily (free, no account)

```powershell
.\scripts\tunnel.ps1
```
Requires `cloudflared` (<https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/>,
or `winget install --id Cloudflare.cloudflared -e`). It prints a
`https://<words>.trycloudflare.com` URL that anyone can open while the window stays open.
Read `docs/DEPLOYMENT_PLAN.md` §4 before leaving it running: the studio has no login.

## 10. Verify the install (5 minutes)

| Check | Where | Pass looks like |
|---|---|---|
| Backend up | <http://127.0.0.1:8000/api/health> | JSON with `"status": "ok"`, `ffmpeg: true` |
| Engine report | Settings → Environment | FFmpeg + FFprobe paths, Blender version (or "not found"), TTS providers |
| Project create | New Documentary | Project appears on the Dashboard with status `draft` |
| Research | Research Studio → Run | Sources with URLs and notes appear (needs internet) |
| Script | Script Editor → Generate | Sections + scene narration, editable |
| Narration | Voice Studio → Generate | Real audio, duration shown per scene |
| Subtitle | Subtitle Editor → Generate | Cues with timestamps; `Export SRT` downloads a file |
| Blender | Animation Studio → Render scene | Version banner, then a job that ends `done` with a clip path |
| Render | Export & Publishing → Render | Progress %, then an MP4 that plays in the page and downloads |
| Validation | after render | 1280×720, h264/aac, duration within ~1 s of the plan |

## 11. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `FFmpeg not found` | not on PATH / wrong path in `.env` | run `ffmpeg -version` in a new terminal; set `FFMPEG_PATH`/`FFPROBE_PATH` |
| `Address already in use` | port 8000/3000 busy | `Get-NetTCPConnection -LocalPort 8000` then stop that PID, or use `--port 8001` |
| Renders very slow | 1080p on integrated graphics | switch project resolution to 720p, keep `render_preset=veryfast` |
| Blender render fails instantly | path with spaces, or Blender < 3.6 | set `BLENDER_PATH` to the exact `.exe`, update Blender |
| Piper silent / not offered | missing `.onnx` **or** `.onnx.json` | both files must sit in `DOCUFLOW_PIPER_MODELS` |
| Scene audio shorter than video | narration re-measured after a speed change | Voice Studio → regenerate that scene, then re-plan scenes |
| C: drive filling | storage still pointing at the repo | set `DOCUFLOW_STORAGE_DIR=D:/DocuFlowAI/storage` and move the folder |
| `pip install` fails on cryptography | no wheel for the Python version | use Python 3.11/3.12 (3.13 may lack wheels) |
| UI shows 404 for `/files/...` | old video deleted from disk | re-render or re-generate the asset; the library hides missing files |

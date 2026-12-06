# Security Policy

DocuFlow AI runs a production pipeline that shells out to FFmpeg, accepts file uploads and can be
exposed to the internet through a tunnel. Security reports about it are welcome and taken
seriously.

## Supported versions

| Version | Supported |
|---|---|
| `1.0.x` (current `main`) | Yes |
| Anything older | No — please reproduce on `main` first |

## How to report a vulnerability

**Do not open a public issue for a security problem.**

1. Go to the repository's **Security** tab → **Advisories** → **Report a vulnerability**.
   (<https://github.com/dikshantbadole0408/docuflow-ai/security/advisories/new>)
2. Include: affected version or commit, the exact request/steps, what an attacker gains, and any
   proof-of-concept. Redact your own API keys and tokens.

GitHub private advisories are the only supported channel — this project has no security email
address and will not invent one.

**Response expectation:** this is a single-maintainer project. Acknowledgement within about a
week and a fix when one is possible is the honest commitment; there is no paid SLA.

## Scope

In scope, because the code exists in this repository:

| Area | Examples of valid reports |
|---|---|
| Path traversal | Escaping `DOCUFLOW_STORAGE_DIR` through a project name, media filename or upload name (`core/security.py::safe_join`) |
| Arbitrary file read/write | Any endpoint that returns or writes a path outside the configured public folders |
| Upload handling | Extension/size allow-list bypass, writing outside `storage/temp` |
| Command injection | Reaching `ffmpeg`/`ffprobe`/`blender`/`piper` argument construction with attacker-controlled text |
| Secret exposure | Tokens, OAuth client secrets or the Fernet key leaking into logs, API responses or the repository |
| SSRF | Making the research engine or YouTube client fetch an arbitrary internal URL |
| Denial of service that is not a documented limit | A cheap request that hangs the process (the app is single-tenant, so "one render at a time" is expected) |

Out of scope:

- **The absence of authentication.** This is a single-operator local studio; there is no login by
  design. Exposing the app to the internet is documented in `docs/DEPLOYMENT_PLAN.md` §4 and is
  the operator's decision. "The URL has no password" is a known, documented design boundary, not
  a vulnerability. (Reports that it is *worse* than documented — e.g. a tunnel bypass or an
  unauthenticated endpoint that writes outside storage — are in scope.)
- Vulnerabilities in FFmpeg, Blender, Piper, Edge TTS or dependencies themselves. Report those
  upstream; this repository pins/limits them where it can.
- Missing hardening headers, rate limiting or CSP on a localhost-only app.
- Findings that require the attacker to already control the machine or the `.env` file.

## Dependency advisory status

Checked with `npm audit --omit=dev` on 2026-12-05 against `frontend/package-lock.json`
(React Router 6.30.6, Vite 5.4.3). Four advisories are open, all of them requiring a **major**
upgrade to fix. They are recorded here rather than silently ignored, and rather than force-upgraded in
a change that could not be re-tested:

| Package | Severity | Advisory | Why the risk is limited in this app |
|---|---|---|---|
| `react-router` | High | Open redirect via backslash/tab in `<Link>`/`useNavigate`/`redirect()`; `deserializeErrors()` constructor injection; ReDoS in `matchPath` | Routes are static literals in `src/App.tsx`; no route, redirect target or URL segment is built from user input, and there is no SSR hydration path (the app is a client-only build served as static files). |
| `react-router-dom` | Moderate | Same advisory range, fixed upstream in 7.18.7 | Same as above. |
| `vite` | High | Dev-server path traversal, `server.fs` bypass on Windows paths, `launch-editor` argument handling | Only affects the **development** server; production ships static `dist/` files through uvicorn and never runs Vite's server. Do not expose `npm run dev` to an untrusted network. |
| `esbuild` | Moderate | Dev server can be made to proxy arbitrary requests | Transitive dependency of Vite's dev server; same mitigation. |

**Planned route:** migrate React Router 6 → 7 and Vite 5 → 8 as a single tested change (typecheck,
build, and a click-through of all fourteen screens), then re-run `npm audit` and update this table.
Doing it as an unverified drive-by bump would trade a documented risk for an untested application.

No Python advisory scan has been run yet: `pip-audit` is not installed in this environment. The
backend pins lower bounds and runs on FastAPI 0.165.1 / Pydantic 2.14.4; `backend/requirements.txt`
should be audited with `pip-audit -r backend/requirements.txt` before the next release.

## Secrets handling in this project

- `.env` is git-ignored; only `.env.example` (names and comments, no values) is committed.
- YouTube OAuth tokens are encrypted at rest with a local Fernet key at `storage/.secret_key`,
  written with mode `600`, and that key is git-ignored.
- No API key is stored in the SQLite database or returned by any endpoint.
- If you believe a credential was committed, **rotate it first**, then report it. Deleting the
  file in a later commit does not remove it from history, and this project will not rewrite
  history without the owner's explicit approval.

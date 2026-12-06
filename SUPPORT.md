# Support

## Read this first

Most questions are already answered, with the exact commands that were verified:

| If you are trying to… | Read |
|---|---|
| Install on Windows (Python, Node, FFmpeg, Blender, Piper) | [`docs/WINDOWS_SETUP.md`](docs/WINDOWS_SETUP.md) |
| Use the studio screens | [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) |
| Know whether a feature is real | [`docs/FEATURE_STATUS.md`](docs/FEATURE_STATUS.md) |
| Understand the render pipeline | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) |
| Share or host the app for free | [`docs/DEPLOYMENT_PLAN.md`](docs/DEPLOYMENT_PLAN.md) |
| See what was tested and what was not | [`docs/TEST_REPORT.md`](docs/TEST_REPORT.md) |
| Check a known defect | [`docs/BUG_REPORT.md`](docs/BUG_REPORT.md) |

## Asking a question

Open an issue using the templates. A useful report contains:

- the operating system and the output of `python --version`, `node --version`, `ffmpeg -version`;
- the exact steps, and the exact error text (not a paraphrase);
- the tail of the relevant log from `storage/logs/`;
- whether the provider involved is available at all (Settings → environment report shows FFmpeg,
  Blender, Piper models, TTS providers, storage and database status in one place).

## What is not supported

- **Blender renders, Piper narration and YouTube uploads** are implemented but were never executed
  in the environment where this project was assembled (no Blender binary, no Piper model, no Google
  OAuth client). They are marked *Partially Working* / *Blocked by External Service* rather than
  supported. Reports there are welcome and useful, but expect iteration rather than a one-line fix.
- **Multi-user hosting.** There is no login. Running it for several people is not a supported mode;
  see the security model in `docs/DEPLOYMENT_PLAN.md` §4.
- **Paid-provider configuration** (OpenAI-compatible keys, Pexels/Pixabay keys, Google OAuth). The
  app degrades cleanly without them; debugging your provider account is outside the project's scope.
- **Free-tier hosting limits** (sleep, ephemeral disk, bandwidth). These are documented behaviour of
  the platforms, not defects.

## Security reports

Never open a public issue. Use [`SECURITY.md`](SECURITY.md).

## Response expectations

This is a single-maintainer project maintained alongside other work. There is no SLA and no paid
support tier. Issues are triaged when time allows; a small reproduction attached to a clear
description is the fastest route to a fix.

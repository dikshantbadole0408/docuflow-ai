"""Application logging: console + rotating file in storage/logs/app.log."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from .config import IS_DEV, LOGS_DIR, ensure_dirs

_CONFIGURED = False
FORMAT = "%(asctime)s | %(levelname)-7s | %(name)-28s | %(message)s"


def setup_logging() -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return
    ensure_dirs()
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if IS_DEV else logging.INFO)

    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter(FORMAT))
    root.addHandler(console)

    try:
        file_handler = RotatingFileHandler(
            LOGS_DIR / "app.log", maxBytes=4_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(logging.Formatter(FORMAT))
        root.addHandler(file_handler)
    except Exception:  # pragma: no cover - read-only filesystem etc.
        pass

    # noisy third-party loggers
    for name in ("httpx", "httpcore", "uvicorn.access", "multipart"):
        logging.getLogger(name).setLevel(logging.WARNING)

    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    setup_logging()
    return logging.getLogger(name)

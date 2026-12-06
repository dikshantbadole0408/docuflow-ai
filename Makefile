# DocuFlow AI — task shortcuts.
#
# Optional: everything here is a wrapper around commands documented in README.md and
# docs/WINDOWS_SETUP.md. On Windows, run from Git Bash (which ships GNU make via your
# toolchain) or use the equivalent commands directly in PowerShell.
#
# Python targets use .venv automatically when it exists (either the Linux/macOS or the
# Windows layout), so `make install` then `make test` works without activating anything.
# Override the interpreter explicitly if you want a different one:
#   make test PY=/usr/bin/python3.12

PY      ?= python
NPM     ?= npm
FRONTEND := frontend
API_PORT ?= 8000

# Resolved when a recipe runs, for targets that expect .venv to exist already.
VENV_PY = $(shell if [ -x .venv/bin/python ]; then echo .venv/bin/python; elif [ -x .venv/Scripts/python.exe ]; then echo .venv/Scripts/python.exe; else echo $(PY); fi)

.DEFAULT_GOAL := help
.PHONY: help install install-backend install-frontend test test-fast build run dev-backend dev-frontend docs seed clean dist

help: ## Show the available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

install: install-backend install-frontend ## Install backend and frontend dependencies

install-backend: ## Create .venv and install backend + test requirements into it
	$(PY) -m venv .venv
	@PYBIN=$$(test -x .venv/bin/python && echo .venv/bin/python || echo .venv/Scripts/python.exe); \
	echo "Installing into $$PYBIN"; \
	"$$PYBIN" -m pip install --upgrade pip && "$$PYBIN" -m pip install -r backend/requirements-dev.txt

install-frontend: ## Install frontend dependencies from the lockfile
	cd $(FRONTEND) && $(NPM) ci

test: ## Run the backend test suite (FFmpeg must be on PATH)
	PYTHONPATH=backend $(VENV_PY) -m pytest tests -q

test-fast: ## Run the suite without the 11 render tests (no FFmpeg/Blender needed)
	PYTHONPATH=backend $(VENV_PY) -m pytest tests -q -m "not slow"

docs: ## Regenerate docs/database and docs/api from the live schema and OpenAPI
	PYTHONPATH=backend $(VENV_PY) scripts/generate_docs.py

seed: ## Create one example project through a running backend
	$(VENV_PY) scripts/seed_demo.py

build: ## Typecheck and build the frontend into frontend/dist
	cd $(FRONTEND) && $(NPM) run typecheck && $(NPM) run build

run: build ## Serve the built app (UI + API) on one port
	cd backend && $(VENV_PY) -m uvicorn main:app --host 127.0.0.1 --port $(API_PORT)

dev-backend: ## API with reload on $(API_PORT)
	cd backend && $(VENV_PY) -m uvicorn main:app --reload --port $(API_PORT)

dev-frontend: ## Vite dev server for the UI (proxying /api to the backend)
	cd $(FRONTEND) && $(NPM) run dev

clean: ## Remove caches and build output (never touches storage/)
	rm -rf .pytest_cache $(FRONTEND)/dist
	find . -name '__pycache__' -type d -not -path './.venv/*' -prune -exec rm -rf {} +

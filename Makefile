# FocusOS — all day-to-day commands. `make help` lists them.
SHELL := /bin/bash
PORT ?= 8321

.PHONY: help install dev start build check lint fmt typecheck test boundaries seed backup backups migrate revision clean

help:
	@echo "make install    install Python (uv) and Node deps"
	@echo "make dev        backend (reload) + Vite dev server"
	@echo "make start      build frontend, serve everything from FastAPI on :$(PORT)"
	@echo "make check      lint + types + tests + module boundaries (must be green)"
	@echo "make seed       load seed/*.yaml (tracks, habits, prefs) — idempotent"
	@echo "make backup     back up data/focusos.db now;  make backups lists them"
	@echo "make migrate    apply DB migrations;  make revision m=\"msg\" autogenerates one"

install:
	uv sync
	cd frontend && npm install
	uv run pre-commit install

dev:
	./scripts/dev.sh

build:
	cd frontend && npm run build

start: build
	uv run uvicorn backend.main:app --host 127.0.0.1 --port $(PORT)

check: lint typecheck test boundaries
	@echo "✔ make check passed"

lint:
	uv run ruff check .
	uv run ruff format --check .
	cd frontend && npm run lint && npm run format:check

fmt:
	uv run ruff check --fix .
	uv run ruff format .
	cd frontend && npm run format

typecheck:
	uv run mypy
	cd frontend && npm run typecheck

test:
	uv run pytest
	cd frontend && npm test

boundaries:
	uv run python scripts/check_module_boundaries.py

seed:
	uv run python -m backend.cli seed

backup:
	uv run python -m backend.cli backup

backups:
	uv run python -m backend.cli backups

migrate:
	uv run alembic upgrade head

revision:
	uv run alembic revision --autogenerate -m "$(m)"

clean:
	rm -rf .ruff_cache .mypy_cache .pytest_cache frontend/dist
	find . -name __pycache__ -type d -prune -exec rm -rf {} +

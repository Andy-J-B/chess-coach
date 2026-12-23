SHELL := /bin/bash
BACKEND := backend
PY := $(BACKEND)/.venv/bin/python
PIP := $(BACKEND)/.venv/bin/pip

.PHONY: help venv install up down migrate test test-engine lint format seed-demo worker api timings bench-engine prune-timings frontend-install frontend-dev frontend-check frontend-build frontend-e2e

help:
	@grep -E '^[a-zA-Z_-]+:' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

venv:
	python3 -m venv $(BACKEND)/.venv

install: venv
	$(PIP) install -U pip
	$(PIP) install -e "./$(BACKEND)[dev]"

up: ## start postgres
	docker compose up -d db

down:
	docker compose down

migrate:
	cd $(BACKEND) && .venv/bin/alembic upgrade head

test:
	cd $(BACKEND) && .venv/bin/pytest -q -m "not engine"

test-engine:
	cd $(BACKEND) && .venv/bin/pytest -q -m engine

lint:
	cd $(BACKEND) && .venv/bin/ruff check app tests scripts && .venv/bin/ruff format --check app tests scripts
	cd $(BACKEND) && .venv/bin/mypy app/core app/db app/tagging app/api app/jobs app/scoring app/scenarios app/coach app/openings

format:
	cd $(BACKEND) && .venv/bin/ruff format app tests scripts && .venv/bin/ruff check --fix app tests scripts

seed-demo:
	cd $(BACKEND) && .venv/bin/python -m scripts.seed_demo

worker:
	cd $(BACKEND) && .venv/bin/python -m app.jobs.worker

timings: ## show recorded timing breakdowns (ARGS="--job 10")
	cd $(BACKEND) && .venv/bin/python -m scripts.job_timings $(ARGS)

bench-engine: ## measure Stockfish cost and pool scaling (ARGS="--positions 8")
	cd $(BACKEND) && .venv/bin/python -m scripts.bench_engine $(ARGS)

prune-timings: ## clear timing payloads from old finished jobs (ARGS="--days 30")
	cd $(BACKEND) && .venv/bin/python -m scripts.prune_job_timings $(ARGS)

api:
	cd $(BACKEND) && .venv/bin/uvicorn app.api.main:app --reload --port 8000

frontend-install:
	cd frontend && npm install

frontend-dev:
	cd frontend && npm run dev

frontend-check:
	cd frontend && npm run gen:api && npm run format:check && npm run lint && npm run typecheck && npm run test

frontend-build:
	cd frontend && npm run build

frontend-e2e:
	cd frontend && npm run e2e

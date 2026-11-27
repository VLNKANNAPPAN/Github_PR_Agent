.PHONY: install migrate run test lint format docker-up frontend-install frontend-build frontend-test evaluate
PYTHON ?= python

install:
	$(PYTHON) -m pip install -r backend/requirements-dev.txt

migrate:
	cd backend && $(PYTHON) -m alembic upgrade head

run:
	cd backend && $(PYTHON) -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log

test:
	$(PYTHON) -m pytest -q

lint:
	$(PYTHON) -m ruff check backend
	$(PYTHON) -m ruff format --check backend

format:
	$(PYTHON) -m ruff format backend

docker-up:
	docker compose up --build

frontend-install:
	cd frontend && npm ci

frontend-build:
	cd frontend && npm run build

frontend-test:
	cd frontend && npm test

evaluate:
	cd backend && $(PYTHON) -m evaluation.run_evaluation --provider offline

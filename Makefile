.PHONY: up down dev-db venv migrate api worker web test

PY := backend/.venv/bin/python

up:            ## run the full stack in docker
	docker compose up --build

down:
	docker compose down

dev-db:        ## just postgres, for bare-metal dev
	docker compose up -d db

venv:          ## create backend venv and install deps
	python3 -m venv backend/.venv
	backend/.venv/bin/pip install -r backend/requirements.txt

migrate:
	cd backend && .venv/bin/python -m app.migrate

api:
	cd backend && .venv/bin/python -m uvicorn app.main:app --reload --port 8000

worker:
	cd backend && .venv/bin/python -m app.ingest.worker

web:
	cd frontend && npm run dev

test:
	cd backend && .venv/bin/python -m pytest -q

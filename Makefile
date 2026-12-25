.PHONY: dev-api dev-web up down check check-api check-web
RUFF ?= .venv/bin/ruff

dev-api:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

dev-web:
	cd frontend && npm run dev

up:
	docker compose up --build -d

down:
	docker compose down

check: check-api check-web

check-api:
	cd backend && $(RUFF) check app tests && $(RUFF) format --check app tests
	cd backend && .venv/bin/python -m unittest discover -s tests -v

check-web:
	cd frontend && npm test && npm run format:check && npm run build

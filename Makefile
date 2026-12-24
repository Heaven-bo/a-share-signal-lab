.PHONY: dev-api dev-web up down

dev-api:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

dev-web:
	cd frontend && npm run dev

up:
	docker compose up --build -d

down:
	docker compose down

.PHONY: up down seed backend frontend test reset-demo

VENV_PY := backend/.venv/bin/python
VENV_PIP := backend/.venv/bin/pip
VENV_UVICORN := backend/.venv/bin/uvicorn
VENV_PYTEST := backend/.venv/bin/pytest

up:
	docker compose up -d --wait

down:
	docker compose down

venv:
	python3 -m venv backend/.venv
	$(VENV_PIP) install --upgrade pip
	$(VENV_PIP) install -r backend/requirements.txt

seed: up
	$(VENV_PY) backend/scripts/seed_history.py

backend: up
	cd backend && .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --reload

frontend:
	cd frontend && npm run dev

test: up
	cd backend && .venv/bin/pytest tests/test_api.py -v

reset-demo:
	curl -s -X POST http://localhost:8000/api/simulator/reset | python3 -m json.tool

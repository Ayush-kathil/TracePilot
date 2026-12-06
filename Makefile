.PHONY: backend-install backend-test backend-lint backend-dev frontend-install frontend-lint frontend-build

backend-install:
	cd backend && python -m venv .venv && uv pip install --python .venv/Scripts/python.exe -e ".[dev]"

backend-test:
	cd backend && .venv/Scripts/python.exe -m pytest -v

backend-lint:
	cd backend && .venv/Scripts/python.exe -m ruff check app tests && .venv/Scripts/python.exe -m mypy app

backend-dev:
	cd backend && .venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

frontend-install:
	cd frontend && npm install

frontend-lint:
	cd frontend && npm run lint && npm run typecheck

frontend-build:
	cd frontend && npm run build

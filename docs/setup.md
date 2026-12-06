# TracePilot — Native Setup Guide (Windows / Linux / macOS)

TracePilot runs natively without Docker or external paid API keys.

## Prerequisites
- Python 3.12+
- `uv` package manager
- Node.js 22+ / npm

## 1. Environment Configuration
Copy `.env.example` to `.env` if you want to customize settings (optional for local dev; safe SQLite defaults are built in):
```powershell
copy .env.example .env
```

## 2. Backend Setup & Run
```powershell
cd backend
python -m venv .venv
uv pip install --python .venv/Scripts/python.exe -e ".[dev]"
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
API docs are available at `http://127.0.0.1:8000/docs`.

## 3. Frontend Setup & Run
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`, register an account at `/login`, and explore `/` (Overview), `/explorer` (Logs & Metrics + Simulator), and `/traces` (Distributed Trace Waterfall).

## 4. Docker Compose (When Docker Is Available)
```bash
docker compose up --build
```

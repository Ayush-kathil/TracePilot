# TracePilot Production Deployment & Operations Guide

## 1. Environment Separation
- **Development**: `docker-compose.yml` or native (`APP_ENV=development`, SQLite fallback).
- **Testing**: `APP_ENV=test` with isolated SQLite DB via `pytest`.
- **Production**: `docker-compose.prod.yml` (`APP_ENV=production`, PostgreSQL 16, Redis 7, Nginx TLS termination, `OTLP_REQUIRE_TLS=true`, `OTLP_RATE_LIMIT_FAIL_OPEN=false`).

## 2. Database Migrations
Production startup never runs `Base.metadata.create_all()`. Instead, `backend.Dockerfile` runs `alembic upgrade head` before starting `uvicorn`:
```bash
docker compose -f docker-compose.prod.yml exec backend alembic upgrade head
```

## 3. Backup & Restore (PostgreSQL)
```bash
# Backup
docker compose -f docker-compose.prod.yml exec -T postgres pg_dump -U "$POSTGRES_USER" tracepilot > tracepilot_backup.sql

# Restore
cat tracepilot_backup.sql | docker compose -f docker-compose.prod.yml exec -T postgres psql -U "$POSTGRES_USER" tracepilot
```

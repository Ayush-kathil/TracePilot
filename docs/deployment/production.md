# TracePilot Production Deployment Guide

## 1. Deployment Architecture

TracePilot runs as a five-container production stack defined in `docker-compose.prod.yml`:

```text
Internet (80/443)
   │
   ▼
[proxy: nginx:1.27-alpine]  ── HTTP :80 ──▶ 301 Redirect to HTTPS :443
   │
   ├── /v1/* , /api/* , /health ──▶ [backend: FastAPI + Uvicorn (2 workers)]
   │                                    ├──▶ [postgres:16-alpine] (internal network only)
   │                                    └──▶ [redis:7-alpine]    (internal network only)
   │
   └── /* ────────────────────────▶ [frontend: Next.js standalone]
```

Internal ports (`postgres:5432`, `redis:6379`, `backend:8000`, `frontend:3000`) are bound only to the Compose internal network and are **never** exposed publicly.

## 2. Minimum Infrastructure Requirements

| Component | CPU | Memory Limit | Storage |
| :--- | :--- | :--- | :--- |
| `postgres` (`postgres:16-alpine`) | 1–2 vCPU | 1 GB | 20+ GB SSD (`postgres_data`) |
| `redis` (`redis:7-alpine`) | 0.5 vCPU | 256 MB | 2+ GB (`redis_data`, AOF enabled) |
| `backend` (2 Uvicorn workers) | 1–2 vCPU | 1 GB | Ephemeral |
| `frontend` (Next.js standalone) | 0.5–1 vCPU | 512 MB | Ephemeral |
| `proxy` (Nginx) | 0.5 vCPU | 128 MB | TLS certs |

**Recommended minimum Linux VM:** 2 vCPU, 4 GB RAM, 30 GB SSD (Ubuntu 24.04 LTS, Docker Engine + Compose v2).

## 3. Domain, DNS & TLS Setup

1. Point an `A` (and optional `AAAA`) DNS record for `tracepilot.example.com` to your Linux server's public IP.
2. Open only TCP ports `22` (SSH), `80` (HTTP redirect / ACME challenge), and `443` (HTTPS) in your firewall/security group.
3. Provision TLS certificates (e.g., via Certbot):
   ```bash
   sudo certbot certonly --standalone -d tracepilot.example.com
   mkdir -p deploy/certs
   sudo cp /etc/letsencrypt/live/tracepilot.example.com/fullchain.pem deploy/certs/fullchain.pem
   sudo cp /etc/letsencrypt/live/tracepilot.example.com/privkey.pem deploy/certs/privkey.pem
   ```

## 4. Deploying the Stack

```bash
cp .env.prod.example .env.prod
# Edit .env.prod and set strong POSTGRES_PASSWORD, SECRET_KEY, METRICS_AUTH_TOKEN, CORS_ORIGINS, NEXT_PUBLIC_API_URL

docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build
```

The `backend` container entrypoint runs `alembic upgrade head` automatically before starting Uvicorn (`--workers 2`), and `proxy` waits for both `backend` and `frontend` health checks to pass.

## 5. Verification & Rollback

```bash
# Check container health
docker compose --env-file .env.prod -f docker-compose.prod.yml ps

# Verify HTTP -> HTTPS redirect and TLS health endpoint
curl -I http://tracepilot.example.com/health
curl -I https://tracepilot.example.com/health
```

To roll back to a previous Git commit:
```bash
git checkout <previous-sha>
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build
```

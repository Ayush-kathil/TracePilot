# TracePilot — Independent Engineering Audit (Phase 1)

**Date**: 2026-12-06  
**Scope**: Full-stack audit of FastAPI backend, OTLP/HTTP gateway, multi-tenancy, Alembic migrations, Redis/PostgreSQL scalability, Next.js frontend, and Docker deployment.

---

## Confirmed Findings

### 1. [CRITICAL] Missing Alembic Migration for Multi-Tenant & OTLP Tables
- **Affected file**: `backend/migrations/versions/` (latest is `6c1e24a46454`)
- **Root cause**: `organizations`, `organization_members`, `projects`, `integration_credentials`, `ingestion_records`, `integration_security_events`, and `organization_id`/`project_id` columns on `services`, `telemetry_events`, `metrics`, `trace_spans` were added to ORM models without an Alembic revision.
- **Reproduction**: Run `alembic upgrade head` against a fresh PostgreSQL database; the Phase 7 tables and columns are missing.
- **Customer impact**: Production deployments using Alembic fail on any OTLP or `/integrations` API call.
- **Recommended fix**: Add Alembic migration `d9a4c2f18b01_add_multi_tenant_and_otlp_models.py` and verify `alembic upgrade head` + `alembic check`.

### 2. [HIGH] Unbounded Gzip Decompression Bomb Risk
- **Affected file**: `backend/app/otlp/decoder.py` (`decompress_if_gzip`)
- **Root cause**: Calls `gzip.decompress(raw_body)` in full before checking `len(decompressed) > max_bytes * 4`.
- **Reproduction**: Send a small gzip-compressed stream of 100 MB of zeros with `Content-Encoding: gzip`.
- **Customer impact**: Memory exhaustion / OOM DoS on the ingestion worker.
- **Recommended fix**: Stream-decompress in chunks using `zlib.decompressobj(16 + zlib.MAX_WBITS)` with `max_length = max_bytes * 4 + 1` and abort immediately when exceeded.

### 3. [HIGH] In-Memory-Only OTLP Rate Limiter
- **Affected file**: `backend/app/otlp/auth.py` (`_SlidingWindowRateLimiter`)
- **Root cause**: Uses an in-process `dict[str, deque[float]]` not shared across workers or replicas.
- **Customer impact**: Effective rate limit scales by worker count and resets on restart.
- **Recommended fix**: Use Redis atomic rate limiting (`INCR` + `EXPIRE`) when `REDIS_URL` is configured, with controlled fail-closed behavior in production and explicit in-memory fallback in development/test.

### 4. [HIGH] Non-Atomic Daily Quota Enforcement
- **Affected file**: `backend/app/otlp/auth.py`
- **Root cause**: Queries `SUM(IngestionRecord.accepted_count)` before ingestion; concurrent requests can race past `daily_quota_events`.
- **Customer impact**: Concurrent high-volume batches can exceed organization daily quotas.
- **Recommended fix**: Enforce atomic daily quota reservation (Redis `INCRBY` / atomic SQL reservation) with refund for rejected items.

### 5. [HIGH] Blind Trust of `X-Forwarded-Proto` and `X-Forwarded-For`
- **Affected file**: `backend/app/otlp/auth.py` (`_extract_client_ip`, `authenticate_otlp_request`)
- **Root cause**: Reads `x-forwarded-proto` and `x-forwarded-for` from any client without verifying the peer IP is a trusted reverse proxy.
- **Reproduction**: Send plain HTTP `POST /v1/logs` with `X-Forwarded-Proto: https` when `OTLP_REQUIRE_TLS=true`.
- **Customer impact**: Bypasses TLS enforcement and allows IP spoofing in security audit logs.
- **Recommended fix**: Add `TRUSTED_PROXIES` configuration and only honor forwarding headers when `request.client.host` is in `TRUSTED_PROXIES`.

### 6. [MEDIUM] OTLP Partial-Success Silently Acknowledges Rejected Records
- **Affected file**: `backend/app/api/v1/otlp.py` (`_build_otlp_response`)
- **Root cause**: Always returns an empty `Export*ServiceResponse()` even when `result.rejected > 0`.
- **Customer impact**: OpenTelemetry SDKs and Collectors cannot detect partially rejected batches.
- **Recommended fix**: Populate `partial_success` (`rejected_spans`, `rejected_data_points`, `rejected_log_records`, `error_message`) on `Export*ServiceResponse`, and return HTTP `400` if all records in a non-empty batch are rejected (`accepted == 0, rejected > 0`).

### 7. [MEDIUM] Multi-Worker Detection Scheduler Overlap
- **Affected file**: `backend/app/detection/scheduler.py`
- **Root cause**: `asyncio.Lock()` only coordinates within a single process.
- **Customer impact**: Multiple Uvicorn workers or replicas execute duplicate detection cycles concurrently.
- **Recommended fix**: Acquire a distributed Redis lock (`SET ... NX EX`) before running each detection cycle when `REDIS_URL` is configured.

### 8. [MEDIUM] Unauthenticated `/metrics` Prometheus Endpoint & Container Hardening
- **Affected files**: `backend/app/main.py`, `infrastructure/docker/backend.Dockerfile`, `docker-compose.yml`
- **Root cause**: `/metrics` has no authentication guard; `backend.Dockerfile` runs as `root` without `HEALTHCHECK` or migration entrypoint.
- **Recommended fix**: Guard `/metrics` with `METRICS_AUTH_TOKEN` (when set) or `require_roles("admin", "sre")` in production; run containers as non-root with healthchecks, resource limits, and explicit migration step.

# Incident Response Runbook & Self-Observability Alerts

## 1. Self-Observability Architecture

TracePilot exposes internal Prometheus metrics on `GET /metrics` (authenticated with `METRICS_AUTH_TOKEN`) and optionally exports its own API spans via `OTEL_EXPORTER_OTLP_ENDPOINT`.

To prevent recursive telemetry ingestion loops, `FastAPIInstrumentor` excludes `health`, `metrics`, `v1/logs`, `v1/metrics`, and `v1/traces` (`backend/app/core/otel.py`).

## 2. Key Prometheus Metrics & Alert Rules

| Signal | Metric | Suggested Alert Condition |
| :--- | :--- | :--- |
| API Latency | `tracepilot_http_request_duration_seconds` | P95 > 500ms for 5m |
| HTTP 5xx Rate | `tracepilot_http_requests_total{status_code=~"5.."}` | > 1% of requests over 5m |
| DB Pool Utilization | `tracepilot_db_pool_checked_out` / `tracepilot_db_pool_size` | > 80% utilization for 5m |
| Redis Availability | `tracepilot_redis_available` | `== 0` for 1m |
| Scheduler Health | `tracepilot_detection_cycles_total{status="error"}` | Any increase over 5m |
| OTLP Failures | `tracepilot_otlp_db_errors_total`, `tracepilot_otlp_redis_errors_total` | Any increase over 2m |
| Investigation Failures | `tracepilot_investigation_failures_total` | > 2 failures in 15m |
| Remediation Failures | `tracepilot_remediation_failures_total` | Any failure |

## 3. Triage Steps

1. **Redis Down (`tracepilot_redis_available == 0`)**:
   - Check `docker compose -f docker-compose.prod.yml logs redis`.
   - Restart Redis: `docker compose -f docker-compose.prod.yml restart redis`.
   - Note: With `OTLP_RATE_LIMIT_FAIL_OPEN=false`, OTLP ingestion fails closed (`503`) until Redis recovers.
2. **Database Pool Exhausted / Outage**:
   - Check `pg_stat_activity` and `docker compose -f docker-compose.prod.yml logs postgres`.
   - Verify `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` and restart `backend` if needed.
3. **Detection / Investigation / Remediation Failures**:
   - Inspect structured JSON logs (`docker compose -f docker-compose.prod.yml logs backend`) correlated by `trace_id`.

# Production & Integration Troubleshooting Guide

| Symptom | Likely Cause | Resolution |
| :--- | :--- | :--- |
| `403 TLS required for OTLP ingestion` | `OTLP_REQUIRE_TLS=true` and request did not arrive via HTTPS or `TRUSTED_PROXIES` CIDR | Send to `https://...` through Nginx, or add your proxy CIDR to `TRUSTED_PROXIES`. |
| `401 Invalid or revoked credential` | Wrong, expired, or revoked `tp_ingest_...` token | Generate or rotate a credential in `/integrations` and update `OTEL_EXPORTER_OTLP_HEADERS`. |
| `429 Rate limit exceeded` | Exceeded `OTLP_RATE_LIMIT_PER_MINUTE` | Batch telemetry in the OpenTelemetry Collector (`batch` processor) or raise limit. |
| `503 Service Unavailable` on `/v1/*` | Redis unavailable with `OTLP_RATE_LIMIT_FAIL_OPEN=false`, or PostgreSQL pool/DB outage | Check `docker compose ps`, `redis-cli ping`, and `pg_isready`. |
| `403` / `401` on `GET /metrics` | Missing `METRICS_AUTH_TOKEN` or missing `Authorization: Bearer ...` header | Set `METRICS_AUTH_TOKEN` and pass it in Prometheus `authorization.credentials`. |
| `proxy` fails to start | Missing `deploy/certs/fullchain.pem` or `privkey.pem` | Provision TLS certificates in `TLS_CERT_DIR` before `docker compose up`. |

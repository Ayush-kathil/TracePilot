# TracePilot — API Reference (Phase 1 & Phase 2)

All `/api/v1/*` endpoints require a Bearer JWT token unless noted.

## Health & Observability
- `GET /health` — Public health and database connectivity check.
- `GET /metrics` — Prometheus metrics exposition.

## Authentication (`/api/v1/auth`)
- `POST /api/v1/auth/register` — Register a new user (assigned `viewer` role by default).
- `POST /api/v1/auth/login` — Exchange email & password for `access_token` and `refresh_token`.
- `POST /api/v1/auth/refresh` — Exchange a valid refresh token for a new token pair.
- `GET /api/v1/auth/me` — Return current authenticated user profile.

## Services (`/api/v1/services`)
- `GET /api/v1/services?limit=50&offset=0` — Paginated list of monitored services.
- `POST /api/v1/services` — Register a service (`admin`, `sre`, `engineer`).

## Telemetry Ingestion & Query (`/api/v1/telemetry`)
- `POST /api/v1/telemetry/logs` (`admin`, `sre`, `engineer`)
  - Batch payload: `{"records": [{timestamp, level, message, service_name, environment, trace_id, span_id, source, attributes, is_simulated}]}`
  - Returns `{accepted, rejected, redacted, status, errors}`.
- `POST /api/v1/telemetry/metrics` (`admin`, `sre`, `engineer`)
  - Batch payload: `{"records": [{metric_name, service_name, timestamp, value, metric_type, unit, labels, environment, is_simulated}]}`
- `POST /api/v1/telemetry/traces` (`admin`, `sre`, `engineer`)
  - Batch payload: `{"records": [{trace_id, span_id, parent_span_id, service_name, operation_name, start_time, end_time, duration_ms, status, attributes, environment, is_simulated}]}`
- `GET /api/v1/telemetry/logs` — Filters: `service_name`, `level`, `trace_id`, `search`, `is_simulated`, `start_time`, `end_time`, `limit` (1–200), `offset`.
- `GET /api/v1/telemetry/metrics` — Filters: `service_name`, `metric_name`, `is_simulated`, `start_time`, `end_time`, `limit` (1–500), `offset`.
- `GET /api/v1/telemetry/traces` — Filters: `service_name`, `status`, `is_simulated`, `start_time`, `end_time`, `limit` (1–100), `offset`.
- `GET /api/v1/telemetry/traces/{trace_id}` — Ordered spans and summary for a trace.
- `POST /api/v1/telemetry/retention/purge?retention_hours=168` (`admin`, `sre`) — Delete expired telemetry.

## Simulator Control (`/api/v1/simulator`)
- `GET /api/v1/simulator/scenarios` — List all 6 configurable failure scenarios.
- `GET /api/v1/simulator/status` — Inspect current simulator state.
- `POST /api/v1/simulator/tick` (`admin`, `sre`, `engineer`) — Emit one normal-mode tick through ingestion.
- `POST /api/v1/simulator/scenarios/{name}/trigger` (`admin`, `sre`, `engineer`) — Start a bounded scenario (`duration_seconds`, `intensity`, `seed`).
- `POST /api/v1/simulator/stop` (`admin`, `sre`, `engineer`) — Stop active scenario.

# TracePilot — Security Controls

## Authentication & Authorization
- **Password Hashing**: Argon2id via `pwdlib[argon2]`.
- **Tokens**: Signed JWT access (30m default) and refresh (7d default) tokens with explicit `type` validation.
- **RBAC**: Least-privilege `viewer` role on self-registration. Ingestion, simulator control, and service registration require `admin`, `sre`, or `engineer`. Retention purge requires `admin` or `sre`.

## Telemetry Ingestion Hardening
- **Payload & Batch Limits**: `MAX_PAYLOAD_BYTES` (default 1 MiB, HTTP 413) and `MAX_INGEST_BATCH_SIZE` (default 500 records, HTTP 400).
- **Schema Bounds**: Log attributes capped at 50 keys; metric labels capped at 15 key-value pairs; finite numeric validation (rejects `NaN`/`Inf`).
- **Pre-Persistence Redaction**: `app/telemetry/redaction.py` recursively redacts sensitive keys (`password`, `secret`, `token`, `api_key`, `authorization`, `dsn`, etc.), Bearer tokens, API key prefixes (`sk-`, `ghp_`, `AIza`), and database credentials in connection strings before storage or logging.
- **SQL Injection Prevention**: All queries use parameterized SQLAlchemy expressions.

## Simulator Isolation
- All simulator-generated logs, metrics, and spans are tagged `is_simulated=true` and `environment="simulator"`.
- Simulator memory spike scenarios emit numeric metric values only and never allocate host memory.

## Detection & Incident Lifecycle Security (Phase 3)
- **RBAC**: `viewer` users have read-only access to detections, rules, and incidents. Creating/acknowledging/resolving incidents or running detection requires `admin`, `sre`, or `engineer`. Updating detection rules, assigning incidents, changing severity, or closing incidents requires `admin` or `sre`.
- **State Machine Enforcement**: Invalid transitions (e.g., reopening a `CLOSED` incident) are rejected with HTTP 400.
- **Data-Only Telemetry & Notes**: Incident notes and telemetry messages are stored and rendered as plain text/JSON and are never executed as instructions.

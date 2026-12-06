# TracePilot — Testing & Benchmark Report

## Running Tests

### Backend
```powershell
cd backend
.venv/Scripts/python.exe -m pytest -v
.venv/Scripts/python.exe -m ruff check app tests
.venv/Scripts/python.exe -m mypy app
```

### Frontend
```powershell
cd frontend
npm run lint
npm run typecheck
npm run build
```

## Test Coverage Summary (Phase 2)
- **Unit (`tests/unit/`)**: Argon2id & JWT security, sensitive data redaction (nested JSON, Bearer tokens, DB DSNs, API keys), UTC timestamp & span duration normalization, schema bounds, OpenTelemetry span-log context correlation.
- **Integration (`tests/integration/`)**: Health/metrics endpoints, auth + RBAC, batch telemetry ingestion (`partial_success`), retention purge, trace waterfall query, and end-to-end synthetic simulator pipeline.
- **Security (`tests/security/`)**: RBAC enforcement, `MAX_INGEST_BATCH_SIZE`, `MAX_PAYLOAD_BYTES` (HTTP 413), invalid service identifiers, SQL injection parameterization, invalid query limits.

## Telemetry Benchmark Methodology & Actual Results
Executed via `scripts/benchmark_telemetry.py` against an isolated `sqlite+aiosqlite` database:
- **OS/Arch**: Windows 11 (AMD64)
- **Python**: 3.12.10
- **Dataset**: 5 batches × 200 records = 1,000 records per telemetry signal

| Operation | Throughput | p50 Latency | p95 Latency | p99 Latency |
|---|---|---|---|---|
| Logs batch ingestion | 3,434.0 records/s | 52.229 ms | 84.998 ms | 84.998 ms |
| Metrics batch ingestion | 4,529.5 records/s | 45.855 ms | 48.033 ms | 48.033 ms |
| Trace spans batch ingestion | 3,777.5 records/s | 54.516 ms | 57.302 ms | 57.302 ms |
| Log query (`limit=50`) | — | 9.430 ms | 17.701 ms | 17.701 ms |

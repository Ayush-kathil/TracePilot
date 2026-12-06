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

## Detection Quality Evaluation (Phase 3)
Executed via `scripts/evaluate_detection.py` on a 300-point labelled synthetic dataset (22 anomalous points covering sudden spikes, gradual ramp + recovery, and isolated outliers; 278 normal seasonal-wave + Gaussian noise points; evaluated across 270 sliding windows on Windows 11, Python 3.12.10):

| Detector | TP | FP | TN | FN | Precision | Recall | F1 | Throughput |
|---|---|---|---|---|---|---|---|---|
| `static_threshold` | 22 | 0 | 248 | 0 | 1.000 | 1.000 | 1.000 | 482,919 evals/s |
| `rolling_zscore` | 12 | 1 | 247 | 10 | 0.923 | 0.545 | 0.686 | 7,213 evals/s |
| `ewma` | 7 | 3 | 245 | 15 | 0.700 | 0.318 | 0.438 | 8,346 evals/s |
| `mad` | 22 | 2 | 246 | 0 | 0.917 | 1.000 | 0.957 | 155,360 evals/s |

*Observation*: `rolling_zscore` and `ewma` adapt their baseline when sustained anomalies enter the rolling window, reducing recall on multi-step ramps, whereas `mad` maintains 1.000 recall and 0.957 F1 by resisting historical outliers.

## Investigation & RAG Benchmark (Phase 4)
Executed via `scripts/benchmark_investigation.py` on Windows 11, Python 3.12.10, SQLite (`aiosqlite`):
- **RAG indexing (10 documents)**: `108.4 docs/s` (`92.3 ms` total)
- **RAG semantic search (`top_k=5`)**: `14.40 ms` (`5 hits`)
- **Investigation workflow (LangGraph deterministic)**: `142.46 ms` (`steps=6`, `tool_calls=7`, `llm_calls=0`)

## Remediation & Recovery Verification Benchmark (Phase 5)
Executed via `scripts/benchmark_remediation.py` on Windows 11, Python 3.12.10, SQLite (`aiosqlite`):
- **Proposal generation**: `6.06 ms`
- **Approval processing**: `14.91 ms`
- **Simulator execution (+2 telemetry ticks)**: `53.80 ms`
- **Recovery verification (`RECOVERED`)**: `31.57 ms`

## Phase 6 Frontend & Regression Verification
Executed after final Phase 6 UI commits on Windows 11:
- **Frontend (`frontend/`)**:
  - `npm run lint` (`eslint .`): exited `0`
  - `npm run typecheck` (`tsc --noEmit`): exited `0`
  - `npm run build` (`next build`): exited `0`, built 14 routes / 15 static+dynamic pages (`/`, `/_not-found`, `/anomalies`, `/approvals`, `/explorer`, `/incidents`, `/incidents/[id]`, `/investigation`, `/knowledge`, `/login`, `/metrics`, `/services`, `/settings`, `/traces`)
- **Backend (`backend/`)**:
  - `pytest -v`: `47 passed` in `32.62s` (all Phases 1–5 unit, integration, and security suites)
  - `ruff check app tests`: `All checks passed!`
  - `mypy app`: `Success: no issues found in 91 source files`

## Phase 7 OTLP & Multi-Tenant Verification
Executed on Windows 11 after Phase 7 implementation:
- **Backend (`backend/`)**:
  - `pytest -v`: `50 passed` (includes `test_multi_tenant_idor_and_credential_lifecycle`, `test_otlp_payload_limits_rate_limit_quota_tls_and_redaction`, and `test_otlp_protobuf_e2e_and_project_isolation`)
  - `ruff check app tests`: `All checks passed!`
  - `mypy app`: `Success: no issues found in 100 source files`
  - **Live Python OpenTelemetry SDK E2E**: Ran `examples/python/app.py` against live `uvicorn` `/v1/{traces,metrics,logs}`; verified `GET /api/v1/projects/{id}/health` reported `status=connected`, `logs_received=1`, `metrics_received=1`, `traces_received=1`, `connected_services=['checkout-python']`
- **Frontend (`frontend/`)**:
  - `npm run lint`, `npm run typecheck`, `npm run build`: exited `0` (16 pages including `/integrations`)

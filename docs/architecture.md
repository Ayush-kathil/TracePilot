# TracePilot — Architecture & Engineering Decisions

## 1. System Overview

TracePilot is an AI-powered production incident investigation and resolution platform designed to correlate logs, metrics, and distributed traces, detect anomalies with measurable statistical rigor, investigate incidents using bounded evidence-backed workflows, and gate remediation behind human approval and post-action verification.

```mermaid
flowchart LR
    SIM["Synthetic Microservices Simulator"] -->|HTTP Batch / OTel| ING["Telemetry Ingestion API"]
    EXT["External Services"] -->|Logs, Metrics, Traces| ING

    subgraph Backend["TracePilot Backend (FastAPI + Python 3.12)"]
        ING -->|"Validate, Normalize, Redact"| STORE["Modular Telemetry Store\n(PostgreSQL / SQLite)"]
        DET["Anomaly Detection Engine\n(Statistical -> Isolation Forest)"] --> STORE
        INC["Incident Management\n(Lifecycle State Machine)"] --> STORE
        INV["Investigation Engine\n(LangGraph + Deterministic Fallback)"] --> INC
        INV -->|"Bounded Read Tools"| STORE
        INV -->|"Bounded Read Tools"| RET["Documentation Retrieval\n(Chunking + Citations)"]
        REM["Remediation & Verification\n(Allowlist + Human Approval)"] --> INC
        AUTH["Auth, RBAC, Rate Limit & Audit"] --> STORE
    end

    subgraph Frontend["TracePilot Dashboard (Next.js + TS + Tailwind)"]
        UI["Core Views: Overview, Incidents,\nInvestigation, Explorer, Approvals"]
    end

    UI <-->|"REST + JWT"| Backend
    Backend -->|"/metrics + OTel"| OBS["Prometheus / OTel"]
```

## 3. Phase 2 Telemetry & Observability Pipeline

```text
Synthetic Microservices (api-gateway, user-service, payment-service, database-service)
        │
        ▼ (HTTP / Ingestion API — never direct DB inserts)
Validation & Batch Limits (MAX_PAYLOAD_BYTES, MAX_INGEST_BATCH_SIZE)
        │
        ▼
UTC Normalization & Span Duration Calculation
        │
        ▼
Recursive Sensitive Data Redaction (keys, Bearer tokens, DB DSNs, API keys)
        │
        ▼
SQLTelemetryStore (PostgreSQL / SQLite with composite indexes + retention)
        │
        ▼
Bounded Query APIs & Next.js Explorers (Logs, Metrics, Trace Waterfall)
```

### OpenTelemetry Support
- FastAPI is instrumented via `FastAPIInstrumentor` (`app/core/otel.py`) with `TracerProvider` and W3C trace context propagation.
- `structlog` automatically enriches application logs with active `trace_id` and `span_id`.
- Note: External OTLP collector export (`OTEL_EXPORTER_OTLP_ENDPOINT`) is configurable; in local native mode without a collector, spans are recorded in-process and ingested traces use `POST /api/v1/telemetry/traces`.

## 4. Phase 3 Anomaly Detection & Incident Management

- **Modular Detectors (`app/detection/detectors.py`)**: `StaticThresholdDetector`, `RollingZScoreDetector`, `EWMADetector`, and `MADDetector` implementing a shared `AnomalyDetector` protocol.
- **Orchestration & Scheduling (`app/detection/engine.py`, `app/detection/scheduler.py`)**: Evaluates enabled `DetectionRule`s over bounded lookback windows, separates real vs. simulated telemetry streams, enforces per-rule cooldowns, and records `DetectionExecution` audit rows. In-process `DetectionScheduler` uses an `asyncio.Lock` to prevent overlapping runs (single-instance limitation; replaceable by a distributed worker in multi-replica deployments).
- **Correlation & Lifecycle (`app/incidents/correlator.py`, `app/incidents/lifecycle.py`)**: Groups anomalies deterministically by `service_name + metric_name + is_simulated` within a 30-minute window, escalates severity monotonically, reopens `RESOLVED` incidents if recurring anomalies arrive within 15 minutes, and enforces validated state transitions (`OPEN → ACKNOWLEDGED → INVESTIGATING → RESOLVED → CLOSED`).

## 5. Phase 4 AI Investigation Agent & RAG Pipeline

- **Bounded LangGraph Orchestrator (`app/investigation/orchestrator.py`)**: Executes a 6-node directed graph (`load_context → collect_logs → collect_metrics → collect_traces → collect_history_and_docs → synthesize`) bounded by `INVESTIGATION_MAX_STEPS` (default 12), `INVESTIGATION_MAX_LLM_CALLS` (default 2), and `INVESTIGATION_TIMEOUT_SECONDS` (default 45s).
- **Read-Only Investigation Tools (`app/investigation/tools/telemetry_tools.py`)**: Time-bounded, result-capped queries for logs, metric statistics, trace spans, observed service dependencies (derived strictly from `TraceSpan` parent-child links), and historical resolved incidents.
- **Evidence Engine (`app/investigation/evidence.py`)**: Deduplicates evidence by `(evidence_type, source_record_id)`, redacts sensitive attributes, enforces a 60-item cap, and filters out any fabricated evidence IDs via `filter_valid_evidence_ids`.
- **RAG Pipeline (`app/investigation/retrieval/`)**: Validates `.md`, `.txt`, and `.pdf` uploads (5 MiB limit), chunks with configurable overlap, generates deterministic 128-dim L2-normalized feature-hash embeddings (or optional Ollama embeddings), and searches with service metadata filtering and minimum similarity thresholds.
- **LLM Provider Abstraction & Fallback (`app/investigation/providers/`, `app/investigation/rca.py`)**: Supports `deterministic` (default, zero external dependencies), `ollama` (`/api/chat` JSON mode), and optional `openai`. If a provider is unavailable, the orchestrator records the error, falls back to deterministic evidence-grounded RCA, and persists status `PARTIAL`. If evidence is sparse (`< 2` telemetry items and no logs/traces), it explicitly reports `"Insufficient evidence to determine a probable root cause."`.

## 6. Phase 5 Controlled Remediation & Recovery Verification

- **Action Registry (`app/remediation/registry.py`)**: Immutable allowlist of registered operations (`RESTART_SERVICE`, `SCALE_SERVICE`, `CLEAR_SIMULATED_CACHE`, `REDUCE_SIMULATED_TRAFFIC`, `RESTORE_SIMULATED_CONFIGURATION`, `RESET_SIMULATED_FAILURE`, plus non-executable `MANUAL_INTERVENTION_REQUIRED`, `NO_ACTION_REQUIRED`, `CRITICAL_INFRA_CHANGE`) with strict parameter validation.
- **Deterministic Risk Engine (`app/remediation/risk.py`)**: Computes `risk_score = min(1.0, base_action_risk + severity_weight + uncertainty_penalty + prior_failure_penalty)` and maps to `LOW`/`MEDIUM`/`HIGH`/`CRITICAL`, never downgrading below an action's intrinsic minimum risk.
- **Policy & Approval Gates (`app/remediation/policy.py`, `app/remediation/approval.py`)**: Enforces `PENDING_APPROVAL → APPROVED` human approval, RBAC, proposal expiration, replay protection, and hourly execution limits.
- **Idempotent Execution & Rollback (`app/remediation/executor.py`, `app/remediation/rollback.py`)**: Executes approved actions strictly against the isolated synthetic simulator (`simulator_executor.py`), emitting 2 post-action telemetry ticks.
- **Recovery Verification (`app/remediation/verification.py`)**: Compares post-remediation metrics against pre-action baselines; requires `>= 2` healthy observations to report `RECOVERED` (or `INCONCLUSIVE` when telemetry is missing) and transitions the incident to `RESOLVED` **only** when `RECOVERED`.

## 7. Phase 6 Frontend Architecture & Stitch UI Integration

- **Design System (`frontend/app/globals.css`, `frontend/app/layout.tsx`)**: Implements the **Precision Minimalism** Stitch design system via Tailwind v4 `@theme` tokens (`#F5F7FA` canvas, `#FFFFFF` surface, `#F0F3F7` secondary, `#4257D6` primary, semantic severity/status palette, `Inter` UI typography, `JetBrains Mono` monospace with `tabular-nums`, and `prefers-reduced-motion` support).
- **Application Shell & Reusable Primitives (`frontend/components/`)**:
  - `AppShell.tsx`: Fixed `245px` desktop sidebar (with responsive mobile drawer) and `56px` `TopHeader` featuring dynamic breadcrumbs, global search, and live active incident count badge.
  - `components/ui/`: `Badge.tsx` (`SeverityBadge`, `StatusBadge`, `Badge`), `MetricCard.tsx`, `PageHeader.tsx`, `StateViews.tsx` (`LoadingState`, `ErrorState`, `EmptyState`), and `ConfirmationDialog.tsx` for destructive or high-risk actions.
- **Screen-to-API Mapping (14 App Router Routes)**:
  - `/` (System Overview): `/api/v1/services`, `/api/v1/incidents`, `/api/v1/anomalies`, `/api/v1/telemetry/metrics` (`http_requests_total`, `error_rate`, `http_request_duration_ms`).
  - `/login`: `/api/v1/auth/login`, `/api/v1/auth/register`.
  - `/incidents` & `/incidents/[id]`: `/api/v1/incidents/*`, `/api/v1/investigations/*`, `/api/v1/remediations/*`.
  - `/anomalies`: `/api/v1/anomalies`, `/api/v1/detection/rules/*`, `/api/v1/detection/run`.
  - `/services`: `/api/v1/services`, `/api/v1/incidents`.
  - `/explorer` (Logs + Simulator Control): `/api/v1/telemetry/logs`, `/api/v1/simulator/*`.
  - `/metrics`: `/api/v1/telemetry/metrics`.
  - `/traces`: `/api/v1/telemetry/traces`.
  - `/investigation`: `/api/v1/investigations/*`, `/api/v1/incidents`.
  - `/knowledge`: `/api/v1/knowledge/documents/*`.
  - `/approvals`: `/api/v1/remediations/*`, `/api/v1/remediation/policies/*`.
  - `/settings`: `/api/v1/auth/me`, `/api/v1/telemetry/retention/purge`, `/api/v1/remediation/policies/*`, `/api/v1/detection/rules`.
- **Documented API Gaps (No Fabricated Data)**:
  1. `GET /api/v1/services` returns service catalog metadata (`name`, `environment`, `owner_team`, `tier`, `health_status`) without aggregated per-service RPS, error rate, or latency; `/` and `/services` display real catalog health and active incident counts without inventing fake metrics.
  2. No backend endpoint exists for editing global application preferences or runtime LLM provider credentials; `/settings` exposes only backend-supported controls.

## 2. Core Architectural Principles (Refined)


1. **PostgreSQL-First Bounded Telemetry Storage**:
   - PostgreSQL (with `aiosqlite` fallback for Docker-free local development) stores users, roles, services, incidents, detection results, investigation records, and bounded telemetry.
   - Telemetry access is abstracted behind a repository interface so specialized backends (Loki, Tempo) can be plugged in later without redesigning application logic.
   - Configurable retention (`TELEMETRY_RETENTION_HOURS`), composite indexes, and keyset/offset pagination prevent unbounded table growth.
2. **Evaluated Anomaly Detection**:
   - Statistical detectors (threshold, moving average, Z-score) are implemented and evaluated first against reproducible synthetic datasets (normal + injected failure modes) using FPR, precision, recall, and detection latency.
   - Isolation Forest is added only after feature engineering and evaluation pipelines are established.
3. **Evidence-Backed Investigation**:
   - Every hypothesis must cite concrete log, metric, trace, or document references.
   - Findings are strictly categorized into: **Confirmed facts**, **Statistical signals**, **Possible explanations**, and **Recommended actions**.
   - Deterministic investigation works fully offline without any LLM API key.
4. **Prioritized Vertical-Slice Frontend**:
   - Initial UI focuses on 5 core operational interfaces (+ authentication): Overview Dashboard, Incident Management, Incident Investigation Workspace, Logs & Metrics Explorer, and Remediation Approval Centre.
   - All views use real backend APIs; no hardcoded production statistics.
5. **Native-First & Container-Ready**:
   - Runs natively on Windows/Linux/macOS using `uv` + Python 3.12 + Node.js 24 without requiring Docker or paid APIs, while providing `docker-compose.yml` and `Dockerfile`s for containerized deployment.

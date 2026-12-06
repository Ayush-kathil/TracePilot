# TracePilot — Database Schema & Retention

TracePilot uses SQLAlchemy 2.0 async with Alembic migrations (`backend/migrations/`). It targets PostgreSQL in production and `sqlite+aiosqlite` for native Docker-free local development.

## Core Tables

### IAM & Catalog
- `users`, `roles`, `user_roles` — RBAC authentication (`admin`, `sre`, `engineer`, `viewer`).
- `services` — Monitored service catalog (`name`, `environment`, `owner_team`, `tier`, `health_status`).
- `audit_logs` — Append-only security and operational audit trail.

### Bounded Telemetry Tables
1. `telemetry_events` (logs)
   - Indexes: `(service_id, timestamp)`, `(level, timestamp)`, `(trace_id)`, `(timestamp)`, `(is_simulated)`.
2. `metrics` (time-series observations)
   - Indexes: `(service_id, metric_name, timestamp)`, `(timestamp)`, `(is_simulated)`.
3. `trace_spans` (distributed trace spans)
   - Indexes: `(trace_id)`, `(service_id, start_time)`, `(parent_span_id)`, `(status)`, `(is_simulated)`.

### Detection & Incident Tables (Phase 3)
- `detection_rules` — Persistent per-signal/service detector configurations with unique `(service_name, metric_name, detector_type)` constraint.
- `detection_executions` — Audit log of scheduled and manual detection cycles.
- `anomalies` — Detected anomalies with `observed_value`, `expected_value`, `deviation_magnitude`, `severity`, `confidence`, `confidence_rationale`, `evidence_refs`, and `dedup_key`.
- `incidents` — Persistent operational incidents (`OPEN`, `ACKNOWLEDGED`, `INVESTIGATING`, `RESOLVED`, `CLOSED`) indexed by `(status, severity)`, `(service_id, status)`, and `dedup_key`.
- `incident_anomalies` — Many-to-many association linking correlated anomalies to incidents.
- `incident_events` — Immutable lifecycle timeline events.
- `incident_notes` — Engineer investigation notes.

### Investigation & Knowledge Base Tables (Phase 4)
- `investigations` — Bounded investigation sessions (`PENDING`, `RUNNING`, `COMPLETED`, `PARTIAL`, `FAILED`, `CANCELLED`) with step/tool/LLM counters and duration.
- `investigation_steps` — Ordered workflow step execution records.
- `investigation_evidence` — Deduplicated evidence (`(investigation_id, evidence_type, source_record_id)` unique) linked to real stored records.
- `investigation_findings` — Categorized findings (`CONFIRMED_OBSERVATION`, `STRONG_HYPOTHESIS`, `WEAK_HYPOTHESIS`, `UNKNOWN_INFORMATION`).
- `investigation_root_causes` — Ranked root-cause hypotheses with confidence categories (`HIGH`, `MEDIUM`, `LOW`, `INSUFFICIENT_EVIDENCE`).
- `knowledge_documents` & `knowledge_chunks` — SHA-256 deduplicated documents and embedded chunks for RAG retrieval.

### Remediation & Verification Tables (Phase 5)
- `remediation_policies` — Configurable per-action RBAC, approval, and hourly rate-limit policies.
- `remediation_proposals` — Risk-assessed proposals with expiration, preconditions, and evidence links.
- `remediation_approvals` — Human approval/rejection decisions with unique `(proposal_id, approver_id)` replay guard.
- `remediation_executions` — Idempotent execution records (`idempotency_key` unique) storing `previous_state` and `new_state`.
- `remediation_execution_events` — Auditable remediation lifecycle timeline.
- `remediation_rollbacks` — Rollback execution records for rollback-capable actions.
- `recovery_verifications` & `recovery_observations` — Baseline vs. post-remediation telemetry checks.

## Retention & Modular Storage
- `TELEMETRY_RETENTION_HOURS` (default `168` hours / 7 days) controls expiration.
- `purge_expired_telemetry()` (`POST /api/v1/telemetry/retention/purge`) deletes records older than the cutoff across logs, metrics, and spans.
- `TelemetryStore` protocol (`app/telemetry/storage.py`) decouples ingestion from SQLAlchemy so specialized backends (Loki, Tempo) can be integrated later without API or service redesign.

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

## Anomaly Detection (`/api/v1/detection*`)
- `GET /api/v1/detections` — Paginated list of anomalies (`service_name`, `metric_name`, `detector_type`, `severity`, `is_simulated`).
- `GET /api/v1/detections/{detection_id}` — Single anomaly record with evidence references.
- `POST /api/v1/detection/run` (`admin`, `sre`, `engineer`) — Trigger an on-demand detection cycle (`service_name`, `include_simulated`, `lookback_minutes`).
- `GET /api/v1/detection/rules` — List persistent detection rules.
- `PUT /api/v1/detection/rules/{rule_id}` (`admin`, `sre`) — Update rule thresholds, windows, or cooldowns.

## Incident Management (`/api/v1/incidents`)
- `GET /api/v1/incidents/overview` — Live aggregate counts (active, critical, high, acknowledged, resolved, 24h anomalies).
- `GET /api/v1/incidents` — Paginated incident list (`status`, `severity`, `service_name`, `search`, `is_simulated`).
- `POST /api/v1/incidents` (`admin`, `sre`, `engineer`) — Manually create an incident.
- `GET /api/v1/incidents/{incident_id}` — Full incident detail (anomalies, timeline events, notes).
- `PATCH /api/v1/incidents/{incident_id}/status` (`admin`, `sre`, `engineer`) — Validated status transition.
- `PATCH /api/v1/incidents/{incident_id}/severity` (`admin`, `sre`) — Update incident severity.
- `POST /api/v1/incidents/{incident_id}/acknowledge` (`admin`, `sre`, `engineer`) — Acknowledge an `OPEN` incident.
- `POST /api/v1/incidents/{incident_id}/assign` (`admin`, `sre`) — Assign incident to a user.
- `POST /api/v1/incidents/{incident_id}/notes` (`admin`, `sre`, `engineer`) — Add an investigation note.
- `POST /api/v1/incidents/{incident_id}/resolve` (`admin`, `sre`, `engineer`) — Resolve with required `resolution_summary`.
- `POST /api/v1/incidents/{incident_id}/close` (`admin`, `sre`) — Permanently close an incident.
- `GET /api/v1/incidents/{incident_id}/events` — Auditable lifecycle event timeline.

## Investigations (`/api/v1`)
- `POST /api/v1/incidents/{incident_id}/investigations` (`admin`, `sre`, `engineer`) — Create and optionally run a bounded investigation.
- `GET /api/v1/investigations` — Paginated list of investigations (`incident_id`, `status`).
- `GET /api/v1/investigations/{investigation_id}` — Complete investigation workspace (steps, evidence, findings, root causes).
- `POST /api/v1/investigations/{investigation_id}/run` (`admin`, `sre`, `engineer`) — Execute a `PENDING` or `FAILED` investigation.
- `POST /api/v1/investigations/{investigation_id}/cancel` (`admin`, `sre`, `engineer`) — Cancel a `PENDING` or `RUNNING` investigation.
- `GET /api/v1/investigations/{investigation_id}/evidence` — Verified evidence items.
- `GET /api/v1/investigations/{investigation_id}/findings` — Structured findings.
- `GET /api/v1/investigations/{investigation_id}/report` — Structured investigation report.

## Knowledge Base (`/api/v1/knowledge`)
- `POST /api/v1/knowledge/documents` (`admin`, `sre`, `engineer`) — Multipart upload (`.md`, `.txt`, `.pdf`, max 5 MiB).
- `GET /api/v1/knowledge/documents` — Paginated list of indexed documents.
- `GET /api/v1/knowledge/documents/{document_id}` — Document metadata.
- `DELETE /api/v1/knowledge/documents/{document_id}` (`admin`, `sre`) — Delete document and chunks.
- `POST /api/v1/knowledge/documents/{document_id}/reindex` (`admin`, `sre`, `engineer`) — Re-chunk and re-embed document.
- `POST /api/v1/knowledge/search` — Semantic search returning source-attributed chunks.

## Controlled Remediation & Verification (`/api/v1`)
- `POST /api/v1/incidents/{incident_id}/remediations` (`admin`, `sre`, `engineer`) — Generate risk-assessed proposal.
- `GET /api/v1/remediations` — Paginated list of proposals (`incident_id`, `status`).
- `GET /api/v1/remediations/{proposal_id}` — Full proposal detail, approvals, executions, events, and verification.
- `POST /api/v1/remediations/{proposal_id}/submit` & `/cancel` (`admin`, `sre`, `engineer`).
- `POST /api/v1/remediations/{proposal_id}/approve` & `/reject` (`admin`, `sre`) — Explicit human approval/rejection.
- `GET /api/v1/remediations/{proposal_id}/approvals` — Approval decision history.
- `POST /api/v1/remediations/{proposal_id}/execute` (`admin`, `sre`) — Idempotent simulator execution.
- `GET /api/v1/remediations/{proposal_id}/executions` & `/{execution_id}` — Execution records.
- `POST /api/v1/remediations/{proposal_id}/rollback` (`admin`, `sre`) — Execute registered rollback handler.
- `POST /api/v1/remediations/{proposal_id}/verify` & `GET /verification` — Telemetry-based recovery verification.
- `GET /api/v1/remediation/policies` & `PUT /api/v1/remediation/policies/{policy_id}` (`admin`, `sre`).

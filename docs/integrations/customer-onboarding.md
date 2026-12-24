# End-to-End Customer Onboarding Guide

This guide walks an external developer through connecting an application to TracePilot from account setup to verified recovery.

## 1. Register & Create Organization / Project
1. Register or sign in at `https://<your-domain>/login`.
2. Create an organization (`POST /api/v1/organizations`).
3. Create a project under that organization (`POST /api/v1/organizations/{org_id}/projects`) with environment `production`, `staging`, or `development`.

## 2. Generate an Ingestion Credential
1. Open `/integrations` (or call `POST /api/v1/projects/{project_id}/credentials`).
2. Copy the `tp_ingest_...` token immediately — it is stored as a SHA-256 hash and never shown again.

## 3. Configure OpenTelemetry SDK or Collector
- **Direct OTLP/HTTP (Python example)**:
  ```bash
  pip install opentelemetry-distro opentelemetry-exporter-otlp-proto-http
  export OTEL_SERVICE_NAME="my-service"
  export OTEL_EXPORTER_OTLP_PROTOCOL="http/protobuf"
  export OTEL_EXPORTER_OTLP_ENDPOINT="https://<your-domain>"
  export OTEL_EXPORTER_OTLP_HEADERS="Authorization=Bearer <tp_ingest_token>"
  ```
- **OpenTelemetry Collector**: Use `deploy/otel-collector/otel-collector-config.yaml` with `TRACEPILOT_ENDPOINT=https://<your-domain>` and `TRACEPILOT_INGEST_KEY=<tp_ingest_token>`.

## 4. Verify Connection & Explorer
1. Click **Test Connection** in `/integrations` (or call `POST /api/v1/projects/{project_id}/verify-connection`) to confirm `status: CONNECTED` and persisted `traces`, `metrics`, and `logs`.
2. Inspect live telemetry in **Logs Explorer**, **Metrics Explorer**, and **Distributed Traces**.

## 5. Detection, Investigation & Controlled Remediation
1. When an anomaly (e.g., latency spike or HTTP 500 surge) is ingested, the detection engine creates or correlates an incident under `/incidents`.
2. Trigger **AI Investigation** (`/investigations`) to collect telemetry evidence and produce a grounded root-cause analysis.
3. Review the proposed remediation action, approve it with an authorized `admin`/`sre` user, execute in the controlled simulator, and confirm recovery via newly ingested telemetry.

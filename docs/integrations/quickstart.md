# TracePilot Developer Integration & OpenTelemetry Guide

## 1. Supported Protocols & Endpoints

TracePilot exposes an authenticated **OTLP/HTTP** ingestion gateway compatible with official OpenTelemetry SDKs and the OpenTelemetry Collector `otlphttp` exporter:

- **Traces**: `POST /v1/traces`
- **Metrics**: `POST /v1/metrics`
- **Logs**: `POST /v1/logs`
- **Content Types**: `application/x-protobuf` (recommended), `application/json`
- **Compression**: `Content-Encoding: gzip` supported (with bounded decompression limit)
- **Authentication**: `Authorization: Bearer tp_ing_<token>` or `X-TracePilot-Key: tp_ing_<token>`

> **Note**: OTLP/gRPC (`:4317`) is terminated at the customer-side OpenTelemetry Collector (`deploy/otel-collector/otel-collector-config.yaml`), which forwards batched, redacted OTLP/HTTP (`gzip`) over TLS to TracePilot.

---

## 2. Quickstart

1. Sign in to TracePilot and open **Integrations** (`/integrations`).
2. Create an **Organization** and an environment-scoped **Project** (`production`, `staging`, or `development`).
3. Generate a project-scoped **Ingestion Credential** (`tp_ing_...`). Copy the token immediately — it is hashed with SHA-256 on the server and never shown again.
4. Configure your application or Collector with `TRACEPILOT_ENDPOINT` and `TRACEPILOT_INGEST_KEY`.
5. Verify connection health on `/integrations` (transitions from `disconnected` to `connected` when authenticated telemetry arrives within the freshness window).

---

## 3. Language Support Matrix & SDK Examples

| Integration | Documentation | Local Test | E2E Verified |
|---|---|---|---|
| Python | Complete | PASS (FastAPI + 3 signals) | PASS |
| Node.js | Reference | NOT TESTED live | NOT TESTED |
| Java | Reference | NOT TESTED live | NOT TESTED |
| Go | Reference | BLOCKED (no Go toolchain) | NOT TESTED |
| .NET | Reference | NOT TESTED live | NOT TESTED |
| OpenTelemetry Collector | Complete | YAML only (no Docker on Windows host) | Configured in CI |

Tested reference implementations are located in `examples/`:

- **Python**: `examples/python/app.py` (`opentelemetry-api`, `opentelemetry-sdk`, `opentelemetry-exporter-otlp-proto-http`)
- **Node.js**: `examples/nodejs/index.mjs` (`@opentelemetry/sdk-node`, `@opentelemetry/exporter-*-otlp-proto`)
- **Java**: `examples/java/TelemetrySetup.java` (`io.opentelemetry:opentelemetry-sdk`, `opentelemetry-exporter-otlp`)
- **Go**: `examples/go/main.go` (`go.opentelemetry.io/otel`, `otlptracehttp`, `otlpmetrichttp`, `otlploghttp`)

All examples configure `Authorization: Bearer $TRACEPILOT_INGEST_KEY`, emit traces, metrics, and logs, and call provider `shutdown()` on exit.

---

## 4. OpenTelemetry Collector Deployment (Docker & Kubernetes)

Use `deploy/otel-collector/otel-collector-config.yaml`:

- **Docker**:
  ```bash
  docker run --rm -p 4317:4317 -p 4318:4318 -p 13133:13133 \
    -e TRACEPILOT_ENDPOINT=https://tracepilot.example.com \
    -e TRACEPILOT_INGEST_KEY=tp_ing_your_key \
    -v $(pwd)/deploy/otel-collector/otel-collector-config.yaml:/etc/otelcol-contrib/config.yaml:ro \
    otel/opentelemetry-collector-contrib:latest
  ```
- **Kubernetes**: Deploy `otel/opentelemetry-collector-contrib` as a DaemonSet or Deployment, mount `otel-collector-config.yaml` via a `ConfigMap`, and inject `TRACEPILOT_INGEST_KEY` from a `Secret`.

---

## 5. Credential Security & Data Governance

- **Hashing**: Only SHA-256 hashes of `tp_ing_...` tokens are stored (`integration_credentials.token_hash`).
- **Scope Separation**: Ingestion tokens are strictly scoped to `ingest` and are rejected (`401`) on all dashboard/user endpoints.
- **Rotation & Revocation**: Tokens can be rotated (revoking the old key and issuing a new one) or revoked immediately.
- **Abuse Protection**: Enforces `MAX_PAYLOAD_BYTES` (`413`), per-credential rate limits (`429`), daily organization quotas (`429`), optional `OTLP_REQUIRE_TLS=true` (`403` on non-HTTPS), and `IntegrationSecurityEvent` auditing.
- **Redaction & Customer Responsibility**: TracePilot redacts common secrets (`Bearer` tokens, `password=`, API keys, PII patterns) at ingestion and in the Collector config, and does not collect source code, env dumps, file contents, or DB contents by default. However, customers remain responsible for configuring SDK/Collector filtering so sensitive fields are not emitted in custom attributes or log messages.

---

## 6. Troubleshooting

- **`401 Unauthorized`**: Token is missing, malformed, revoked, or expired. Rotate or generate a new key in `/integrations`.
- **`403 Forbidden`**: `OTLP_REQUIRE_TLS=true` is enabled and the request did not arrive over HTTPS (`X-Forwarded-Proto: https`).
- **`413 Content Too Large`**: Batch exceeds `MAX_PAYLOAD_BYTES`. Lower `send_batch_size` in your Collector or SDK.
- **`429 Too Many Requests`**: Credential rate limit or organization daily event quota exceeded.
- **Status shows `Disconnected`**: No authenticated telemetry has been received within `OTLP_FRESHNESS_WINDOW_SECONDS` (default `300s`). Check `Recent Ingestion Security Events` in `/integrations`.

# Security Operations Guide

## 1. Secret Management & Rotation

- **Never** commit `.env.prod`, TLS private keys (`deploy/certs/privkey.pem`), or ingestion keys (`tp_ingest_...`) to Git.
- **`SECRET_KEY` (JWT)**: Rotate by generating a new 64-char hex value (`openssl rand -hex 32`), updating `.env.prod`, and restarting `backend`. Existing user sessions will require re-login.
- **`METRICS_AUTH_TOKEN`**: Rotate by updating `.env.prod`, updating your Prometheus scrape config, and restarting `backend`.
- **Ingestion Credentials (`tp_ingest_...`)**: Stored only as SHA-256 hashes in PostgreSQL; plaintext is shown once at creation. Rotate or revoke per-project credentials from `/integrations` or `POST /api/v1/projects/{project_id}/credentials/{cred_id}/rotate`.

## 2. Transport & Proxy Security

- Nginx (`deploy/nginx/tracepilot.conf`) terminates TLS 1.2/1.3, redirects all HTTP `:80` traffic to HTTPS `:443`, and sets:
  - `Strict-Transport-Security: max-age=31536000; includeSubDomains`
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Referrer-Policy: strict-origin-when-cross-origin`
- `OTLP_REQUIRE_TLS=true` and `TRUSTED_PROXIES` ensure `X-Forwarded-Proto: https` is honored **only** from trusted reverse-proxy CIDRs. Forged `X-Forwarded-Proto` headers from untrusted clients are rejected with `403`.

## 3. Data Redaction & Frontend Bundle Safety

- Sensitive tokens, authorization headers, passwords, and API keys are redacted before telemetry persistence and excluded from structured logs.
- Only `NEXT_PUBLIC_API_URL` is passed to the frontend build; no database, Redis, JWT, or ingestion secrets are embedded in Next.js client bundles.

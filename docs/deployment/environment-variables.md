# Environment Variable Reference

## Required in Production (`docker-compose.prod.yml`)

| Variable | Description | Example |
| :--- | :--- | :--- |
| `POSTGRES_USER` | PostgreSQL username | `tracepilot` |
| `POSTGRES_PASSWORD` | Strong PostgreSQL password | *(generated secret)* |
| `POSTGRES_DB` | PostgreSQL database name | `tracepilot` |
| `SECRET_KEY` | JWT signing key (min 32 chars; dev default rejected when `APP_ENV=production`) | `openssl rand -hex 32` |
| `METRICS_AUTH_TOKEN` | Bearer token required for `GET /metrics` in production | `openssl rand -hex 24` |
| `CORS_ORIGINS` | Allowed browser origins (comma-separated) | `https://tracepilot.example.com` |
| `NEXT_PUBLIC_API_URL` | Public HTTPS URL baked into frontend build and runtime | `https://tracepilot.example.com` |

## Security, OTLP & Retention Controls

| Variable | Default | Description |
| :--- | :--- | :--- |
| `APP_ENV` | `development` | `development`, `test`, `staging`, or `production` |
| `OTLP_REQUIRE_TLS` | `false` (`true` in prod Compose) | Reject non-HTTPS OTLP ingestion requests |
| `TRUSTED_PROXIES` | `""` (`172.16.0.0/12,10.0.0.0/8,127.0.0.1` in prod) | CIDRs/IPs trusted to supply `X-Forwarded-Proto` / `X-Forwarded-For` |
| `OTLP_RATE_LIMIT_PER_MINUTE` | `600` | Per-credential OTLP request rate limit |
| `OTLP_RATE_LIMIT_FAIL_OPEN` | `true` (`false` in prod Compose) | Fail-closed (`503`) if Redis is unavailable |
| `OTLP_DEFAULT_DAILY_QUOTA` | `100000` | Daily OTLP event quota per organization |
| `TELEMETRY_RETENTION_HOURS` | `168` | Telemetry retention window in hours |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `10` / `20` | PostgreSQL async connection pool sizing |
| `DB_POOL_TIMEOUT` / `DB_POOL_RECYCLE` | `5.0` / `1800` | Pool checkout timeout (s) and recycle interval (s) |

## Self-Observability & LLM

| Variable | Default | Description |
| :--- | :--- | :--- |
| `OTEL_ENABLED` | `true` | Enable OpenTelemetry FastAPI instrumentation |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `""` | Optional OTLP HTTP endpoint for TracePilot's own spans |
| `LLM_PROVIDER` | `none` | `none`, `deterministic`, `ollama`, `gemini`, `openai`, `anthropic` |

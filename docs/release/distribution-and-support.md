# TracePilot Package Distribution & Release Strategy

## 1. Package Matrix & Publication Status

| Artifact | Location | Status |
|---|---|---|
| `@tracepilot/integration-core` | `packages/integration-core/` | Built & unit-tested locally (not published to public npm) |
| `@tracepilot/cli` | `packages/cli/` | Built & unit-tested locally (not published to public npm) |
| `@tracepilot/mcp-server` | `packages/mcp-server/` | Built & stdio MCP protocol-tested locally (not published to public npm) |
| OpenTelemetry Collector Config | `deploy/otel-collector/otel-collector-config.yaml` | Versioned in repository |
| Dockerfiles & Compose | `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile` | Versioned in repository |

> **SDK Policy**: TracePilot uses official OpenTelemetry SDKs (`opentelemetry-sdk`, `@opentelemetry/sdk-node`, `io.opentelemetry:opentelemetry-sdk`, `go.opentelemetry.io/otel`) rather than maintaining redundant proprietary language SDKs.

---

## 2. Release Engineering Standards

- **Versioning**: Semantic Versioning (`MAJOR.MINOR.PATCH`).
- **Dependency Scanning**: `npm audit` for Node.js packages and `ruff` / `pip-audit` for Python dependencies in CI.
- **Integrity**: Release tarballs include SHA-256 checksums (`sha256sum`) and npm provenance (`--provenance`) when published via GitHub Actions OIDC.
- **Installation (Local Monorepo)**:
  ```bash
  cd packages/integration-core && npm install && npm run build
  cd ../cli && npm install && npm run build && npm link
  cd ../mcp-server && npm install && npm run build
  ```
- **Uninstallation**:
  ```bash
  tracepilot uninstall
  npm unlink -g @tracepilot/cli
  ```
- **Support Policy**: Current `v1.0` release is supported; breaking API or CLI changes require a minimum 90-day deprecation notice.

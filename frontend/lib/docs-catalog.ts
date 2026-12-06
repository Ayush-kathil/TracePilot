export interface DocCodeTab {
  label: string;
  language: string;
  code: string;
}

export interface DocSectionBlock {
  heading: string;
  paragraphs?: string[];
  bullets?: string[];
  callout?: { tone: "info" | "warning"; text: string };
  code?: { language: string; title?: string; content: string };
  tabs?: DocCodeTab[];
  table?: { headers: string[]; rows: string[][] };
}

export interface DocPage {
  slug: string;
  category:
    | "Getting Started"
    | "Integrations"
    | "OpenTelemetry"
    | "CLI"
    | "API Reference"
    | "Security";
  title: string;
  summary: string;
  sections: DocSectionBlock[];
  related: string[];
}

export const DOC_CATEGORIES: DocPage["category"][] = [
  "Getting Started",
  "Integrations",
  "OpenTelemetry",
  "CLI",
  "API Reference",
  "Security",
];

export const DOC_PAGES: DocPage[] = [
  {
    slug: "introduction",
    category: "Getting Started",
    title: "Introduction & Core Concepts",
    summary:
      "Vendor-neutral OpenTelemetry observability, multi-tenant project isolation, AI-grounded root-cause analysis, and controlled remediation.",
    sections: [
      {
        heading: "Platform Architecture",
        paragraphs: [
          "TracePilot ingests logs, metrics, and distributed traces over authenticated OTLP/HTTP (protobuf and JSON) and REST APIs. Every telemetry record is bound to an Organization and Project derived strictly from the validated ingestion credential.",
        ],
        bullets: [
          "Organizations: Top-level tenant boundary with daily event quotas and role-based membership.",
          "Projects: Environment-scoped observability workspaces (production, staging, development).",
          "Ingestion Credentials: SHA-256 hashed tokens prefixed with tp_ing_ scoped strictly to telemetry ingestion.",
          "OTLP/HTTP Gateway: Authenticated /v1/traces, /v1/metrics, and /v1/logs endpoints with gzip support and secret redaction.",
        ],
      },
      {
        heading: "First Integration Workflow",
        paragraphs: [
          "Connect your first service in under five minutes via the Interactive Connection Wizard (/integrations), the @tracepilot/cli, or your AI coding assistant using the TracePilot MCP server.",
        ],
        tabs: [
          {
            label: "Python",
            language: "bash",
            code: "pip install opentelemetry-api opentelemetry-sdk opentelemetry-exporter-otlp-proto-http\nexport TRACEPILOT_ENDPOINT=http://localhost:8000\nexport TRACEPILOT_INGEST_KEY=tp_ing_your_key\npython examples/python/app.py",
          },
          {
            label: "Node.js",
            language: "bash",
            code: "npm install @opentelemetry/api @opentelemetry/sdk-node @opentelemetry/exporter-trace-otlp-proto\nexport TRACEPILOT_ENDPOINT=http://localhost:8000\nexport TRACEPILOT_INGEST_KEY=tp_ing_your_key\nnode examples/nodejs/index.mjs",
          },
          {
            label: "CLI",
            language: "bash",
            code: "npx @tracepilot/cli login\nnpx @tracepilot/cli init\nnpx @tracepilot/cli doctor",
          },
        ],
      },
    ],
    related: ["orgs-and-projects", "otel-collector", "cli-overview"],
  },
  {
    slug: "orgs-and-projects",
    category: "Getting Started",
    title: "Organizations, Projects & First Signals",
    summary:
      "How multi-tenant isolation works and how to verify your first logs, metrics, and traces.",
    sections: [
      {
        heading: "Tenant Isolation Model",
        paragraphs: [
          "Every telemetry item (TelemetryEvent, MetricPoint, TraceSpan) carries organization_id and project_id foreign keys. Cross-tenant queries are blocked at the API layer by organization membership checks.",
        ],
        callout: {
          tone: "warning",
          text: "Client-supplied tenant headers (such as X-Project-Id) are ignored during OTLP ingestion. Tenant identity is always derived from the SHA-256 hash of your Authorization: Bearer tp_ing_... credential.",
        },
      },
      {
        heading: "Verifying First Logs, Metrics & Traces",
        bullets: [
          "Open /integrations and select your Organization and Project.",
          "Check Connection Health: status transitions to Connected once authenticated telemetry arrives within the freshness window (default 300s).",
          "Click View Logs (/explorer?project_id=...), View Metrics (/metrics?project_id=...), or View Traces (/traces?project_id=...) to inspect ingested records.",
        ],
      },
    ],
    related: ["introduction", "security-architecture"],
  },
  {
    slug: "sdk-integrations",
    category: "Integrations",
    title: "Language SDKs (Python, Node.js, Java, Go, .NET)",
    summary:
      "Official OpenTelemetry SDK configurations tested against TracePilot's /v1/{traces,metrics,logs} endpoints.",
    sections: [
      {
        heading: "Supported Official SDKs",
        paragraphs: [
          "TracePilot uses standard OpenTelemetry SDKs and OTLP/HTTP exporters—no proprietary vendor agent is required.",
        ],
        tabs: [
          {
            label: "Python",
            language: "python",
            code: `from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource, SERVICE_NAME
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

headers = {"Authorization": f"Bearer {os.environ['TRACEPILOT_INGEST_KEY']}"}
tp = TracerProvider(resource=Resource.create({SERVICE_NAME: "checkout-python"}))
tp.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(
    endpoint=f"{os.environ['TRACEPILOT_ENDPOINT']}/v1/traces", headers=headers
)))
trace.set_tracer_provider(tp)`,
          },
          {
            label: "Node.js",
            language: "javascript",
            code: `import { NodeSDK } from "@opentelemetry/sdk-node";
import { OTLPTraceExporter } from "@opentelemetry/exporter-trace-otlp-proto";

const sdk = new NodeSDK({
  serviceName: "orders-nodejs",
  traceExporter: new OTLPTraceExporter({
    url: \`\${process.env.TRACEPILOT_ENDPOINT}/v1/traces\`,
    headers: { Authorization: \`Bearer \${process.env.TRACEPILOT_INGEST_KEY}\` },
  }),
});
sdk.start();`,
          },
          {
            label: "Java",
            language: "java",
            code: `OtlpHttpSpanExporter exporter = OtlpHttpSpanExporter.builder()
    .setEndpoint(System.getenv("TRACEPILOT_ENDPOINT") + "/v1/traces")
    .addHeader("Authorization", "Bearer " + System.getenv("TRACEPILOT_INGEST_KEY"))
    .build();`,
          },
          {
            label: "Go",
            language: "go",
            code: `exp, _ := otlptracehttp.New(ctx,
    otlptracehttp.WithEndpoint("localhost:8000"),
    otlptracehttp.WithHeaders(map[string]string{
        "Authorization": "Bearer " + os.Getenv("TRACEPILOT_INGEST_KEY"),
    }),
)`,
          },
          {
            label: ".NET",
            language: "csharp",
            code: `builder.Services.AddOpenTelemetry()
    .WithTracing(t => t.AddOtlpExporter(o => {
        o.Endpoint = new Uri($"{endpoint}/v1/traces");
        o.Protocol = OtlpExportProtocol.HttpProtobuf;
        o.Headers = $"Authorization=Bearer {Environment.GetEnvironmentVariable("TRACEPILOT_INGEST_KEY")}";
    }));`,
          },
        ],
      },
      {
        heading: "Infrastructure Deployment Guides",
        table: {
          headers: ["Platform", "Recommended Pattern", "Secret Storage"],
          rows: [
            ["Docker", "Run otelcol-contrib sidecar container on app network", "Docker env / secrets"],
            ["Kubernetes", "DaemonSet or sidecar Collector mounting ConfigMap", "Kubernetes Secret"],
            ["Linux VM", "otelcol-contrib systemd service with TLS", "/etc/tracepilot/env (0600)"],
            ["AWS (ECS/EKS)", "Collector sidecar in Task Definition / Pod", "AWS Secrets Manager"],
            ["GCP / Azure", "Cloud Run / AKS Collector sidecar", "Secret Manager / Key Vault"],
          ],
        },
      },
    ],
    related: ["otel-collector", "introduction"],
  },
  {
    slug: "otel-collector",
    category: "OpenTelemetry",
    title: "OpenTelemetry Collector, Signals & Troubleshooting",
    summary:
      "Customer-side Collector pipeline, batching, memory limiting, PII redaction, context propagation, and troubleshooting.",
    sections: [
      {
        heading: "Recommended Collector Architecture",
        paragraphs: [
          "Applications export OTLP (gRPC :4317 or HTTP :4318) to a customer-side OpenTelemetry Collector, which batches, redacts sensitive attributes, and forwards compressed OTLP/HTTP over TLS to TracePilot.",
        ],
        code: {
          language: "yaml",
          title: "deploy/otel-collector/otel-collector-config.yaml",
          content: `exporters:
  otlphttp/tracepilot:
    endpoint: \${env:TRACEPILOT_ENDPOINT}
    compression: gzip
    headers:
      Authorization: "Bearer \${env:TRACEPILOT_INGEST_KEY}"
    retry_on_failure:
      enabled: true
      initial_interval: 1s
      max_interval: 30s`,
        },
      },
      {
        heading: "Resource Attributes, Sampling & Context Propagation",
        bullets: [
          "Required Resource Attributes: service.name and deployment.environment.",
          "Context Propagation: W3C TraceContext (traceparent / tracestate) is used across HTTP spans and correlated with logs via trace_id and span_id.",
          "Sampling: Configure tail or head sampling in your SDK/Collector (e.g., TraceIdRatioBasedSampler) before export.",
        ],
      },
      {
        heading: "Troubleshooting HTTP Status Codes",
        table: {
          headers: ["Status", "Cause", "Resolution"],
          rows: [
            ["401 Unauthorized", "Missing, invalid, revoked, or expired tp_ing_ token", "Generate or rotate key in /integrations"],
            ["403 Forbidden", "OTLP_REQUIRE_TLS=true and non-HTTPS request", "Use https:// endpoint or X-Forwarded-Proto: https"],
            ["413 Too Large", "Payload exceeds MAX_PAYLOAD_BYTES (default 1 MiB)", "Reduce Collector batch send_batch_size"],
            ["429 Rate/Quota", "Per-key RPM or organization daily quota exceeded", "Enable Collector retry_on_failure or raise quota"],
          ],
        },
      },
    ],
    related: ["sdk-integrations", "security-architecture"],
  },
  {
    slug: "cli-overview",
    category: "CLI",
    title: "@tracepilot/cli & MCP Server",
    summary:
      "Install, authenticate, initialize projects, validate configurations, and connect AI coding assistants via MCP.",
    sections: [
      {
        heading: "CLI Commands",
        paragraphs: [
          "The @tracepilot/cli package provides safe, configuration-oriented workflows with explicit approval prompts, --dry-run support, and rollback manifests.",
        ],
        table: {
          headers: ["Command", "Description"],
          rows: [
            ["tracepilot --version", "Print CLI version"],
            ["tracepilot login", "Authenticate and store user JWT in ~/.tracepilot/credentials.json (0600)"],
            ["tracepilot logout", "Remove local authentication credentials"],
            ["tracepilot projects list", "List accessible organizations and projects"],
            ["tracepilot init [--dry-run]", "Detect language/framework, preview plan, and write config files"],
            ["tracepilot connect", "Verify project health and OTLP endpoint connectivity"],
            ["tracepilot status", "Display project connection health and signal counts"],
            ["tracepilot doctor", "Run local config, API health, and OTLP gateway diagnostics"],
            ["tracepilot config validate", "Validate .tracepilot.json and Collector YAML"],
            ["tracepilot credentials rotate", "Rotate an active project ingestion key"],
            ["tracepilot uninstall", "Remove generated files via rollback manifest"],
          ],
        },
      },
      {
        heading: "MCP Server for AI Coding Assistants",
        paragraphs: [
          "The official TracePilot MCP server (@tracepilot/mcp-server) runs over stdio and shares the exact same @tracepilot/integration-core engine as the CLI. It exposes 7 narrowly scoped, read-only/plan-only tools without arbitrary shell execution or secret extraction.",
        ],
        bullets: [
          "detect_project — Detect language and framework without reading .env secrets.",
          "list_supported_integrations — Return supported SDKs, frameworks, and infra targets.",
          "get_integration_guide — Retrieve tested setup steps for a language/framework.",
          "generate_configuration — Produce config plan and snippets (never writes files silently).",
          "validate_configuration — Validate local config structure and endpoint URLs.",
          "check_connection — Query real project connection health.",
          "get_troubleshooting_guide — Return diagnostics for OTLP status codes and symptoms.",
        ],
      },
    ],
    related: ["introduction", "api-reference"],
  },
  {
    slug: "api-reference",
    category: "API Reference",
    title: "API Reference, Pagination, Rate Limits & Policy",
    summary:
      "Live OpenAPI 3.1 specification, authentication schemes, pagination, rate limits, and deprecation policy.",
    sections: [
      {
        heading: "Authentication Schemes",
        bullets: [
          "Dashboard & Management APIs (/api/v1/*): Authorization: Bearer <JWT_ACCESS_TOKEN>.",
          "OTLP Ingestion Gateway (/v1/{traces,metrics,logs}): Authorization: Bearer tp_ing_<token> or X-TracePilot-Key.",
          "Strict Separation: Ingestion tokens cannot access /api/v1/* management or query endpoints (401).",
        ],
      },
      {
        heading: "Pagination, Rate Limits & Error Format",
        bullets: [
          "Pagination: Query endpoints accept limit and offset and return { items, total, limit, offset }.",
          "Rate Limits: General API defaults to 120 req/min per IP; OTLP gateway defaults to 600 req/min per credential plus organization daily_quota_events.",
          "Error Format: Standard FastAPI JSON { detail: string } with HTTP 400, 401, 403, 404, 413, 429, or 503.",
          "Versioning & Deprecation: URL path versioning (/api/v1); breaking changes require a new version prefix and a minimum 90-day deprecation notice.",
        ],
      },
    ],
    related: ["cli-overview", "security-architecture"],
  },
  {
    slug: "security-architecture",
    category: "Security",
    title: "Security, Redaction & Vulnerability Reporting",
    summary:
      "Credential hashing, tenant isolation, TLS, secret redaction, configurable retention, and responsible disclosure.",
    sections: [
      {
        heading: "Operational Security Controls",
        bullets: [
          "Credential Hashing: Passwords use Argon2id; ingestion tokens use SHA-256 with CSPRNG generation and one-time plaintext display.",
          "Data Redaction: Bearer tokens, passwords, API keys, and PII patterns are redacted in both the Collector config and backend ingestion pipeline.",
          "Default Collection Scope: TracePilot does not collect source code, environment variable dumps, file contents, or database contents by default.",
          "Retention: Configurable TELEMETRY_RETENTION_HOURS with admin/SRE purge endpoint POST /api/v1/telemetry/retention/purge.",
          "Responsible Disclosure: Report security vulnerabilities to security@tracepilot.local (see /trust for full policy).",
        ],
      },
    ],
    related: ["orgs-and-projects", "api-reference"],
  },
];

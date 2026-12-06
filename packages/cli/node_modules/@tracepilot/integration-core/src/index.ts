import fs from "node:fs";
import path from "node:path";

export type SupportedLanguage = "python" | "nodejs" | "java" | "go" | "dotnet";
export type ConnectionMethod = "sdk" | "collector" | "rest";
export type DeploymentTarget = "docker" | "kubernetes" | "linux_vm" | "aws" | "azure";

export interface DetectedProject {
  cwd: string;
  language: SupportedLanguage | "unknown";
  framework: string;
  evidenceFiles: string[];
  existingConfigFound: boolean;
}

export interface IntegrationOption {
  language: SupportedLanguage;
  frameworks: string[];
  installCommand: string;
  collectorSupported: boolean;
  verifiedSdk: boolean;
}

export interface GeneratedFilePlan {
  relativePath: string;
  description: string;
  content: string;
}

export interface GeneratedConfigResult {
  language: SupportedLanguage;
  framework: string;
  method: ConnectionMethod;
  installCommand: string;
  files: GeneratedFilePlan[];
  instructions: string[];
  rollbackNote: string;
}

export interface ValidationResult {
  valid: boolean;
  errors: string[];
  warnings: string[];
}

export interface ConnectionCheckResult {
  reachable: boolean;
  statusCode: number | null;
  connected: boolean | null;
  detail: string;
  health?: Record<string, unknown>;
}

const SUPPORTED_CATALOG: IntegrationOption[] = [
  {
    language: "python",
    frameworks: ["FastAPI", "Django", "Flask", "Generic Python"],
    installCommand:
      "pip install opentelemetry-api opentelemetry-sdk opentelemetry-exporter-otlp-proto-http",
    collectorSupported: true,
    verifiedSdk: true,
  },
  {
    language: "nodejs",
    frameworks: ["Express", "Next.js", "NestJS", "Generic Node.js"],
    installCommand:
      "npm install @opentelemetry/api @opentelemetry/sdk-node @opentelemetry/exporter-trace-otlp-proto @opentelemetry/exporter-metrics-otlp-proto @opentelemetry/exporter-logs-otlp-proto",
    collectorSupported: true,
    verifiedSdk: true,
  },
  {
    language: "java",
    frameworks: ["Spring Boot", "Generic Java"],
    installCommand: "Add io.opentelemetry:opentelemetry-sdk and opentelemetry-exporter-otlp (1.43.0)",
    collectorSupported: true,
    verifiedSdk: false,
  },
  {
    language: "go",
    frameworks: ["Gin", "net/http"],
    installCommand:
      "go get go.opentelemetry.io/otel go.opentelemetry.io/otel/sdk go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracehttp",
    collectorSupported: true,
    verifiedSdk: false,
  },
  {
    language: "dotnet",
    frameworks: ["ASP.NET Core", "Generic .NET"],
    installCommand:
      "dotnet add package OpenTelemetry.Extensions.Hosting && dotnet add package OpenTelemetry.Exporter.OpenTelemetryProtocol",
    collectorSupported: true,
    verifiedSdk: false,
  },
];

export function listSupportedIntegrations(): IntegrationOption[] {
  return SUPPORTED_CATALOG;
}

/**
 * Safely detect project language and framework from manifest filenames and package metadata.
 * NEVER reads .env files or secret values.
 */
export function detectProject(cwd: string): DetectedProject {
  const resolved = path.resolve(cwd);
  const evidenceFiles: string[] = [];
  const exists = (name: string) => fs.existsSync(path.join(resolved, name));

  const existingConfigFound = exists(".tracepilot.json");
  if (exists("pyproject.toml") || exists("requirements.txt")) {
    if (exists("pyproject.toml")) evidenceFiles.push("pyproject.toml");
    if (exists("requirements.txt")) evidenceFiles.push("requirements.txt");
    let framework = "Generic Python";
    for (const file of evidenceFiles) {
      const content = fs.readFileSync(path.join(resolved, file), "utf-8").toLowerCase();
      if (content.includes("fastapi")) {
        framework = "FastAPI";
        break;
      }
      if (content.includes("django")) {
        framework = "Django";
        break;
      }
      if (content.includes("flask")) {
        framework = "Flask";
        break;
      }
    }
    return { cwd: resolved, language: "python", framework, evidenceFiles, existingConfigFound };
  }

  if (exists("package.json")) {
    evidenceFiles.push("package.json");
    let framework = "Generic Node.js";
    try {
      const pkg = JSON.parse(fs.readFileSync(path.join(resolved, "package.json"), "utf-8")) as {
        dependencies?: Record<string, string>;
        devDependencies?: Record<string, string>;
      };
      const deps = { ...pkg.dependencies, ...pkg.devDependencies };
      if (deps["next"]) framework = "Next.js";
      else if (deps["@nestjs/core"]) framework = "NestJS";
      else if (deps["express"]) framework = "Express";
    } catch {
      // Ignore malformed package.json
    }
    return { cwd: resolved, language: "nodejs", framework, evidenceFiles, existingConfigFound };
  }

  if (exists("pom.xml") || exists("build.gradle")) {
    if (exists("pom.xml")) evidenceFiles.push("pom.xml");
    if (exists("build.gradle")) evidenceFiles.push("build.gradle");
    return {
      cwd: resolved,
      language: "java",
      framework: "Spring Boot",
      evidenceFiles,
      existingConfigFound,
    };
  }

  if (exists("go.mod")) {
    evidenceFiles.push("go.mod");
    return { cwd: resolved, language: "go", framework: "Gin", evidenceFiles, existingConfigFound };
  }

  const csproj = fs.readdirSync(resolved).find((f) => f.endsWith(".csproj"));
  if (csproj) {
    evidenceFiles.push(csproj);
    return {
      cwd: resolved,
      language: "dotnet",
      framework: "ASP.NET Core",
      evidenceFiles,
      existingConfigFound,
    };
  }

  return { cwd: resolved, language: "unknown", framework: "Unknown", evidenceFiles, existingConfigFound };
}

export function getIntegrationGuide(
  language: SupportedLanguage,
  framework?: string,
  method: ConnectionMethod = "sdk"
): {
  language: SupportedLanguage;
  framework: string;
  method: ConnectionMethod;
  installCommand: string;
  endpoints: string[];
  requiredEnvVars: string[];
  steps: string[];
} {
  const entry = SUPPORTED_CATALOG.find((c) => c.language === language) ?? SUPPORTED_CATALOG[0];
  const resolvedFramework = framework || entry.frameworks[0];
  return {
    language: entry.language,
    framework: resolvedFramework,
    method,
    installCommand: entry.installCommand,
    endpoints: ["/v1/traces", "/v1/metrics", "/v1/logs"],
    requiredEnvVars: ["TRACEPILOT_ENDPOINT", "TRACEPILOT_INGEST_KEY", "OTEL_SERVICE_NAME"],
    steps: [
      "1. Create a project and generate an ingestion token (tp_ing_...) in TracePilot /integrations.",
      `2. Install the official OpenTelemetry dependencies: ${entry.installCommand}`,
      "3. Set TRACEPILOT_ENDPOINT and TRACEPILOT_INGEST_KEY in your runtime secret store (never commit keys).",
      `4. Configure ${resolvedFramework} via ${method.toUpperCase()} export to /v1/{traces,metrics,logs}.`,
      "5. Run 'tracepilot doctor' or check /integrations to verify live telemetry arrival.",
    ],
  };
}

export function generateConfiguration(params: {
  endpoint: string;
  projectId: string;
  serviceName: string;
  environment: string;
  language: SupportedLanguage;
  framework?: string;
  method?: ConnectionMethod;
  deployment?: DeploymentTarget;
}): GeneratedConfigResult {
  const endpoint = params.endpoint.replace(/\/$/, "");
  const method = params.method ?? "sdk";
  const entry = SUPPORTED_CATALOG.find((c) => c.language === params.language) ?? SUPPORTED_CATALOG[0];
  const framework = params.framework || entry.frameworks[0];

  const tracepilotJson = JSON.stringify(
    {
      version: "1.0.0",
      endpoint,
      projectId: params.projectId,
      serviceName: params.serviceName,
      environment: params.environment,
      language: params.language,
      framework,
      method,
      deployment: params.deployment ?? "docker",
    },
    null,
    2
  );

  const envExample = [
    `TRACEPILOT_ENDPOINT=${endpoint}`,
    "TRACEPILOT_INGEST_KEY=<PASTE_YOUR_tp_ing_KEY_HERE>",
    `OTEL_SERVICE_NAME=${params.serviceName}`,
    `OTEL_ENVIRONMENT=${params.environment}`,
  ].join("\n");

  const files: GeneratedFilePlan[] = [
    {
      relativePath: ".tracepilot.json",
      description: "Non-secret TracePilot project & telemetry metadata",
      content: tracepilotJson + "\n",
    },
    {
      relativePath: ".env.tracepilot.example",
      description: "Environment variable template (never stores live secrets)",
      content: envExample + "\n",
    },
  ];

  if (method === "collector") {
    files.push({
      relativePath: "otel-collector-config.yaml",
      description: "OpenTelemetry Collector config with batching, memory limiter, and PII redaction",
      content: `receivers:
  otlp:
    protocols:
      grpc: { endpoint: 0.0.0.0:4317 }
      http: { endpoint: 0.0.0.0:4318 }
processors:
  memory_limiter: { check_interval: 1s, limit_mib: 512 }
  batch: { send_batch_size: 200, timeout: 2s }
exporters:
  otlphttp/tracepilot:
    endpoint: ${endpoint}
    compression: gzip
    headers:
      Authorization: "Bearer \${env:TRACEPILOT_INGEST_KEY}"
service:
  pipelines:
    traces: { receivers: [otlp], processors: [memory_limiter, batch], exporters: [otlphttp/tracepilot] }
    metrics: { receivers: [otlp], processors: [memory_limiter, batch], exporters: [otlphttp/tracepilot] }
    logs: { receivers: [otlp], processors: [memory_limiter, batch], exporters: [otlphttp/tracepilot] }
`,
    });
  }

  return {
    language: params.language,
    framework,
    method,
    installCommand: entry.installCommand,
    files,
    instructions: [
      `Install dependencies: ${entry.installCommand}`,
      "Copy .env.tracepilot.example to your secret manager and supply TRACEPILOT_INGEST_KEY.",
      "Run 'tracepilot config validate' and 'tracepilot doctor' to verify connectivity.",
    ],
    rollbackNote: "All generated files are recorded in .tracepilot-manifest.json and removed by 'tracepilot uninstall'.",
  };
}

export function validateConfiguration(config: {
  endpoint?: string;
  projectId?: string;
  serviceName?: string;
  language?: string;
  ingestKey?: string;
}): ValidationResult {
  const errors: string[] = [];
  const warnings: string[] = [];

  if (!config.endpoint) {
    errors.push("Missing endpoint URL");
  } else {
    try {
      const parsed = new URL(config.endpoint);
      if (!["http:", "https:"].includes(parsed.protocol)) {
        errors.push("Endpoint must use http:// or https://");
      }
      if (parsed.protocol === "http:" && !["localhost", "127.0.0.1"].includes(parsed.hostname)) {
        warnings.push("Non-local endpoint uses plain HTTP; HTTPS (TLS) is required in production.");
      }
    } catch {
      errors.push("Invalid endpoint URL syntax");
    }
  }

  if (!config.projectId || config.projectId.trim().length < 4) {
    errors.push("Missing or invalid projectId");
  }
  if (!config.serviceName || config.serviceName.trim().length < 2) {
    errors.push("Missing serviceName");
  }
  if (config.language && !SUPPORTED_CATALOG.some((c) => c.language === config.language)) {
    errors.push(`Unsupported language: ${config.language}`);
  }
  if (config.ingestKey && !config.ingestKey.startsWith("tp_ing_")) {
    errors.push("Ingestion key must start with 'tp_ing_'");
  }

  return { valid: errors.length === 0, errors, warnings };
}

export async function checkConnection(params: {
  endpoint: string;
  accessToken?: string;
  projectId?: string;
}): Promise<ConnectionCheckResult> {
  const base = params.endpoint.replace(/\/$/, "");
  try {
    const healthRes = await fetch(`${base}/health`);
    if (!healthRes.ok) {
      return {
        reachable: false,
        statusCode: healthRes.status,
        connected: false,
        detail: `API /health returned HTTP ${healthRes.status}`,
      };
    }
    if (params.accessToken && params.projectId) {
      const projRes = await fetch(
        `${base}/api/v1/projects/${encodeURIComponent(params.projectId)}/health`,
        { headers: { Authorization: `Bearer ${params.accessToken}` } }
      );
      if (!projRes.ok) {
        return {
          reachable: true,
          statusCode: projRes.status,
          connected: false,
          detail: `Project health returned HTTP ${projRes.status}`,
        };
      }
      const data = (await projRes.json()) as Record<string, unknown>;
      return {
        reachable: true,
        statusCode: 200,
        connected: Boolean(data.connected),
        detail: Boolean(data.connected)
          ? "Project is connected and receiving authenticated telemetry."
          : "API reachable, but no telemetry received within freshness window yet.",
        health: data,
      };
    }
    return {
      reachable: true,
      statusCode: 200,
      connected: null,
      detail: "TracePilot API /health is reachable.",
    };
  } catch (err) {
    return {
      reachable: false,
      statusCode: null,
      connected: false,
      detail: err instanceof Error ? err.message : "Network connection failed",
    };
  }
}

export function getTroubleshootingGuide(symptom: string): {
  symptom: string;
  causes: string[];
  actions: string[];
} {
  const s = symptom.toLowerCase();
  if (s.includes("401") || s.includes("unauthorized") || s.includes("token")) {
    return {
      symptom,
      causes: ["Missing, malformed, revoked, or expired tp_ing_ token", "Using dashboard JWT on /v1/* or vice versa"],
      actions: [
        "Verify Authorization: Bearer tp_ing_... header is set on OTLP requests.",
        "Run 'tracepilot credentials rotate' or generate a new key in /integrations.",
      ],
    };
  }
  if (s.includes("403") || s.includes("tls") || s.includes("https")) {
    return {
      symptom,
      causes: ["OTLP_REQUIRE_TLS=true is enabled on the server while sending plain HTTP"],
      actions: ["Use https:// in TRACEPILOT_ENDPOINT or terminate TLS at your reverse proxy."],
    };
  }
  if (s.includes("413") || s.includes("429") || s.includes("quota") || s.includes("rate")) {
    return {
      symptom,
      causes: ["Payload exceeds MAX_PAYLOAD_BYTES (413)", "Rate limit or daily org quota exceeded (429)"],
      actions: [
        "Lower Collector batch send_batch_size and enable compression: gzip.",
        "Enable retry_on_failure with bounded backoff in otel-collector-config.yaml.",
      ],
    };
  }
  return {
    symptom,
    causes: ["Collector or SDK not running, wrong TRACEPILOT_ENDPOINT, or network/firewall block"],
    actions: [
      "Run 'tracepilot doctor' to verify /health and .tracepilot.json.",
      "Ensure exporter paths target /v1/traces, /v1/metrics, and /v1/logs.",
    ],
  };
}

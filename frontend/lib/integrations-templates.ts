export type LangId = "python" | "nodejs" | "java" | "go" | "dotnet" | "other";
export type MethodId = "sdk" | "collector" | "http";
export type RuntimeTab = "powershell" | "bash" | "docker" | "kubernetes";

export interface TechOption {
  id: LangId;
  name: string;
  shortCode: string;
  description: string;
  methods: string;
  availability: string;
  frameworks: string[];
}

export const TECH_OPTIONS: TechOption[] = [
  {
    id: "python",
    name: "Python",
    shortCode: "PY",
    description: "FastAPI, Django, Flask, and worker services via official OpenTelemetry SDK.",
    methods: "SDK · Collector · HTTP",
    availability: "Verified E2E",
    frameworks: ["FastAPI", "Django", "Flask", "Other Python application"],
  },
  {
    id: "nodejs",
    name: "Node.js",
    shortCode: "JS",
    description: "Express, NestJS, and Next.js backends using @opentelemetry/sdk-node.",
    methods: "SDK · Collector · HTTP",
    availability: "Reference Config",
    frameworks: ["Express", "NestJS", "Next.js backend", "Other Node.js application"],
  },
  {
    id: "java",
    name: "Java",
    shortCode: "JV",
    description: "Spring Boot and JVM services using opentelemetry-exporter-otlp.",
    methods: "SDK · Collector · HTTP",
    availability: "Reference Config",
    frameworks: ["Spring Boot", "Other Java application"],
  },
  {
    id: "go",
    name: "Go",
    shortCode: "GO",
    description: "Go HTTP services using go.opentelemetry.io/otel/exporters/otlp.",
    methods: "SDK · Collector · HTTP",
    availability: "Reference Config",
    frameworks: ["Standard Go application", "Other Go application"],
  },
  {
    id: "dotnet",
    name: ".NET",
    shortCode: "DN",
    description: "ASP.NET Core applications using OpenTelemetry.Exporter.OpenTelemetryProtocol.",
    methods: "SDK · Collector · HTTP",
    availability: "Reference Config",
    frameworks: ["ASP.NET Core", "Other .NET application"],
  },
  {
    id: "other",
    name: "I don't see my technology",
    shortCode: "OT",
    description: "Use the OpenTelemetry Collector or authenticated OTLP/HTTP endpoints directly.",
    methods: "Collector · HTTP",
    availability: "Generic OTLP",
    frameworks: ["OpenTelemetry Collector", "Custom OTLP/HTTP client"],
  },
];

export function buildSetupArtifacts(params: {
  endpoint: string;
  tokenDisplay: string;
  serviceName: string;
  environment: string;
  language: LangId;
  framework: string;
  method: MethodId;
  runtime: RuntimeTab;
}): {
  dependencies: string;
  installCmd: string;
  envCmd: string;
  envFileContent: string;
  configTitle: string;
  configFilename: string;
  configContent: string;
  startCmd: string;
  testTrafficCmd: string;
} {
  const ep = params.endpoint.replace(/\/$/, "");
  const envFileContent = [
    `TRACEPILOT_ENDPOINT=${ep}`,
    `TRACEPILOT_INGEST_KEY=<PASTE_YOUR_tp_ing_KEY_HERE>`,
    `OTEL_SERVICE_NAME=${params.serviceName}`,
    `OTEL_ENVIRONMENT=${params.environment}`,
    `OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf`,
  ].join("\n");

  const envCmdByRuntime: Record<RuntimeTab, string> = {
    powershell: `$env:TRACEPILOT_ENDPOINT="${ep}"\n$env:TRACEPILOT_INGEST_KEY="${params.tokenDisplay}"\n$env:OTEL_SERVICE_NAME="${params.serviceName}"\n$env:OTEL_ENVIRONMENT="${params.environment}"`,
    bash: `export TRACEPILOT_ENDPOINT="${ep}"\nexport TRACEPILOT_INGEST_KEY="${params.tokenDisplay}"\nexport OTEL_SERVICE_NAME="${params.serviceName}"\nexport OTEL_ENVIRONMENT="${params.environment}"`,
    docker: `docker run --rm \\\n  -e TRACEPILOT_ENDPOINT="${ep}" \\\n  -e TRACEPILOT_INGEST_KEY="${params.tokenDisplay}" \\\n  -e OTEL_SERVICE_NAME="${params.serviceName}" \\\n  -e OTEL_ENVIRONMENT="${params.environment}" \\\n  your-app-image:latest`,
    kubernetes: `kubectl create secret generic tracepilot-ingest \\\n  --from-literal=TRACEPILOT_INGEST_KEY="${params.tokenDisplay}"\n\n# Reference in Deployment env:\n# - name: TRACEPILOT_ENDPOINT\n#   value: "${ep}"\n# - name: OTEL_ENVIRONMENT\n#   value: "${params.environment}"`,
  };

  if (params.method === "collector") {
    const collectorYaml = `extensions:
  health_check:
    endpoint: 0.0.0.0:13133

receivers:
  otlp:
    protocols:
      grpc:
        endpoint: 0.0.0.0:4317
      http:
        endpoint: 0.0.0.0:4318

processors:
  memory_limiter:
    check_interval: 1s
    limit_mib: 512
    spike_limit_mib: 128
  batch:
    send_batch_size: 200
    timeout: 2s

exporters:
  otlphttp/tracepilot:
    endpoint: ${ep}
    compression: gzip
    headers:
      Authorization: "Bearer \${env:TRACEPILOT_INGEST_KEY}"
    retry_on_failure:
      enabled: true
      initial_interval: 1s
      max_interval: 30s

service:
  extensions: [health_check]
  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [otlphttp/tracepilot]
    metrics:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [otlphttp/tracepilot]
    logs:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [otlphttp/tracepilot]`;

    return {
      dependencies: "otel/opentelemetry-collector-contrib (receives gRPC :4317 / HTTP :4318, forwards OTLP/HTTP)",
      installCmd: "docker pull otel/opentelemetry-collector-contrib:latest",
      envCmd: envCmdByRuntime[params.runtime],
      envFileContent,
      configTitle: "otel-collector-config.yaml",
      configFilename: "otel-collector-config.yaml",
      configContent: collectorYaml,
      startCmd:
        params.runtime === "powershell"
          ? "docker run --rm -p 4317:4317 -p 4318:4318 -e TRACEPILOT_INGEST_KEY=$env:TRACEPILOT_INGEST_KEY -v ${PWD}/otel-collector-config.yaml:/etc/otelcol-contrib/config.yaml:ro otel/opentelemetry-collector-contrib:latest"
          : "docker run --rm -p 4317:4317 -p 4318:4318 -e TRACEPILOT_INGEST_KEY=\"$TRACEPILOT_INGEST_KEY\" -v \"$(pwd)/otel-collector-config.yaml:/etc/otelcol-contrib/config.yaml:ro\" otel/opentelemetry-collector-contrib:latest",
      testTrafficCmd: "curl -i http://localhost:13133/ # Collector health_check",
    };
  }

  if (params.method === "http") {
    const httpBody = JSON.stringify(
      {
        resourceLogs: [
          {
            resource: {
              attributes: [
                { key: "service.name", value: { stringValue: params.serviceName } },
                { key: "deployment.environment", value: { stringValue: params.environment } },
              ],
            },
            scopeLogs: [
              {
                logRecords: [
                  {
                    severityText: "INFO",
                    body: { stringValue: `Test log from ${params.serviceName} (${params.framework})` },
                  },
                ],
              },
            ],
          },
        ],
      },
      null,
      2
    );
    const curlCmd =
      params.runtime === "powershell"
        ? `Invoke-RestMethod -Method Post -Uri "${ep}/v1/logs" -Headers @{ Authorization = "Bearer $env:TRACEPILOT_INGEST_KEY"; "Content-Type" = "application/json" } -Body '${httpBody.replace(/\n/g, " ")}'`
        : `curl -X POST "${ep}/v1/logs" \\\n  -H "Authorization: Bearer $TRACEPILOT_INGEST_KEY" \\\n  -H "Content-Type: application/json" \\\n  -d '${httpBody.replace(/\n/g, " ")}'`;

    return {
      dependencies: "Any HTTP client (OTLP/HTTP JSON to /v1/traces, /v1/metrics, /v1/logs)",
      installCmd: "# No SDK required — uses standard HTTPS POST with Bearer token",
      envCmd: envCmdByRuntime[params.runtime],
      envFileContent,
      configTitle: "otlp-http-log-payload.json",
      configFilename: "otlp-http-log-payload.json",
      configContent: httpBody,
      startCmd: "# Send payloads directly to /v1/traces, /v1/metrics, or /v1/logs",
      testTrafficCmd: curlCmd,
    };
  }

  // SDK method
  if (params.language === "python") {
    const pyCode = `import os
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource, SERVICE_NAME
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

endpoint = os.environ.get("TRACEPILOT_ENDPOINT", "${ep}").rstrip("/")
ingest_key = os.environ["TRACEPILOT_INGEST_KEY"]

resource = Resource.create({
    SERVICE_NAME: os.environ.get("OTEL_SERVICE_NAME", "${params.serviceName}"),
    "deployment.environment": os.environ.get("OTEL_ENVIRONMENT", "${params.environment}"),
})

provider = TracerProvider(resource=resource)
provider.add_span_processor(
    BatchSpanProcessor(
        OTLPSpanExporter(
            endpoint=f"{endpoint}/v1/traces",
            headers={"Authorization": f"Bearer {ingest_key}"},
        )
    )
)
trace.set_tracer_provider(provider)

tracer = trace.get_tracer("${params.serviceName}")
with tracer.start_as_current_span("tracepilot_quickstart_span") as span:
    span.set_attribute("framework", "${params.framework}")

provider.force_flush()
provider.shutdown()
print("Sent test span to TracePilot!")`;

    return {
      dependencies: "opentelemetry-api, opentelemetry-sdk, opentelemetry-exporter-otlp-proto-http",
      installCmd: "pip install opentelemetry-api opentelemetry-sdk opentelemetry-exporter-otlp-proto-http",
      envCmd: envCmdByRuntime[params.runtime],
      envFileContent,
      configTitle: "tracepilot_quickstart.py",
      configFilename: "tracepilot_quickstart.py",
      configContent: pyCode,
      startCmd:
        params.framework === "FastAPI"
          ? "python tracepilot_quickstart.py  # Then start your FastAPI app: uvicorn main:app"
          : "python tracepilot_quickstart.py",
      testTrafficCmd: "python tracepilot_quickstart.py",
    };
  }

  if (params.language === "nodejs") {
    const jsCode = `import { trace } from "@opentelemetry/api";
import { OTLPTraceExporter } from "@opentelemetry/exporter-trace-otlp-proto";
import { resourceFromAttributes } from "@opentelemetry/resources";
import { NodeSDK } from "@opentelemetry/sdk-node";
import { ATTR_SERVICE_NAME } from "@opentelemetry/semantic-conventions";

const endpoint = (process.env.TRACEPILOT_ENDPOINT || "${ep}").replace(/\\/$/, "");
const headers = { Authorization: \`Bearer \${process.env.TRACEPILOT_INGEST_KEY}\` };

const sdk = new NodeSDK({
  resource: resourceFromAttributes({
    [ATTR_SERVICE_NAME]: process.env.OTEL_SERVICE_NAME || "${params.serviceName}",
    "deployment.environment": process.env.OTEL_ENVIRONMENT || "${params.environment}",
  }),
  traceExporter: new OTLPTraceExporter({ url: \`\${endpoint}/v1/traces\`, headers }),
});

sdk.start();
const tracer = trace.getTracer("${params.serviceName}");
await tracer.startActiveSpan("tracepilot_quickstart_span", async (span) => {
  span.setAttribute("framework", "${params.framework}");
  span.end();
});
await sdk.shutdown();`;

    return {
      dependencies: "@opentelemetry/api, @opentelemetry/sdk-node, @opentelemetry/exporter-trace-otlp-proto",
      installCmd:
        "npm install @opentelemetry/api @opentelemetry/sdk-node @opentelemetry/exporter-trace-otlp-proto @opentelemetry/resources @opentelemetry/semantic-conventions",
      envCmd: envCmdByRuntime[params.runtime],
      envFileContent,
      configTitle: "tracepilot_quickstart.mjs",
      configFilename: "tracepilot_quickstart.mjs",
      configContent: jsCode,
      startCmd: "node tracepilot_quickstart.mjs",
      testTrafficCmd: "node tracepilot_quickstart.mjs",
    };
  }

  const genericSnippet =
    params.language === "java"
      ? `OtlpHttpSpanExporter exporter = OtlpHttpSpanExporter.builder()\n    .setEndpoint("${ep}/v1/traces")\n    .addHeader("Authorization", "Bearer " + System.getenv("TRACEPILOT_INGEST_KEY"))\n    .build();`
      : params.language === "go"
        ? `exp, _ := otlptracehttp.New(ctx,\n    otlptracehttp.WithEndpoint("${ep.replace(/^https?:\/\//, "")}"),\n    otlptracehttp.WithHeaders(map[string]string{"Authorization": "Bearer " + os.Getenv("TRACEPILOT_INGEST_KEY")}),\n)`
        : `builder.Services.AddOpenTelemetry().WithTracing(t => t.AddOtlpExporter(o => {\n    o.Endpoint = new Uri("${ep}/v1/traces");\n    o.Protocol = OtlpExportProtocol.HttpProtobuf;\n    o.Headers = $"Authorization=Bearer {Environment.GetEnvironmentVariable("TRACEPILOT_INGEST_KEY")}";\n}));`;

  return {
    dependencies: `Official OpenTelemetry ${params.language} SDK + OTLP/HTTP exporter`,
    installCmd:
      params.language === "java"
        ? "// Add io.opentelemetry:opentelemetry-sdk and opentelemetry-exporter-otlp (1.43.0) to pom.xml"
        : params.language === "go"
          ? "go get go.opentelemetry.io/otel go.opentelemetry.io/otel/sdk go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracehttp"
          : "dotnet add package OpenTelemetry.Extensions.Hosting && dotnet add package OpenTelemetry.Exporter.OpenTelemetryProtocol",
    envCmd: envCmdByRuntime[params.runtime],
    envFileContent,
    configTitle: `tracepilot-${params.language}-setup.txt`,
    configFilename: `tracepilot-${params.language}-setup.txt`,
    configContent: genericSnippet,
    startCmd: "# Run your application after configuring TRACEPILOT_ENDPOINT and TRACEPILOT_INGEST_KEY",
    testTrafficCmd: "# Trigger an HTTP request in your application, then click Test Connection below",
  };
}

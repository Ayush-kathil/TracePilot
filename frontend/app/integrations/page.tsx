"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Check,
  Copy,
  Download,
  KeyRound,
  Plus,
  RefreshCw,
  RotateCw,
  ShieldAlert,
  Terminal,
  Trash2,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/ui/Badge";
import { ConfirmationDialog } from "@/components/ui/ConfirmationDialog";
import { MetricCard } from "@/components/ui/MetricCard";
import { PageHeader } from "@/components/ui/PageHeader";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/StateViews";
import {
  api,
  CredentialCreatedItem,
  CredentialItem,
  OrganizationItem,
  ProjectHealthItem,
  ProjectItem,
  SecurityEventItem,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

type LanguageKey = "python" | "nodejs" | "java" | "go" | "dotnet";
type InfraKey = "docker" | "kubernetes" | "linux_vm" | "aws" | "azure";
type ConnectionMethodKey = "sdk" | "collector" | "rest";

const FRAMEWORKS_BY_LANGUAGE: Record<LanguageKey, string[]> = {
  python: ["FastAPI", "Django", "Flask", "Generic Python"],
  nodejs: ["Express", "Next.js", "NestJS", "Generic Node.js"],
  java: ["Spring Boot", "Generic Java"],
  go: ["Gin", "net/http"],
  dotnet: ["ASP.NET Core", "Generic .NET"],
};

const CONNECTION_METHODS: Array<{ id: ConnectionMethodKey; label: string; desc: string }> = [
  { id: "sdk", label: "OpenTelemetry SDK", desc: "Direct OTLP/HTTP protobuf export from your app" },
  { id: "collector", label: "OTel Collector", desc: "Customer-side Collector with batching & PII redaction" },
  { id: "rest", label: "REST Ingestion API", desc: "Authenticated JSON batch POST to /v1/logs|metrics|traces" },
];

const LANGUAGES: Array<{ id: LanguageKey; label: string }> = [
  { id: "python", label: "Python" },
  { id: "nodejs", label: "Node.js" },
  { id: "java", label: "Java" },
  { id: "go", label: "Go" },
  { id: "dotnet", label: ".NET" },
];

const INFRA_OPTIONS: Array<{ id: InfraKey; label: string }> = [
  { id: "docker", label: "Docker" },
  { id: "kubernetes", label: "Kubernetes" },
  { id: "linux_vm", label: "Linux VM" },
  { id: "aws", label: "AWS" },
  { id: "azure", label: "Azure" },
];

function getLanguageSnippet(
  lang: LanguageKey,
  endpoint: string,
  tokenDisplay: string,
  serviceName: string,
  environment: string
): { install: string; env: string; code: string } {
  const env = [
    `TRACEPILOT_ENDPOINT=${endpoint}`,
    `TRACEPILOT_INGEST_KEY=${tokenDisplay}`,
    `OTEL_SERVICE_NAME=${serviceName}`,
    `OTEL_ENVIRONMENT=${environment}`,
  ].join("\n");

  switch (lang) {
    case "python":
      return {
        install:
          "pip install opentelemetry-api opentelemetry-sdk opentelemetry-exporter-otlp-proto-http",
        env,
        code: `from opentelemetry import trace, metrics, logs
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
from opentelemetry.sdk.resources import Resource, SERVICE_NAME
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

headers = {"Authorization": f"Bearer {os.environ['TRACEPILOT_INGEST_KEY']}"}
resource = Resource.create({SERVICE_NAME: "${serviceName}", "deployment.environment": "${environment}"})
tp = TracerProvider(resource=resource)
tp.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint="${endpoint}/v1/traces", headers=headers)))
trace.set_tracer_provider(tp)`,
      };
    case "nodejs":
      return {
        install:
          "npm install @opentelemetry/api @opentelemetry/sdk-node @opentelemetry/exporter-trace-otlp-proto @opentelemetry/exporter-metrics-otlp-proto @opentelemetry/exporter-logs-otlp-proto",
        env,
        code: `import { NodeSDK } from "@opentelemetry/sdk-node";
import { OTLPTraceExporter } from "@opentelemetry/exporter-trace-otlp-proto";

const headers = { Authorization: \`Bearer \${process.env.TRACEPILOT_INGEST_KEY}\` };
const sdk = new NodeSDK({
  serviceName: "${serviceName}",
  traceExporter: new OTLPTraceExporter({ url: "${endpoint}/v1/traces", headers }),
});
sdk.start();`,
      };
    case "java":
      return {
        install:
          "// Add io.opentelemetry:opentelemetry-sdk and io.opentelemetry:opentelemetry-exporter-otlp (1.43.0) to pom.xml",
        env,
        code: `OtlpHttpSpanExporter exporter = OtlpHttpSpanExporter.builder()
    .setEndpoint("${endpoint}/v1/traces")
    .addHeader("Authorization", "Bearer " + System.getenv("TRACEPILOT_INGEST_KEY"))
    .build();`,
      };
    case "go":
      return {
        install:
          "go get go.opentelemetry.io/otel go.opentelemetry.io/otel/sdk go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracehttp",
        env,
        code: `exp, _ := otlptracehttp.New(ctx,
    otlptracehttp.WithEndpoint("${endpoint.replace(/^https?:\/\//, "")}"),
    otlptracehttp.WithHeaders(map[string]string{
        "Authorization": "Bearer " + os.Getenv("TRACEPILOT_INGEST_KEY"),
    }),
)`,
      };
    case "dotnet":
      return {
        install:
          "dotnet add package OpenTelemetry.Extensions.Hosting && dotnet add package OpenTelemetry.Exporter.OpenTelemetryProtocol",
        env,
        code: `builder.Services.AddOpenTelemetry()
    .WithTracing(t => t.AddOtlpExporter(o => {
        o.Endpoint = new Uri("${endpoint}/v1/traces");
        o.Protocol = OtlpExportProtocol.HttpProtobuf;
        o.Headers = $"Authorization=Bearer {Environment.GetEnvironmentVariable("TRACEPILOT_INGEST_KEY")}";
    }));`,
      };
  }
}

function getInfraNote(infra: InfraKey): string {
  switch (infra) {
    case "docker":
      return "Run the customer-side OpenTelemetry Collector container alongside your app network and mount deploy/otel-collector/otel-collector-config.yaml.";
    case "kubernetes":
      return "Deploy the OpenTelemetry Collector as a DaemonSet or Deployment with TRACEPILOT_INGEST_KEY stored in a Kubernetes Secret.";
    case "linux_vm":
      return "Run otelcol-contrib as a systemd service forwarding OTLP/HTTP (gzip) over TLS to TracePilot.";
    case "aws":
      return "Use AWS Secrets Manager / ECS task secrets for TRACEPILOT_INGEST_KEY and run the Collector sidecar in your task definition.";
    case "azure":
      return "Store TRACEPILOT_INGEST_KEY in Azure Key Vault and inject it into your Container Apps / AKS Collector sidecar.";
  }
}

export default function IntegrationsPage() {
  const { token, loading: authLoading } = useAuth();
  const [orgs, setOrgs] = useState<OrganizationItem[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState<string>("");
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<string>("");
  const [health, setHealth] = useState<ProjectHealthItem | null>(null);
  const [credentials, setCredentials] = useState<CredentialItem[]>([]);
  const [securityEvents, setSecurityEvents] = useState<SecurityEventItem[]>([]);
  const [newTokenOnce, setNewTokenOnce] = useState<CredentialCreatedItem | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [copiedKey, setCopiedKey] = useState<string>("");

  // Wizard step & form states
  const [newOrgName, setNewOrgName] = useState("");
  const [newProjName, setNewProjName] = useState("");
  const [newProjEnv, setNewProjEnv] = useState("production");
  const [newProjDesc, setNewProjDesc] = useState("");
  const [language, setLanguage] = useState<LanguageKey>("python");
  const [framework, setFramework] = useState<string>("FastAPI");
  const [infra, setInfra] = useState<InfraKey>("docker");
  const [connectionMethod, setConnectionMethod] = useState<ConnectionMethodKey>("sdk");
  const [credName, setCredName] = useState("primary-ingest-key");
  const [credDesc, setCredDesc] = useState("OTLP SDK / Collector key");
  const [busyAction, setBusyAction] = useState(false);

  const [confirmState, setConfirmState] = useState<{
    open: boolean;
    mode: "rotate" | "revoke";
    cred: CredentialItem | null;
  }>({ open: false, mode: "revoke", cred: null });

  const endpointBase = useMemo(() => {
    if (typeof window !== "undefined") {
      return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
    }
    return "http://localhost:8000";
  }, []);

  const loadOrgs = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const list = await api.listOrganizations(token);
      setOrgs(list);
      if (list.length > 0 && !selectedOrgId) {
        setSelectedOrgId(list[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load organizations");
    } finally {
      setLoading(false);
    }
  }, [token, selectedOrgId]);

  const loadProjects = useCallback(
    async (orgId: string) => {
      if (!token || !orgId) {
        setProjects([]);
        return;
      }
      try {
        const list = await api.listProjects(token, orgId);
        setProjects(list);
        if (list.length > 0 && !list.some((p) => p.id === selectedProjectId)) {
          setSelectedProjectId(list[0].id);
        } else if (list.length === 0) {
          setSelectedProjectId("");
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load projects");
      }
    },
    [token, selectedProjectId]
  );

  const loadProjectDetails = useCallback(
    async (projId: string) => {
      if (!token || !projId) {
        setHealth(null);
        setCredentials([]);
        setSecurityEvents([]);
        return;
      }
      try {
        const [h, creds, sec] = await Promise.all([
          api.getProjectHealth(token, projId),
          api.listCredentials(token, projId),
          api.listProjectSecurityEvents(token, projId),
        ]);
        setHealth(h);
        setCredentials(creds);
        setSecurityEvents(sec);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load project status");
      }
    },
    [token]
  );

  useEffect(() => {
    if (!authLoading && token) {
      void loadOrgs();
    }
  }, [authLoading, token, loadOrgs]);

  useEffect(() => {
    if (selectedOrgId) {
      void loadProjects(selectedOrgId);
    }
  }, [selectedOrgId, loadProjects]);

  useEffect(() => {
    if (selectedProjectId) {
      void loadProjectDetails(selectedProjectId);
    }
  }, [selectedProjectId, loadProjectDetails]);

  const selectedProject = projects.find((p) => p.id === selectedProjectId) ?? null;

  const copyText = async (key: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(""), 2000);
  };

  const downloadFile = (filename: string, content: string) => {
    const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleCreateOrg = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !newOrgName.trim()) return;
    setBusyAction(true);
    setError("");
    try {
      const created = await api.createOrganization(token, { name: newOrgName.trim() });
      setOrgs((prev) => [...prev, created]);
      setSelectedOrgId(created.id);
      setNewOrgName("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create organization");
    } finally {
      setBusyAction(false);
    }
  };

  const handleCreateProject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !selectedOrgId || !newProjName.trim()) return;
    setBusyAction(true);
    setError("");
    try {
      const created = await api.createProject(token, selectedOrgId, {
        name: newProjName.trim(),
        environment: newProjEnv,
        description: newProjDesc.trim(),
      });
      setProjects((prev) => [created, ...prev]);
      setSelectedProjectId(created.id);
      setNewProjName("");
      setNewProjDesc("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create project");
    } finally {
      setBusyAction(false);
    }
  };

  const handleCreateCredential = async () => {
    if (!token || !selectedProjectId) return;
    setBusyAction(true);
    setError("");
    try {
      const created = await api.createCredential(token, selectedProjectId, {
        name: credName.trim() || "ingest-key",
        description: credDesc.trim(),
        expires_in_days: 90,
      });
      setNewTokenOnce(created);
      await loadProjectDetails(selectedProjectId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate credential");
    } finally {
      setBusyAction(false);
    }
  };

  const handleConfirmCredentialAction = async () => {
    if (!token || !selectedProjectId || !confirmState.cred) return;
    setBusyAction(true);
    try {
      if (confirmState.mode === "rotate") {
        const rotated = await api.rotateCredential(
          token,
          selectedProjectId,
          confirmState.cred.id
        );
        setNewTokenOnce(rotated);
      } else {
        await api.revokeCredential(token, selectedProjectId, confirmState.cred.id);
      }
      setConfirmState({ open: false, mode: "revoke", cred: null });
      await loadProjectDetails(selectedProjectId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Credential operation failed");
    } finally {
      setBusyAction(false);
    }
  };

  const tokenPlaceholder = newTokenOnce?.plaintext_token ?? "<YOUR_TRACEPILOT_INGEST_KEY>";
  const baseSnippet = getLanguageSnippet(
    language,
    endpointBase,
    tokenPlaceholder,
    selectedProject?.slug ?? "my-service",
    selectedProject?.environment ?? "production"
  );
  const collectorYaml = `receivers:
  otlp:
    protocols:
      grpc: { endpoint: 0.0.0.0:4317 }
      http: { endpoint: 0.0.0.0:4318 }
processors:
  memory_limiter: { check_interval: 1s, limit_mib: 512 }
  batch: { send_batch_size: 200, timeout: 2s }
exporters:
  otlphttp/tracepilot:
    endpoint: ${endpointBase}
    compression: gzip
    headers:
      Authorization: "Bearer \${env:TRACEPILOT_INGEST_KEY}"
service:
  pipelines:
    traces: { receivers: [otlp], processors: [memory_limiter, batch], exporters: [otlphttp/tracepilot] }
    metrics: { receivers: [otlp], processors: [memory_limiter, batch], exporters: [otlphttp/tracepilot] }
    logs: { receivers: [otlp], processors: [memory_limiter, batch], exporters: [otlphttp/tracepilot] }`;

  const restSnippet = `curl -X POST "${endpointBase}/v1/logs" \\
  -H "Authorization: Bearer ${tokenPlaceholder}" \\
  -H "Content-Type: application/json" \\
  -d '{"resourceLogs":[{"resource":{"attributes":[{"key":"service.name","value":{"stringValue":"${selectedProject?.slug ?? "my-service"}"}}]},"scopeLogs":[{"logRecords":[{"severityText":"INFO","body":{"stringValue":"Hello from ${framework}"}}]}]}]}'`;

  const snippet = {
    install:
      connectionMethod === "collector"
        ? "docker pull otel/opentelemetry-collector-contrib:latest"
        : connectionMethod === "rest"
          ? "# No SDK required — standard HTTPS POST with Bearer token"
          : baseSnippet.install,
    env: baseSnippet.env,
    code:
      connectionMethod === "collector"
        ? collectorYaml
        : connectionMethod === "rest"
          ? restSnippet
          : `// Framework: ${framework}\n${baseSnippet.code}`,
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Integrations & Quick Connect"
          subtitle="Connect external applications via authenticated OpenTelemetry (OTLP/HTTP protobuf & JSON) with strict project isolation."
          actions={
            selectedProjectId ? (
              <button
                type="button"
                onClick={() => void loadProjectDetails(selectedProjectId)}
                className="inline-flex items-center gap-2 rounded-lg border border-border-default bg-bg-surface px-3 py-2 text-xs font-medium text-text-secondary hover:bg-bg-secondary"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh Connection
              </button>
            ) : null
          }
        />

        {error && <ErrorState message={error} onRetry={() => void loadOrgs()} />}
        {loading ? (
          <LoadingSkeleton rows={5} />
        ) : (
          <>
            {/* Step 1: Organization & Project Selection / Creation */}
            <section className="rounded-xl border border-border-default bg-bg-surface p-5 shadow-card">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-accent-primary">
                    Steps 1–3
                  </span>
                  <h2 className="text-base font-semibold text-text-primary">
                    Select Organization, Project &amp; Environment
                  </h2>
                </div>
                {selectedProject && (
                  <span className="font-mono text-xs text-text-muted">
                    Project ID: {selectedProject.id}
                  </span>
                )}
              </div>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <div className="space-y-3 rounded-lg border border-border-subtle bg-bg-canvas p-4">
                  <label className="block text-xs font-semibold text-text-secondary">
                    Active Organization
                  </label>
                  <select
                    value={selectedOrgId}
                    onChange={(e) => setSelectedOrgId(e.target.value)}
                    className="w-full rounded-lg border border-border-default bg-bg-surface px-3 py-2 text-sm text-text-primary"
                  >
                    <option value="">Select organization...</option>
                    {orgs.map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.name} ({o.role})
                      </option>
                    ))}
                  </select>
                  <form onSubmit={handleCreateOrg} className="flex gap-2">
                    <input
                      type="text"
                      placeholder="New organization name"
                      value={newOrgName}
                      onChange={(e) => setNewOrgName(e.target.value)}
                      className="flex-1 rounded-lg border border-border-default bg-bg-surface px-3 py-1.5 text-sm"
                    />
                    <button
                      type="submit"
                      disabled={busyAction || !newOrgName.trim()}
                      className="inline-flex items-center gap-1 rounded-lg bg-accent-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      Create Org
                    </button>
                  </form>
                </div>

                <div className="space-y-3 rounded-lg border border-border-subtle bg-bg-canvas p-4">
                  <label className="block text-xs font-semibold text-text-secondary">
                    Active Project
                  </label>
                  <select
                    value={selectedProjectId}
                    onChange={(e) => setSelectedProjectId(e.target.value)}
                    disabled={!selectedOrgId}
                    className="w-full rounded-lg border border-border-default bg-bg-surface px-3 py-2 text-sm text-text-primary disabled:opacity-50"
                  >
                    <option value="">Select project...</option>
                    {projects.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} [{p.environment}]
                      </option>
                    ))}
                  </select>
                  <form onSubmit={handleCreateProject} className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                    <input
                      type="text"
                      placeholder="Project name"
                      value={newProjName}
                      onChange={(e) => setNewProjName(e.target.value)}
                      disabled={!selectedOrgId}
                      className="rounded-lg border border-border-default bg-bg-surface px-3 py-1.5 text-sm"
                    />
                    <select
                      value={newProjEnv}
                      onChange={(e) => setNewProjEnv(e.target.value)}
                      className="rounded-lg border border-border-default bg-bg-surface px-3 py-1.5 text-sm"
                    >
                      <option value="production">production</option>
                      <option value="staging">staging</option>
                      <option value="development">development</option>
                    </select>
                    <button
                      type="submit"
                      disabled={busyAction || !selectedOrgId || !newProjName.trim()}
                      className="inline-flex items-center justify-center gap-1 rounded-lg bg-accent-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      Create Project
                    </button>
                  </form>
                </div>
              </div>
            </section>

            {selectedProject ? (
              <>
                {/* Step 4: Live Connection Health Overview */}
                {health && (
                  <section className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-3">
                        <span className="text-[11px] font-semibold uppercase tracking-wider text-accent-primary">
                          Steps 9–10 · Connection Validation &amp; Telemetry
                        </span>
                        <StatusBadge
                          status={health.connected ? "connected" : "disconnected"}
                        />
                        <span className="text-xs text-text-muted">
                          Freshness window: {health.freshness_window_seconds}s
                        </span>
                      </div>
                      <div className="flex items-center gap-2 text-xs">
                        <Link
                          href={`/explorer?project_id=${encodeURIComponent(selectedProject.id)}`}
                          className="rounded-lg border border-border-default bg-bg-surface px-3 py-1.5 font-medium text-text-primary hover:bg-bg-secondary"
                        >
                          View Logs
                        </Link>
                        <Link
                          href={`/metrics?project_id=${encodeURIComponent(selectedProject.id)}`}
                          className="rounded-lg border border-border-default bg-bg-surface px-3 py-1.5 font-medium text-text-primary hover:bg-bg-secondary"
                        >
                          View Metrics
                        </Link>
                        <Link
                          href={`/traces?project_id=${encodeURIComponent(selectedProject.id)}`}
                          className="rounded-lg border border-border-default bg-bg-surface px-3 py-1.5 font-medium text-text-primary hover:bg-bg-secondary"
                        >
                          View Traces
                        </Link>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                      <MetricCard
                        label="Logs Received"
                        value={health.logs_received}
                        subtitle={`Last telemetry: ${
                          health.last_telemetry_at
                            ? new Date(health.last_telemetry_at).toLocaleTimeString()
                            : "None yet"
                        }`}
                      />
                      <MetricCard
                        label="Metrics Received"
                        value={health.metrics_received}
                        subtitle={`Services: ${health.connected_services.length}`}
                      />
                      <MetricCard
                        label="Traces Received"
                        value={health.traces_received}
                        subtitle={`Active keys: ${health.active_credentials_count}`}
                      />
                      <MetricCard
                        label="Daily Quota Usage"
                        value={`${health.daily_usage_events} / ${health.daily_quota_events}`}
                        subtitle={`Failed requests: ${health.failed_requests_count}`}
                      />
                    </div>
                  </section>
                )}

                {/* Step 2 & Step 3: Technology Selection & Generated Configuration */}
                <section className="rounded-xl border border-border-default bg-bg-surface p-5 shadow-card space-y-5">
                  <div>
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-accent-primary">
                      Steps 4–8
                    </span>
                    <h2 className="text-base font-semibold text-text-primary">
                      Language, Framework, Deployment, Connection Method &amp; Config
                    </h2>
                  </div>

                  <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                    <div>
                      <p className="mb-2 text-xs font-semibold text-text-secondary">
                        4. Application Language &amp; 5. Framework
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {LANGUAGES.map((l) => (
                          <button
                            key={l.id}
                            type="button"
                            onClick={() => {
                              setLanguage(l.id);
                              setFramework(FRAMEWORKS_BY_LANGUAGE[l.id][0]);
                            }}
                            className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
                              language === l.id
                                ? "border-accent-primary bg-accent-primary/10 text-accent-primary"
                                : "border-border-default bg-bg-canvas text-text-secondary hover:bg-bg-secondary"
                            }`}
                          >
                            {l.label}
                          </button>
                        ))}
                      </div>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {FRAMEWORKS_BY_LANGUAGE[language].map((fw) => (
                          <button
                            key={fw}
                            type="button"
                            onClick={() => setFramework(fw)}
                            className={`rounded-md border px-2.5 py-1 text-[11px] font-medium ${
                              framework === fw
                                ? "border-accent-primary bg-accent-primary text-white"
                                : "border-border-default bg-bg-surface text-text-secondary"
                            }`}
                          >
                            {fw}
                          </button>
                        ))}
                      </div>
                    </div>

                    <div className="space-y-3">
                      <div>
                        <p className="mb-2 text-xs font-semibold text-text-secondary">
                          6. Deployment Environment
                        </p>
                        <div className="flex flex-wrap gap-2">
                          {INFRA_OPTIONS.map((inf) => (
                            <button
                              key={inf.id}
                              type="button"
                              onClick={() => setInfra(inf.id)}
                              className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
                                infra === inf.id
                                  ? "border-accent-primary bg-accent-primary/10 text-accent-primary"
                                  : "border-border-default bg-bg-canvas text-text-secondary hover:bg-bg-secondary"
                              }`}
                            >
                              {inf.label}
                            </button>
                          ))}
                        </div>
                        <p className="mt-1.5 text-xs text-text-muted">{getInfraNote(infra)}</p>
                      </div>

                      <div>
                        <p className="mb-2 text-xs font-semibold text-text-secondary">
                          7. Connection Method
                        </p>
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                          {CONNECTION_METHODS.map((m) => (
                            <button
                              key={m.id}
                              type="button"
                              onClick={() => setConnectionMethod(m.id)}
                              className={`rounded-lg border p-2 text-left ${
                                connectionMethod === m.id
                                  ? "border-accent-primary bg-accent-primary/10 text-accent-primary"
                                  : "border-border-default bg-bg-canvas text-text-secondary"
                              }`}
                            >
                              <div className="text-xs font-semibold">{m.label}</div>
                              <div className="text-[10px] text-text-muted">{m.desc}</div>
                            </button>
                          ))}
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Credential Generator */}
                  <div className="rounded-lg border border-border-subtle bg-bg-canvas p-4 space-y-3">
                    <div className="flex flex-wrap items-end gap-3">
                      <div className="flex-1 min-w-[180px]">
                        <label className="mb-1 block text-xs font-medium text-text-secondary">
                          Credential Name
                        </label>
                        <input
                          type="text"
                          value={credName}
                          onChange={(e) => setCredName(e.target.value)}
                          className="w-full rounded-lg border border-border-default bg-bg-surface px-3 py-1.5 text-sm"
                        />
                      </div>
                      <div className="flex-1 min-w-[200px]">
                        <label className="mb-1 block text-xs font-medium text-text-secondary">
                          Description
                        </label>
                        <input
                          type="text"
                          value={credDesc}
                          onChange={(e) => setCredDesc(e.target.value)}
                          className="w-full rounded-lg border border-border-default bg-bg-surface px-3 py-1.5 text-sm"
                        />
                      </div>
                      <button
                        type="button"
                        disabled={busyAction}
                        onClick={() => void handleCreateCredential()}
                        className="inline-flex items-center gap-2 rounded-lg bg-accent-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
                      >
                        <KeyRound className="h-3.5 w-3.5" />
                        Generate Ingestion Token
                      </button>
                    </div>

                    {newTokenOnce && (
                      <div className="rounded-lg border border-status-warning/40 bg-status-warning/5 p-3 space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-semibold text-text-primary">
                            Copy your ingestion token now — it will never be shown again.
                          </span>
                          <button
                            type="button"
                            onClick={() => void copyText("token", newTokenOnce.plaintext_token)}
                            className="inline-flex items-center gap-1 rounded border border-border-default bg-bg-surface px-2.5 py-1 text-xs font-medium"
                          >
                            {copiedKey === "token" ? (
                              <Check className="h-3.5 w-3.5 text-status-healthy" />
                            ) : (
                              <Copy className="h-3.5 w-3.5" />
                            )}
                            Copy Token
                          </button>
                        </div>
                        <pre className="overflow-x-auto rounded bg-bg-surface p-2 font-mono text-xs text-text-primary">
                          {newTokenOnce.plaintext_token}
                        </pre>
                      </div>
                    )}
                  </div>

                  {/* Generated Install, Env & Code Snippets */}
                  <div className="space-y-3">
                    <div>
                      <div className="mb-1 flex items-center justify-between">
                        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-text-secondary">
                          <Terminal className="h-3.5 w-3.5" /> 1. Install Official OpenTelemetry SDK
                        </span>
                        <button
                          type="button"
                          onClick={() => void copyText("install", snippet.install)}
                          className="text-xs text-accent-primary hover:underline"
                        >
                          {copiedKey === "install" ? "Copied" : "Copy"}
                        </button>
                      </div>
                      <pre className="overflow-x-auto rounded-lg border border-border-subtle bg-bg-canvas p-3 font-mono text-xs text-text-primary">
                        {snippet.install}
                      </pre>
                    </div>

                    <div>
                      <div className="mb-1 flex items-center justify-between">
                        <span className="text-xs font-semibold text-text-secondary">
                          2. Environment Variables (OTLP/HTTP Endpoint: {endpointBase}/v1/&#123;traces,metrics,logs&#125;)
                        </span>
                        <div className="flex items-center gap-3">
                          <button
                            type="button"
                            onClick={() => downloadFile(".env.tracepilot.example", snippet.env)}
                            className="inline-flex items-center gap-1 text-xs text-text-secondary hover:text-text-primary"
                          >
                            <Download className="h-3 w-3" /> Download .env
                          </button>
                          <button
                            type="button"
                            onClick={() => void copyText("env", snippet.env)}
                            className="text-xs text-accent-primary hover:underline"
                          >
                            {copiedKey === "env" ? "Copied" : "Copy"}
                          </button>
                        </div>
                      </div>
                      <pre className="overflow-x-auto rounded-lg border border-border-subtle bg-bg-canvas p-3 font-mono text-xs text-text-primary">
                        {snippet.env}
                      </pre>
                    </div>

                    <div>
                      <div className="mb-1 flex items-center justify-between">
                        <span className="text-xs font-semibold text-text-secondary">
                          3. {connectionMethod === "collector" ? "Collector YAML" : connectionMethod === "rest" ? "REST API Request" : "SDK Initialization Snippet"}
                        </span>
                        <div className="flex items-center gap-3">
                          <button
                            type="button"
                            onClick={() =>
                              downloadFile(
                                connectionMethod === "collector"
                                  ? "otel-collector-config.yaml"
                                  : `tracepilot-${language}-setup.txt`,
                                snippet.code
                              )
                            }
                            className="inline-flex items-center gap-1 text-xs text-text-secondary hover:text-text-primary"
                          >
                            <Download className="h-3 w-3" /> Download
                          </button>
                          <button
                            type="button"
                            onClick={() => void copyText("code", snippet.code)}
                            className="text-xs text-accent-primary hover:underline"
                          >
                            {copiedKey === "code" ? "Copied" : "Copy"}
                          </button>
                        </div>
                      </div>
                      <pre className="overflow-x-auto rounded-lg border border-border-subtle bg-bg-canvas p-3 font-mono text-xs text-text-primary">
                        {snippet.code}
                      </pre>
                    </div>
                  </div>
                </section>

                {/* Credentials & Security Events */}
                <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                  <section className="rounded-xl border border-border-default bg-bg-surface p-5 shadow-card space-y-3">
                    <h3 className="text-sm font-semibold text-text-primary">
                      Project Ingestion Credentials
                    </h3>
                    {credentials.length === 0 ? (
                      <EmptyState
                        title="No credentials yet"
                        description="Generate a project-scoped ingestion token above."
                      />
                    ) : (
                      <div className="divide-y divide-border-subtle">
                        {credentials.map((c) => (
                          <div key={c.id} className="flex items-center justify-between gap-3 py-3">
                            <div className="min-w-0">
                              <div className="flex items-center gap-2">
                                <span className="text-sm font-medium text-text-primary">
                                  {c.name}
                                </span>
                                <StatusBadge status={c.is_active ? "HEALTHY" : "CLOSED"} />
                              </div>
                              <p className="font-mono text-xs text-text-muted">
                                {c.key_prefix}… · {c.ingested_events_count} events
                              </p>
                            </div>
                            {c.is_active && (
                              <div className="flex items-center gap-2">
                                <button
                                  type="button"
                                  onClick={() =>
                                    setConfirmState({ open: true, mode: "rotate", cred: c })
                                  }
                                  className="inline-flex items-center gap-1 rounded border border-border-default px-2.5 py-1 text-xs font-medium text-text-secondary hover:bg-bg-secondary"
                                >
                                  <RotateCw className="h-3 w-3" />
                                  Rotate
                                </button>
                                <button
                                  type="button"
                                  onClick={() =>
                                    setConfirmState({ open: true, mode: "revoke", cred: c })
                                  }
                                  className="inline-flex items-center gap-1 rounded border border-status-critical/30 px-2.5 py-1 text-xs font-medium text-status-critical hover:bg-status-critical/5"
                                >
                                  <Trash2 className="h-3 w-3" />
                                  Revoke
                                </button>
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </section>

                  <section className="rounded-xl border border-border-default bg-bg-surface p-5 shadow-card space-y-3">
                    <div className="flex items-center gap-2">
                      <ShieldAlert className="h-4 w-4 text-text-secondary" />
                      <h3 className="text-sm font-semibold text-text-primary">
                        Recent Ingestion Security Events
                      </h3>
                    </div>
                    {securityEvents.length === 0 ? (
                      <EmptyState
                        title="No security events"
                        description="Invalid tokens, rate limits, and quota blocks appear here."
                      />
                    ) : (
                      <div className="divide-y divide-border-subtle">
                        {securityEvents.slice(0, 8).map((ev) => (
                          <div key={ev.id} className="py-2.5">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-xs font-medium text-text-primary">
                                {ev.event_type}
                              </span>
                              <span className="text-[11px] text-text-muted">
                                {new Date(ev.created_at).toLocaleString()}
                              </span>
                            </div>
                            <p className="text-xs text-text-secondary">{ev.detail}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </section>
                </div>
              </>
            ) : (
              <EmptyState
                title="Select or create a project"
                description="Create an organization and project in Step 1 to generate OTLP ingestion credentials."
              />
            )}
          </>
        )}
      </div>

      <ConfirmationDialog
        open={confirmState.open}
        title={
          confirmState.mode === "rotate"
            ? "Rotate Ingestion Credential"
            : "Revoke Ingestion Credential"
        }
        description={
          confirmState.mode === "rotate"
            ? `Rotating "${confirmState.cred?.name}" immediately revokes the current token and issues a new token.`
            : `Revoking "${confirmState.cred?.name}" immediately blocks all OTLP ingestion using this token.`
        }
        confirmLabel={confirmState.mode === "rotate" ? "Rotate Token" : "Revoke Token"}
        tone={confirmState.mode === "revoke" ? "critical" : "primary"}
        onConfirm={() => void handleConfirmCredentialAction()}
        onCancel={() => setConfirmState({ open: false, mode: "revoke", cred: null })}
      />
    </AppShell>
  );
}

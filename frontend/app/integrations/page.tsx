"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronDown,
  Copy,
  Download,
  Eye,
  EyeOff,
  KeyRound,
  Layers,
  Plus,
  RefreshCw,
  RotateCw,
  Server,
  Terminal,
  Trash2,
  Wifi,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/ui/Badge";
import { ConfirmationDialog } from "@/components/ui/ConfirmationDialog";
import { AnimatedAccordion, AnimatedToast, PageFadeIn } from "@/components/ui/Motion";
import { PageHeader } from "@/components/ui/PageHeader";
import { EmptyState, ErrorState, LoadingSkeleton, SignInPrompt } from "@/components/ui/StateViews";
import {
  api,
  ConnectionVerificationItem,
  CredentialCreatedItem,
  CredentialItem,
  IntegrationOverviewItem,
  OrganizationItem,
  ProjectItem,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  buildSetupArtifacts,
  LangId,
  MethodId,
  RuntimeTab,
  TECH_OPTIONS,
} from "@/lib/integrations-templates";

const STEPS = [
  { id: 1, label: "Project" },
  { id: 2, label: "Environment" },
  { id: 3, label: "Technology" },
  { id: 4, label: "Setup" },
  { id: 5, label: "Verify" },
];

const DRAFT_KEY = "tracepilot_onboarding_draft";

export default function IntegrationsPage() {
  const { token, user, loading: authLoading } = useAuth();
  const [viewMode, setViewMode] = useState<"wizard" | "overview">("wizard");
  const [step, setStep] = useState<number>(1);

  const [orgs, setOrgs] = useState<OrganizationItem[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState<string>("");
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [overview, setOverview] = useState<IntegrationOverviewItem[]>([]);

  const [selectedProjectId, setSelectedProjectId] = useState<string>("");
  const [environment, setEnvironment] = useState<string>("production");
  const [customEnv, setCustomEnv] = useState<string>("");
  const [language, setLanguage] = useState<LangId>("python");
  const [framework, setFramework] = useState<string>("FastAPI");
  const [method, setMethod] = useState<MethodId>("sdk");
  const [runtime, setRuntime] = useState<RuntimeTab>("powershell");

  const [credentials, setCredentials] = useState<CredentialItem[]>([]);
  const [newTokenOnce, setNewTokenOnce] = useState<CredentialCreatedItem | null>(null);
  const [showSecret, setShowSecret] = useState<boolean>(false);

  const [verification, setVerification] = useState<ConnectionVerificationItem | null>(null);
  const [verifying, setVerifying] = useState<boolean>(false);

  const [showCreateProject, setShowCreateProject] = useState<boolean>(false);
  const [newOrgName, setNewOrgName] = useState<string>("");
  const [newProjName, setNewProjName] = useState<string>("");

  const [showAdvanced, setShowAdvanced] = useState<boolean>(false);
  const [showTrouble, setShowTrouble] = useState<boolean>(false);
  const [toast, setToast] = useState<string>("");
  const [copiedId, setCopiedId] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(true);
  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string>("");

  const [confirmDisconnect, setConfirmDisconnect] = useState<IntegrationOverviewItem | null>(null);
  const [confirmRotate, setConfirmRotate] = useState<{ projectId: string; credId: string } | null>(
    null
  );

  const endpointBase = useMemo(
    () => (typeof window !== "undefined" ? process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000" : "http://localhost:8000"),
    []
  );

  // Restore non-secret onboarding draft
  useEffect(() => {
    try {
      const raw = sessionStorage.getItem(DRAFT_KEY);
      if (!raw) return;
      const d = JSON.parse(raw) as Partial<{
        step: number;
        selectedOrgId: string;
        selectedProjectId: string;
        environment: string;
        language: LangId;
        framework: string;
        method: MethodId;
        runtime: RuntimeTab;
      }>;
      if (d.step) setStep(d.step);
      if (d.selectedOrgId) setSelectedOrgId(d.selectedOrgId);
      if (d.selectedProjectId) setSelectedProjectId(d.selectedProjectId);
      if (d.environment) setEnvironment(d.environment);
      if (d.language) setLanguage(d.language);
      if (d.framework) setFramework(d.framework);
      if (d.method) setMethod(d.method);
      if (d.runtime) setRuntime(d.runtime);
    } catch {
      // ignore invalid draft
    }
  }, []);

  // Persist non-secret selections only (NEVER store tokens)
  useEffect(() => {
    try {
      sessionStorage.setItem(
        DRAFT_KEY,
        JSON.stringify({
          step,
          selectedOrgId,
          selectedProjectId,
          environment,
          language,
          framework,
          method,
          runtime,
        })
      );
    } catch {
      // ignore storage errors
    }
  }, [step, selectedOrgId, selectedProjectId, environment, language, framework, method, runtime]);

  const loadAll = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const [orgList, ovList] = await Promise.all([
        api.listOrganizations(token),
        api.listIntegrationsOverview(token),
      ]);
      setOrgs(orgList);
      setOverview(ovList);
      if (orgList.length > 0 && !selectedOrgId) {
        setSelectedOrgId(orgList[0].id);
      }
      if (ovList.some((o) => o.connected) && !sessionStorage.getItem(DRAFT_KEY)) {
        setViewMode("overview");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load integrations");
    } finally {
      setLoading(false);
    }
  }, [token, selectedOrgId]);

  const loadOrgProjects = useCallback(
    async (orgId: string) => {
      if (!token || !orgId) {
        setProjects([]);
        return;
      }
      try {
        const list = await api.listProjects(token, orgId);
        setProjects(list);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load projects");
      }
    },
    [token]
  );

  const loadProjectCreds = useCallback(
    async (projectId: string) => {
      if (!token || !projectId) {
        setCredentials([]);
        return;
      }
      try {
        const creds = await api.listCredentials(token, projectId);
        setCredentials(creds);
      } catch {
        // ignore if project deleted
      }
    },
    [token]
  );

  useEffect(() => {
    if (!authLoading && token) void loadAll();
  }, [authLoading, token, loadAll]);

  useEffect(() => {
    if (selectedOrgId) void loadOrgProjects(selectedOrgId);
  }, [selectedOrgId, loadOrgProjects]);

  useEffect(() => {
    if (selectedProjectId) void loadProjectCreds(selectedProjectId);
  }, [selectedProjectId, loadProjectCreds]);

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(""), 2600);
  };

  const handleCopy = async (id: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    showToast("Copied to clipboard");
    setTimeout(() => setCopiedId(""), 1800);
  };

  const handleDownload = (filename: string, content: string) => {
    const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
    showToast(`Downloaded ${filename}`);
  };

  const handleCreateProjectFlow = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !newProjName.trim()) return;
    setBusy(true);
    setError("");
    try {
      let orgId = selectedOrgId;
      if (!orgId) {
        const createdOrg = await api.createOrganization(token, {
          name: newOrgName.trim() || "Default Organization",
        });
        setOrgs((prev) => [...prev, createdOrg]);
        orgId = createdOrg.id;
        setSelectedOrgId(orgId);
      }
      const createdProj = await api.createProject(token, orgId, {
        name: newProjName.trim(),
        environment: environment === "custom" ? customEnv.trim() || "custom" : environment,
        description: "",
      });
      setProjects((prev) => [createdProj, ...prev]);
      setSelectedProjectId(createdProj.id);
      setNewProjName("");
      setNewOrgName("");
      setShowCreateProject(false);
      await loadAll();
      setStep(2);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create project");
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateKey = async () => {
    if (!token || !selectedProjectId) return;
    setBusy(true);
    setError("");
    try {
      const created = await api.createCredential(token, selectedProjectId, {
        name: `${language}-${environment}-key`,
        description: `${method.toUpperCase()} integration for ${framework}`,
        expires_in_days: 90,
      });
      setNewTokenOnce(created);
      setShowSecret(true);
      await loadProjectCreds(selectedProjectId);
      showToast("Ingestion key generated (shown once)");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate ingestion key");
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyConnection = async () => {
    if (!token || !selectedProjectId) return;
    setVerifying(true);
    setError("");
    try {
      const res = await api.verifyProjectConnection(token, selectedProjectId);
      setVerification(res);
      await loadAll();
    } catch (err) {
      setVerification({
        project_id: selectedProjectId,
        status: "ENDPOINT_ERROR",
        connected: false,
        message: err instanceof Error ? err.message : "Failed to reach verification endpoint",
        persisted_signals: { logs: 0, metrics: 0, traces: 0 },
        available_signals: [],
        last_telemetry_at: null,
        connected_services: [],
        recent_errors: [],
        checked_at: new Date().toISOString(),
      });
    } finally {
      setVerifying(false);
    }
  };

  const handleDisconnectProject = async () => {
    if (!token || !confirmDisconnect) return;
    setBusy(true);
    try {
      const creds = await api.listCredentials(token, confirmDisconnect.project_id);
      for (const c of creds.filter((x) => x.is_active)) {
        await api.revokeCredential(token, confirmDisconnect.project_id, c.id);
      }
      setConfirmDisconnect(null);
      await loadAll();
      showToast(`Disconnected ${confirmDisconnect.project_name}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to disconnect integration");
    } finally {
      setBusy(false);
    }
  };

  const handleRotateConfirm = async () => {
    if (!token || !confirmRotate) return;
    setBusy(true);
    try {
      const rotated = await api.rotateCredential(
        token,
        confirmRotate.projectId,
        confirmRotate.credId
      );
      setNewTokenOnce(rotated);
      setShowSecret(true);
      setConfirmRotate(null);
      await loadProjectCreds(confirmRotate.projectId);
      showToast("Credential rotated — copy your new token");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to rotate credential");
    } finally {
      setBusy(false);
    }
  };

  const activeProject =
    projects.find((p) => p.id === selectedProjectId) ??
    overview.find((o) => o.project_id === selectedProjectId);
  const projectName =
    activeProject && "name" in activeProject
      ? activeProject.name
      : activeProject?.project_name ?? "my-service";
  const projectSlug =
    activeProject && "slug" in activeProject
      ? activeProject.slug
      : activeProject?.project_slug ?? "my-service";

  const resolvedEnv = environment === "custom" ? customEnv.trim() || "custom" : environment;
  const activeCred = credentials.find((c) => c.is_active) ?? null;
  const maskedToken = newTokenOnce
    ? showSecret
      ? newTokenOnce.plaintext_token
      : `${newTokenOnce.key_prefix}${"•".repeat(20)}`
    : "<YOUR_TRACEPILOT_INGEST_KEY>";

  const artifacts = buildSetupArtifacts({
    endpoint: endpointBase,
    tokenDisplay: newTokenOnce ? newTokenOnce.plaintext_token : "<YOUR_TRACEPILOT_INGEST_KEY>",
    serviceName: projectSlug,
    environment: resolvedEnv,
    language,
    framework,
    method,
    runtime,
  });

  const selectedTech = TECH_OPTIONS.find((t) => t.id === language) ?? TECH_OPTIONS[0];

  if (!authLoading && !user) {
    return (
      <AppShell>
        <PageHeader
          title="Connect your application"
          subtitle="Start sending logs, metrics, and traces to TracePilot in a few simple steps."
        />
        <SignInPrompt feature="integrations and telemetry onboarding" />
      </AppShell>
    );
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-5xl space-y-6">
        <PageHeader
          title="Connect your application"
          subtitle="Start sending logs, metrics, and traces to TracePilot in a few simple steps."
          actions={
            <div className="flex items-center gap-2">
              {overview.length > 0 && (
                <button
                  type="button"
                  onClick={() => setViewMode(viewMode === "wizard" ? "overview" : "wizard")}
                  className="rounded-lg border border-border-default bg-bg-surface px-3 py-2 text-xs font-medium text-text-primary hover:bg-bg-secondary"
                >
                  {viewMode === "wizard" ? `Connected Overview (${overview.length})` : "+ Connect application"}
                </button>
              )}
              <Link
                href="/docs"
                className="rounded-lg border border-border-default bg-bg-surface px-3 py-2 text-xs font-medium text-text-secondary hover:bg-bg-secondary"
              >
                Docs
              </Link>
            </div>
          }
        />

        <AnimatedToast
          visible={Boolean(toast)}
          className="fixed bottom-5 right-5 z-50 flex items-center gap-2 rounded-lg border border-status-healthy/40 bg-bg-surface px-4 py-2.5 text-xs font-medium text-text-primary shadow-lg"
        >
          <CheckCircle2 className="h-4 w-4 text-status-healthy" />
          {toast}
        </AnimatedToast>

        {error && <ErrorState message={error} onRetry={() => void loadAll()} />}

        {loading ? (
          <LoadingSkeleton rows={5} />
        ) : viewMode === "overview" ? (
          /* CONNECTED INTEGRATIONS OVERVIEW */
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-text-primary">Your Integrations</h2>
              <button
                type="button"
                onClick={() => {
                  setStep(1);
                  setViewMode("wizard");
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-accent-primary px-3 py-1.5 text-xs font-medium text-white"
              >
                <Plus className="h-3.5 w-3.5" /> Connect another service
              </button>
            </div>

            {overview.length === 0 ? (
              <EmptyState
                title="No integrations configured yet"
                description="Use the onboarding wizard to connect your first application."
              />
            ) : (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {overview.map((item) => (
                  <div
                    key={item.project_id}
                    className="rounded-xl border border-border-default bg-bg-surface p-5 shadow-card space-y-4"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2">
                          <h3 className="text-sm font-semibold text-text-primary">
                            {item.project_name}
                          </h3>
                          <span className="rounded bg-bg-secondary px-2 py-0.5 font-mono text-[10px] text-text-secondary">
                            {item.environment}
                          </span>
                        </div>
                        <p className="text-xs text-text-muted">
                          {item.organization_name} ·{" "}
                          {item.connected_services.length > 0
                            ? item.connected_services.join(", ")
                            : "No services reported yet"}
                        </p>
                      </div>
                      <StatusBadge status={item.connected ? "HEALTHY" : "WAITING"} />
                    </div>

                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-text-secondary">
                      <span>
                        Last telemetry:{" "}
                        {item.last_telemetry_at
                          ? new Date(item.last_telemetry_at).toLocaleString()
                          : "None"}
                      </span>
                      <span>·</span>
                      <span>
                        Signals:{" "}
                        {item.available_signals.length > 0
                          ? item.available_signals.join(", ")
                          : "None"}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-border-subtle">
                      <Link
                        href={`/explorer?project_id=${encodeURIComponent(item.project_id)}`}
                        className="rounded-md border border-border-default px-2.5 py-1 text-xs font-medium text-text-primary hover:bg-bg-secondary"
                      >
                        View telemetry
                      </Link>
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedOrgId(item.organization_id);
                          setSelectedProjectId(item.project_id);
                          setEnvironment(item.environment);
                          setStep(4);
                          setViewMode("wizard");
                        }}
                        className="rounded-md border border-border-default px-2.5 py-1 text-xs font-medium text-text-secondary hover:bg-bg-secondary"
                      >
                        View configuration
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDisconnect(item)}
                        className="ml-auto inline-flex items-center gap-1 rounded-md border border-status-critical/30 px-2.5 py-1 text-xs font-medium text-status-critical hover:bg-status-critical/5"
                      >
                        <Trash2 className="h-3 w-3" /> Disconnect
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : (
          /* 5-STEP ONBOARDING WIZARD */
          <PageFadeIn keyProp={step} className="space-y-6">
            {/* Simple 5-Step Progress Indicator */}
            <nav aria-label="Onboarding progress" className="rounded-xl border border-border-default bg-bg-surface p-3 shadow-card">
              <ol className="grid grid-cols-5 gap-2">
                {STEPS.map((s) => {
                  const isCurrent = step === s.id;
                  const isDone = step > s.id;
                  return (
                    <li key={s.id}>
                      <button
                        type="button"
                        onClick={() => {
                          if (s.id === 1 || selectedProjectId) setStep(s.id);
                        }}
                        disabled={s.id > 1 && !selectedProjectId}
                        className={`flex w-full items-center justify-center gap-2 rounded-lg px-2 py-2 text-xs font-medium transition-colors ${
                          isCurrent
                            ? "bg-accent-primary text-white"
                            : isDone
                              ? "bg-accent-primary/10 text-accent-primary"
                              : "text-text-muted hover:bg-bg-secondary disabled:opacity-40"
                        }`}
                      >
                        <span className="font-mono text-[11px]">{s.id}.</span>
                        <span className="hidden sm:inline">{s.label}</span>
                      </button>
                    </li>
                  );
                })}
              </ol>
            </nav>

            {/* STEP 1: PROJECT */}
            {step === 1 && (
              <section className="rounded-xl border border-border-default bg-bg-surface p-6 shadow-card space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-semibold text-text-primary">
                      Where should we send your telemetry?
                    </h2>
                    <p className="text-xs text-text-secondary">
                      Select an existing project or create a new one for your application.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowCreateProject((v) => !v)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-accent-primary px-3 py-2 text-xs font-medium text-white"
                  >
                    <Plus className="h-3.5 w-3.5" /> Create project
                  </button>
                </div>

                {(showCreateProject || overview.length === 0) && (
                  <form
                    onSubmit={handleCreateProjectFlow}
                    className="rounded-lg border border-border-subtle bg-bg-canvas p-4 space-y-3"
                  >
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      {orgs.length === 0 ? (
                        <div>
                          <label className="mb-1 block text-xs font-medium text-text-secondary">
                            Organization Name
                          </label>
                          <input
                            type="text"
                            required
                            placeholder="Acme Engineering"
                            value={newOrgName}
                            onChange={(e) => setNewOrgName(e.target.value)}
                            className="w-full rounded-lg border border-border-default bg-bg-surface px-3 py-2 text-sm"
                          />
                        </div>
                      ) : (
                        <div>
                          <label className="mb-1 block text-xs font-medium text-text-secondary">
                            Organization
                          </label>
                          <select
                            value={selectedOrgId}
                            onChange={(e) => setSelectedOrgId(e.target.value)}
                            className="w-full rounded-lg border border-border-default bg-bg-surface px-3 py-2 text-sm"
                          >
                            {orgs.map((o) => (
                              <option key={o.id} value={o.id}>
                                {o.name}
                              </option>
                            ))}
                          </select>
                        </div>
                      )}
                      <div>
                        <label className="mb-1 block text-xs font-medium text-text-secondary">
                          Project Name
                        </label>
                        <input
                          type="text"
                          required
                          placeholder="checkout-api"
                          value={newProjName}
                          onChange={(e) => setNewProjName(e.target.value)}
                          className="w-full rounded-lg border border-border-default bg-bg-surface px-3 py-2 text-sm"
                        />
                      </div>
                    </div>
                    <button
                      type="submit"
                      disabled={busy || !newProjName.trim()}
                      className="rounded-lg bg-accent-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
                    >
                      {busy ? "Creating..." : "Create & Continue"}
                    </button>
                  </form>
                )}

                {overview.length > 0 && (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {overview.map((item) => {
                      const isSelected = selectedProjectId === item.project_id;
                      return (
                        <button
                          key={item.project_id}
                          type="button"
                          onClick={() => {
                            setSelectedOrgId(item.organization_id);
                            setSelectedProjectId(item.project_id);
                            setEnvironment(item.environment);
                            setStep(2);
                          }}
                          className={`flex flex-col items-start gap-2 rounded-xl border p-4 text-left transition-colors ${
                            isSelected
                              ? "border-accent-primary bg-accent-primary/5"
                              : "border-border-default bg-bg-canvas hover:border-accent-primary/50"
                          }`}
                        >
                          <div className="flex w-full items-center justify-between">
                            <span className="text-sm font-semibold text-text-primary">
                              {item.project_name}
                            </span>
                            <StatusBadge status={item.connected ? "HEALTHY" : "WAITING"} />
                          </div>
                          <span className="text-xs text-text-muted">
                            {item.organization_name} · {item.environment}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </section>
            )}

            {/* STEP 2: ENVIRONMENT */}
            {step === 2 && (
              <section className="rounded-xl border border-border-default bg-bg-surface p-6 shadow-card space-y-5">
                <div>
                  <h2 className="text-lg font-semibold text-text-primary">
                    Which environment are you connecting?
                  </h2>
                  <p className="text-xs text-text-secondary">
                    Environment tags (<code className="font-mono">deployment.environment</code>) keep
                    development, staging, and production telemetry cleanly separated.
                  </p>
                </div>

                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {[
                    { id: "development", label: "Development", desc: "Local & feature testing" },
                    { id: "staging", label: "Staging", desc: "Pre-production QA" },
                    { id: "production", label: "Production", desc: "Live customer traffic" },
                    { id: "custom", label: "Custom", desc: "Specify environment name" },
                  ].map((envOpt) => (
                    <button
                      key={envOpt.id}
                      type="button"
                      onClick={() => setEnvironment(envOpt.id)}
                      className={`rounded-xl border p-4 text-left ${
                        environment === envOpt.id
                          ? "border-accent-primary bg-accent-primary/10"
                          : "border-border-default bg-bg-canvas hover:border-accent-primary/50"
                      }`}
                    >
                      <div className="text-sm font-semibold text-text-primary">{envOpt.label}</div>
                      <div className="mt-1 text-xs text-text-muted">{envOpt.desc}</div>
                    </button>
                  ))}
                </div>

                {environment === "custom" && (
                  <input
                    type="text"
                    placeholder="e.g. sandbox-eu"
                    value={customEnv}
                    onChange={(e) => setCustomEnv(e.target.value)}
                    className="w-full max-w-xs rounded-lg border border-border-default bg-bg-canvas px-3 py-2 text-sm"
                  />
                )}

                <div className="flex items-center justify-between pt-2">
                  <button
                    type="button"
                    onClick={() => setStep(1)}
                    className="inline-flex items-center gap-1 text-xs font-medium text-text-secondary hover:text-text-primary"
                  >
                    <ArrowLeft className="h-3.5 w-3.5" /> Back
                  </button>
                  <button
                    type="button"
                    onClick={() => setStep(3)}
                    className="inline-flex items-center gap-1 rounded-lg bg-accent-primary px-4 py-2 text-xs font-medium text-white"
                  >
                    Continue <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </section>
            )}

            {/* STEP 3: TECHNOLOGY */}
            {step === 3 && (
              <section className="rounded-xl border border-border-default bg-bg-surface p-6 shadow-card space-y-5">
                <div>
                  <h2 className="text-lg font-semibold text-text-primary">
                    What is your application built with?
                  </h2>
                  <p className="text-xs text-text-secondary">
                    Choose your language and framework to tailor the OpenTelemetry setup.
                  </p>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {TECH_OPTIONS.map((tech) => {
                    const active = language === tech.id;
                    return (
                      <button
                        key={tech.id}
                        type="button"
                        onClick={() => {
                          setLanguage(tech.id);
                          setFramework(tech.frameworks[0]);
                          if (tech.id === "other") setMethod("collector");
                        }}
                        className={`flex flex-col items-start gap-2 rounded-xl border p-4 text-left transition-colors ${
                          active
                            ? "border-accent-primary bg-accent-primary/10"
                            : "border-border-default bg-bg-canvas hover:border-accent-primary/50"
                        }`}
                      >
                        <div className="flex w-full items-center justify-between">
                          <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-bg-surface border border-border-default font-mono text-xs font-bold text-accent-primary">
                            {tech.shortCode}
                          </span>
                          <span className="rounded bg-bg-surface px-2 py-0.5 text-[10px] font-medium text-text-muted border border-border-subtle">
                            {tech.availability}
                          </span>
                        </div>
                        <div className="text-sm font-semibold text-text-primary">{tech.name}</div>
                        <p className="text-xs text-text-secondary">{tech.description}</p>
                        <span className="text-[11px] font-mono text-text-muted">{tech.methods}</span>
                      </button>
                    );
                  })}
                </div>

                <div className="space-y-2">
                  <p className="text-xs font-semibold text-text-secondary">Framework</p>
                  <div className="flex flex-wrap gap-2">
                    {selectedTech.frameworks.map((fw) => (
                      <button
                        key={fw}
                        type="button"
                        onClick={() => setFramework(fw)}
                        className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
                          framework === fw
                            ? "border-accent-primary bg-accent-primary text-white"
                            : "border-border-default bg-bg-canvas text-text-secondary"
                        }`}
                      >
                        {fw}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="flex items-center justify-between pt-2">
                  <button
                    type="button"
                    onClick={() => setStep(2)}
                    className="inline-flex items-center gap-1 text-xs font-medium text-text-secondary hover:text-text-primary"
                  >
                    <ArrowLeft className="h-3.5 w-3.5" /> Back
                  </button>
                  <button
                    type="button"
                    onClick={() => setStep(4)}
                    className="inline-flex items-center gap-1 rounded-lg bg-accent-primary px-4 py-2 text-xs font-medium text-white"
                  >
                    Continue to Setup <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </section>
            )}

            {/* STEP 4: CONNECTION METHOD & GENERATED CONFIGURATION */}
            {step === 4 && (
              <section className="space-y-5">
                {/* 3 Connection Method Cards */}
                <div className="rounded-xl border border-border-default bg-bg-surface p-6 shadow-card space-y-4">
                  <h2 className="text-base font-semibold text-text-primary">
                    Choose how to connect
                  </h2>
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                    {[
                      {
                        id: "sdk" as MethodId,
                        title: "Connect using an SDK",
                        desc: "Add OpenTelemetry instrumentation to your application and send telemetry directly to TracePilot.",
                        best: "Best for: Developers who can modify application code.",
                        icon: Terminal,
                      },
                      {
                        id: "collector" as MethodId,
                        title: "Connect using OpenTelemetry Collector",
                        desc: "Collect telemetry from one or more applications and forward it via a centralized pipeline.",
                        best: "Best for: Docker, Kubernetes, Linux servers, and gRPC apps.",
                        icon: Server,
                      },
                      {
                        id: "http" as MethodId,
                        title: "Send telemetry using HTTP",
                        desc: "Send OTLP/HTTP JSON directly to /v1/logs, /v1/metrics, or /v1/traces.",
                        best: "Best for: Custom applications and lightweight scripts.",
                        icon: Layers,
                      },
                    ].map((card) => {
                      const Icon = card.icon;
                      const active = method === card.id;
                      return (
                        <button
                          key={card.id}
                          type="button"
                          onClick={() => setMethod(card.id)}
                          className={`flex flex-col items-start gap-2 rounded-xl border p-4 text-left ${
                            active
                              ? "border-accent-primary bg-accent-primary/10"
                              : "border-border-default bg-bg-canvas hover:border-accent-primary/50"
                          }`}
                        >
                          <Icon className="h-4 w-4 text-accent-primary" />
                          <div className="text-sm font-semibold text-text-primary">{card.title}</div>
                          <p className="text-xs text-text-secondary">{card.desc}</p>
                          <span className="text-[11px] text-text-muted">{card.best}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Collector Architecture Diagram */}
                {method === "collector" && (
                  <div className="rounded-xl border border-border-default bg-bg-surface p-5 shadow-card space-y-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-text-muted">
                      Customer-Side Collector Pipeline
                    </h3>
                    <pre className="overflow-x-auto rounded-lg bg-bg-canvas p-3 font-mono text-[11px] leading-snug text-text-primary">
{`CUSTOMER APPLICATION (OTel SDK: gRPC :4317 / HTTP :4318)
        |
        v
CUSTOMER-SIDE OPENTELEMETRY COLLECTOR (memory_limiter + batch)
        |  Authorization: Bearer tp_ing_... (OTLP/HTTP gzip)
        v
TRACEPILOT AUTHENTICATED INGESTION (/v1/traces, /v1/metrics, /v1/logs)
        |
        v
TENANT-SCOPED STORAGE -> TRACEPILOT EXPLORER`}
                    </pre>
                  </div>
                )}

                {/* What You Need + Credential Generation */}
                <div className="rounded-xl border border-border-default bg-bg-surface p-6 shadow-card space-y-5">
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-subtle pb-4">
                    <div>
                      <h3 className="text-base font-semibold text-text-primary">
                        Setup for {projectName} ({resolvedEnv})
                      </h3>
                      <p className="text-xs text-text-secondary">
                        {selectedTech.name} · {framework} · Endpoint:{" "}
                        <code className="font-mono">{endpointBase}/v1/&#123;traces,metrics,logs&#125;</code>
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      {activeCred && (
                        <button
                          type="button"
                          onClick={() =>
                            setConfirmRotate({ projectId: selectedProjectId, credId: activeCred.id })
                          }
                          className="inline-flex items-center gap-1.5 rounded-lg border border-border-default px-3 py-1.5 text-xs font-medium text-text-secondary hover:bg-bg-secondary"
                        >
                          <RotateCw className="h-3.5 w-3.5" /> Rotate key
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleGenerateKey()}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-accent-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                      >
                        <KeyRound className="h-3.5 w-3.5" />
                        {activeCred ? "Generate new key" : "Generate ingestion key"}
                      </button>
                    </div>
                  </div>

                  {/* Security Warning & One-time Token Box */}
                  <div className="rounded-lg border border-status-warning/40 bg-status-warning/5 p-3.5 space-y-2">
                    <div className="flex items-center gap-2 text-xs font-semibold text-text-primary">
                      <AlertTriangle className="h-4 w-4 text-status-warning" />
                      Never commit your TracePilot ingestion key to Git or expose it in frontend code.
                    </div>
                    {newTokenOnce ? (
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded bg-bg-surface p-2 border border-border-default">
                        <code className="font-mono text-xs text-text-primary break-all">
                          {maskedToken}
                        </code>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => setShowSecret((v) => !v)}
                            className="inline-flex items-center gap-1 rounded border border-border-default px-2 py-1 text-[11px]"
                          >
                            {showSecret ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
                            {showSecret ? "Hide" : "Show"}
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleCopy("token", newTokenOnce.plaintext_token)}
                            className="inline-flex items-center gap-1 rounded bg-accent-primary px-2.5 py-1 text-[11px] font-medium text-white"
                          >
                            {copiedId === "token" ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                            Copy key
                          </button>
                        </div>
                      </div>
                    ) : activeCred ? (
                      <p className="text-xs text-text-secondary">
                        Active key: <code className="font-mono">{activeCred.key_prefix}…</code> (generate or rotate to reveal a new key once).
                      </p>
                    ) : (
                      <p className="text-xs text-text-secondary">
                        Click <strong>Generate ingestion key</strong> above to create a project-scoped <code className="font-mono">tp_ing_</code> credential.
                      </p>
                    )}
                  </div>

                  {/* OS / Runtime Selector */}
                  <div className="flex flex-wrap items-center gap-1.5">
                    {(
                      [
                        { id: "powershell", label: "Windows PowerShell" },
                        { id: "bash", label: "macOS / Linux" },
                        { id: "docker", label: "Docker" },
                        { id: "kubernetes", label: "Kubernetes" },
                      ] as const
                    ).map((rt) => (
                      <button
                        key={rt.id}
                        type="button"
                        onClick={() => setRuntime(rt.id)}
                        className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                          runtime === rt.id
                            ? "bg-accent-primary text-white"
                            : "bg-bg-secondary text-text-secondary hover:text-text-primary"
                        }`}
                      >
                        {rt.label}
                      </button>
                    ))}
                  </div>

                  {/* Numbered Setup Sequence */}
                  <div className="space-y-4">
                    {[
                      {
                        num: 1,
                        title: "Install dependencies",
                        text: artifacts.installCmd,
                        id: "install",
                      },
                      {
                        num: 2,
                        title: "Configure your credentials",
                        text: artifacts.envCmd,
                        id: "env",
                        download: { name: ".env.tracepilot.example", content: artifacts.envFileContent },
                      },
                      {
                        num: 3,
                        title: `Add integration configuration (${artifacts.configTitle})`,
                        text: artifacts.configContent,
                        id: "config",
                        download: { name: artifacts.configFilename, content: artifacts.configContent },
                      },
                      {
                        num: 4,
                        title: "Restart or run your application",
                        text: artifacts.startCmd,
                        id: "start",
                      },
                      {
                        num: 5,
                        title: "Send test traffic",
                        text: artifacts.testTrafficCmd,
                        id: "traffic",
                      },
                    ].map((blk) => (
                      <div key={blk.id} className="rounded-lg border border-border-subtle bg-bg-canvas p-3.5 space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-text-primary">
                            STEP {blk.num} — {blk.title}
                          </span>
                          <div className="flex items-center gap-2">
                            {blk.download && (
                              <button
                                type="button"
                                onClick={() => handleDownload(blk.download.name, blk.download.content)}
                                className="inline-flex items-center gap-1 rounded border border-border-default bg-bg-surface px-2 py-1 text-[11px] font-medium text-text-secondary hover:text-text-primary"
                              >
                                <Download className="h-3 w-3" /> Download
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => void handleCopy(blk.id, blk.text)}
                              className="inline-flex items-center gap-1 rounded border border-border-default bg-bg-surface px-2 py-1 text-[11px] font-medium text-text-secondary hover:text-text-primary"
                            >
                              {copiedId === blk.id ? (
                                <Check className="h-3 w-3 text-status-healthy" />
                              ) : (
                                <Copy className="h-3 w-3" />
                              )}
                              Copy
                            </button>
                          </div>
                        </div>
                        <pre className="overflow-x-auto font-mono text-xs text-text-primary">
                          {blk.text}
                        </pre>
                      </div>
                    ))}
                  </div>

                  {/* Progressive Disclosure: Advanced & Troubleshooting */}
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 pt-2">
                    <div className="rounded-lg border border-border-subtle p-3">
                      <button
                        type="button"
                        onClick={() => setShowAdvanced((v) => !v)}
                        className="flex w-full items-center justify-between text-xs font-semibold text-text-secondary"
                      >
                        <span>Advanced settings (Zero-code Python &amp; OTLP details)</span>
                        <ChevronDown className="h-3.5 w-3.5" />
                      </button>
                      <AnimatedAccordion open={showAdvanced}>
                        <div className="mt-2 space-y-1.5 text-xs text-text-secondary">
                          <p>Dependencies: {artifacts.dependencies}</p>
                          <p>
                            Python zero-code CLI: set{" "}
                            <code className="font-mono">OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf</code>,{" "}
                            <code className="font-mono">OTEL_EXPORTER_OTLP_ENDPOINT={endpointBase}</code>, and{" "}
                            <code className="font-mono">OTEL_EXPORTER_OTLP_HEADERS=&quot;Authorization=Bearer ...&quot;</code>.
                          </p>
                        </div>
                      </AnimatedAccordion>
                    </div>

                    <div className="rounded-lg border border-border-subtle p-3">
                      <button
                        type="button"
                        onClick={() => setShowTrouble((v) => !v)}
                        className="flex w-full items-center justify-between text-xs font-semibold text-text-secondary"
                      >
                        <span>Having trouble?</span>
                        <ChevronDown className="h-3.5 w-3.5" />
                      </button>
                      <AnimatedAccordion open={showTrouble}>
                        <ul className="mt-2 list-disc pl-4 space-y-1 text-xs text-text-secondary">
                          <li>401: Check your <code className="font-mono">tp_ing_</code> key is active and not revoked.</li>
                          <li>403: Ensure HTTPS when <code className="font-mono">OTLP_REQUIRE_TLS=true</code>.</li>
                          <li>Need CLI diagnostics? Run <code className="font-mono">npx @tracepilot/cli doctor</code>.</li>
                        </ul>
                      </AnimatedAccordion>
                    </div>
                  </div>

                  <div className="flex items-center justify-between pt-2">
                    <button
                      type="button"
                      onClick={() => setStep(3)}
                      className="inline-flex items-center gap-1 text-xs font-medium text-text-secondary hover:text-text-primary"
                    >
                      <ArrowLeft className="h-3.5 w-3.5" /> Back
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setStep(5);
                        void handleVerifyConnection();
                      }}
                      className="inline-flex items-center gap-1 rounded-lg bg-accent-primary px-4 py-2 text-xs font-medium text-white"
                    >
                      STEP 6 — Verify Connection <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              </section>
            )}

            {/* STEP 5: VERIFY CONNECTION & SUCCESS */}
            {step === 5 && (
              <section className="rounded-xl border border-border-default bg-bg-surface p-6 shadow-card space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-semibold text-text-primary">
                      {verification?.connected
                        ? "Your application is connected!"
                        : "Let's verify your connection."}
                    </h2>
                    <p className="text-xs text-text-secondary">
                      Checks real persisted telemetry in TracePilot for {projectName} ({resolvedEnv}).
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={verifying}
                    onClick={() => void handleVerifyConnection()}
                    className="inline-flex items-center gap-2 rounded-lg bg-accent-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
                  >
                    {verifying ? (
                      <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Wifi className="h-3.5 w-3.5" />
                    )}
                    Test Connection
                  </button>
                </div>

                {verification && (
                  <div className="rounded-xl border border-border-default bg-bg-canvas p-5 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <StatusBadge status={verification.status} />
                      <span className="font-mono text-xs text-text-muted">
                        Checked: {new Date(verification.checked_at).toLocaleTimeString()}
                      </span>
                    </div>
                    <p className="text-sm text-text-primary">{verification.message}</p>

                    <div className="grid grid-cols-3 gap-3">
                      {(["logs", "metrics", "traces"] as const).map((sig) => (
                        <div
                          key={sig}
                          className="rounded-lg border border-border-subtle bg-bg-surface p-3"
                        >
                          <div className="text-[11px] uppercase text-text-muted">{sig}</div>
                          <div className="mt-1 font-mono text-xl font-bold tabular-nums text-text-primary">
                            {verification.persisted_signals[sig] ?? 0}
                          </div>
                        </div>
                      ))}
                    </div>

                    {verification.connected_services.length > 0 && (
                      <p className="text-xs text-text-secondary">
                        Connected services:{" "}
                        <span className="font-mono text-text-primary">
                          {verification.connected_services.join(", ")}
                        </span>
                      </p>
                    )}

                    {/* Action buttons: signal buttons enabled only when that signal was received */}
                    <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-border-subtle">
                      <Link
                        href={`/explorer?project_id=${encodeURIComponent(selectedProjectId)}`}
                        className="rounded-lg bg-accent-primary px-3.5 py-2 text-xs font-medium text-white"
                      >
                        Open Explorer
                      </Link>
                      {verification.persisted_signals.traces > 0 && (
                        <Link
                          href={`/traces?project_id=${encodeURIComponent(selectedProjectId)}`}
                          className="rounded-lg border border-border-default bg-bg-surface px-3 py-2 text-xs font-medium text-text-primary hover:bg-bg-secondary"
                        >
                          View Traces
                        </Link>
                      )}
                      {verification.persisted_signals.logs > 0 && (
                        <Link
                          href={`/explorer?project_id=${encodeURIComponent(selectedProjectId)}`}
                          className="rounded-lg border border-border-default bg-bg-surface px-3 py-2 text-xs font-medium text-text-primary hover:bg-bg-secondary"
                        >
                          View Logs
                        </Link>
                      )}
                      {verification.persisted_signals.metrics > 0 && (
                        <Link
                          href={`/metrics?project_id=${encodeURIComponent(selectedProjectId)}`}
                          className="rounded-lg border border-border-default bg-bg-surface px-3 py-2 text-xs font-medium text-text-primary hover:bg-bg-secondary"
                        >
                          View Metrics
                        </Link>
                      )}
                      <button
                        type="button"
                        onClick={() => setViewMode("overview")}
                        className="ml-auto text-xs font-medium text-text-secondary hover:text-text-primary"
                      >
                        Manage credentials →
                      </button>
                    </div>
                  </div>
                )}

                <div className="flex items-center justify-between">
                  <button
                    type="button"
                    onClick={() => setStep(4)}
                    className="inline-flex items-center gap-1 text-xs font-medium text-text-secondary hover:text-text-primary"
                  >
                    <ArrowLeft className="h-3.5 w-3.5" /> View setup instructions
                  </button>
                  <button
                    type="button"
                    onClick={() => setStep(1)}
                    className="text-xs font-medium text-accent-primary hover:underline"
                  >
                    Connect another service
                  </button>
                </div>
              </section>
            )}
          </PageFadeIn>
        )}
      </div>

      <ConfirmationDialog
        open={confirmDisconnect !== null}
        title="Disconnect Integration"
        description={`Disconnecting "${confirmDisconnect?.project_name}" will immediately revoke all active ingestion keys for this project.`}
        confirmLabel="Disconnect & Revoke Keys"
        tone="critical"
        onConfirm={() => void handleDisconnectProject()}
        onCancel={() => setConfirmDisconnect(null)}
      />

      <ConfirmationDialog
        open={confirmRotate !== null}
        title="Rotate Ingestion Credential"
        description="Rotating this key immediately revokes the current token and issues a replacement token shown once."
        confirmLabel="Rotate Key"
        tone="primary"
        onConfirm={() => void handleRotateConfirm()}
        onCancel={() => setConfirmRotate(null)}
      />
    </AppShell>
  );
}

"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ChevronDown, ChevronRight, Play, RefreshCw, Square } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SeverityBadge, SimulatedBadge } from "@/components/ui/Badge";
import { PageHeader } from "@/components/ui/PageHeader";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  SignInPrompt,
} from "@/components/ui/StateViews";
import {
  api,
  ApiError,
  LogRecord,
  ScenarioInfo,
  SimulatorStatus,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

const SERVICE_OPTIONS = [
  "api-gateway",
  "user-service",
  "payment-service",
  "database-service",
];

export default function LogsExplorerPage() {
  const { token, user } = useAuth();
  const [logs, setLogs] = useState<LogRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState("");
  const [level, setLevel] = useState("");
  const [serviceFilter, setServiceFilter] = useState("");
  const [projectIdFilter, setProjectIdFilter] = useState("");
  const [simFilter, setSimFilter] = useState<"" | "true" | "false">("");
  const [offset, setOffset] = useState(0);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([]);
  const [selectedScenario, setSelectedScenario] = useState("api_latency_spike");
  const [simStatus, setSimStatus] = useState<SimulatorStatus | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    const q = sp.get("search");
    const pid = sp.get("project_id");
    if (q) setSearch(q);
    if (pid) setProjectIdFilter(pid);
  }, []);

  const loadData = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const isSim = simFilter === "" ? undefined : simFilter === "true";
      const [logRes, scenList, statusRes] = await Promise.all([
        api.listLogs(token, {
          project_id: projectIdFilter || undefined,
          service_name: serviceFilter || undefined,
          level: level || undefined,
          search: search || undefined,
          is_simulated: isSim,
          limit: 25,
          offset,
        }),
        api.listScenarios(token),
        api.getSimulatorStatus(token),
      ]);
      setLogs(logRes.items);
      setTotal(logRes.total);
      setScenarios(scenList);
      setSimStatus(statusRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load logs");
    } finally {
      setLoading(false);
    }
  }, [token, projectIdFilter, serviceFilter, level, search, simFilter, offset]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleEmitTick = async () => {
    if (!token) return;
    setError(null);
    try {
      await api.emitNormalTick(token);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to emit simulator tick");
    }
  };

  const handleTrigger = async () => {
    if (!token) return;
    setError(null);
    try {
      await api.triggerScenario(token, selectedScenario, 30, 1.5);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to trigger scenario");
    }
  };

  const handleStop = async () => {
    if (!token) return;
    setError(null);
    try {
      await api.stopSimulator(token);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to stop simulator");
    }
  };

  return (
    <AppShell>
      <div className="flex flex-col gap-5">
        <PageHeader
          title="Logs Explorer"
          subtitle="Search structured application logs, inspect attributes, and correlate trace IDs."
          actions={
            user && (
              <button
                type="button"
                onClick={loadData}
                className="inline-flex items-center gap-2 px-3.5 py-2 rounded-[10px] bg-surface border border-outline text-xs font-medium text-on-surface hover:bg-surface-secondary"
              >
                <RefreshCw className="w-3.5 h-3.5 text-text-secondary" />
                Refresh
              </button>
            )
          }
        />

        {!user ? (
          <SignInPrompt feature="the Logs Explorer" />
        ) : (
          <>
            {/* Simulator Control Bar */}
            <section className="bg-surface border border-outline rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
              <div className="text-xs">
                <span className="font-semibold text-on-surface">Synthetic Simulator: </span>
                {simStatus?.running ? (
                  <span className="text-on-high-container font-medium">
                    Running <span className="font-mono">{simStatus.active_scenario}</span> (
                    {simStatus.ticks_emitted} ticks)
                  </span>
                ) : (
                  <span className="text-text-secondary">
                    Idle ({simStatus?.ticks_emitted ?? 0} ticks emitted)
                  </span>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Simulator scenario"
                  value={selectedScenario}
                  onChange={(e) => setSelectedScenario(e.target.value)}
                  className="rounded-[10px] border border-outline bg-canvas px-3 py-1.5 text-xs text-on-surface"
                >
                  {scenarios.map((s) => (
                    <option key={s.name} value={s.name}>
                      {s.title}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={handleEmitTick}
                  className="px-3 py-1.5 rounded-[10px] border border-outline bg-surface text-xs font-medium text-on-surface hover:bg-surface-secondary"
                >
                  Emit Normal Tick
                </button>
                <button
                  type="button"
                  onClick={handleTrigger}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[10px] bg-primary text-on-primary text-xs font-medium hover:bg-primary-hover"
                >
                  <Play className="w-3.5 h-3.5" />
                  Trigger Scenario
                </button>
                {simStatus?.running && (
                  <button
                    type="button"
                    onClick={handleStop}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[10px] bg-critical text-on-critical text-xs font-medium"
                  >
                    <Square className="w-3.5 h-3.5" />
                    Stop
                  </button>
                )}
              </div>
            </section>

            {/* Filters */}
            <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <input
                type="search"
                value={search}
                onChange={(e) => {
                  setOffset(0);
                  setSearch(e.target.value);
                }}
                placeholder="Search log message..."
                className="rounded-[10px] border border-outline bg-surface px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
              />
              <select
                aria-label="Filter by level"
                value={level}
                onChange={(e) => {
                  setOffset(0);
                  setLevel(e.target.value);
                }}
                className="rounded-[10px] border border-outline bg-surface px-3 py-2 text-[13px] text-on-surface"
              >
                <option value="">All Severities</option>
                {["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"].map((lvl) => (
                  <option key={lvl} value={lvl}>
                    {lvl}
                  </option>
                ))}
              </select>
              <select
                aria-label="Filter by service"
                value={serviceFilter}
                onChange={(e) => {
                  setOffset(0);
                  setServiceFilter(e.target.value);
                }}
                className="rounded-[10px] border border-outline bg-surface px-3 py-2 text-[13px] text-on-surface"
              >
                <option value="">All Services</option>
                {SERVICE_OPTIONS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
              <select
                aria-label="Filter by telemetry source"
                value={simFilter}
                onChange={(e) => {
                  setOffset(0);
                  setSimFilter(e.target.value as "" | "true" | "false");
                }}
                className="rounded-[10px] border border-outline bg-surface px-3 py-2 text-[13px] text-on-surface"
              >
                <option value="">Real + Simulated</option>
                <option value="true">Simulated Only</option>
                <option value="false">Real Telemetry Only</option>
              </select>
            </section>

            {error && <ErrorState message={error} onRetry={loadData} />}

            {loading ? (
              <LoadingSkeleton rows={6} />
            ) : logs.length === 0 ? (
              <EmptyState
                title="No matching log events"
                description="Adjust your filters or emit a simulator tick above to ingest logs."
              />
            ) : (
              <section className="bg-surface border border-outline rounded-2xl overflow-hidden">
                <div className="divide-y divide-outline-subtle">
                  {logs.map((log) => {
                    const isOpen = expandedId === log.id;
                    return (
                      <div key={log.id} className="text-[13px]">
                        <button
                          type="button"
                          onClick={() => setExpandedId(isOpen ? null : log.id)}
                          className="w-full text-left px-4 py-3 flex flex-wrap items-center gap-3 hover:bg-canvas transition-colors duration-150"
                        >
                          {isOpen ? (
                            <ChevronDown className="w-4 h-4 text-text-muted shrink-0" />
                          ) : (
                            <ChevronRight className="w-4 h-4 text-text-muted shrink-0" />
                          )}
                          <span className="font-mono text-xs text-text-muted tabular-nums">
                            {new Date(log.timestamp).toLocaleTimeString()}
                          </span>
                          <SeverityBadge severity={log.level} />
                          <span className="font-mono text-xs font-medium text-on-surface">
                            {log.service_name}
                          </span>
                          {log.is_simulated && <SimulatedBadge />}
                          <span className="flex-1 truncate text-on-surface">{log.message}</span>
                        </button>
                        {isOpen && (
                          <div className="px-11 pb-3 pt-1 space-y-2 text-xs bg-canvas border-t border-outline-subtle">
                            <div className="flex flex-wrap gap-4 text-text-secondary font-mono">
                              <span>env: {log.environment}</span>
                              <span>source: {log.source}</span>
                              <span>
                                trace_id:{" "}
                                {log.trace_id ? (
                                  <Link
                                    href={`/traces?trace_id=${encodeURIComponent(log.trace_id)}`}
                                    className="text-primary hover:underline"
                                  >
                                    {log.trace_id}
                                  </Link>
                                ) : (
                                  "—"
                                )}
                              </span>
                            </div>
                            <pre className="p-2.5 rounded-[10px] bg-surface border border-outline font-mono text-[11px] overflow-x-auto text-on-surface">
                              {JSON.stringify(log.attributes, null, 2)}
                            </pre>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
                <div className="px-4 py-3 border-t border-outline-subtle flex items-center justify-between text-xs text-text-muted">
                  <span className="tabular-nums">
                    Showing {logs.length} of {total} logs
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={offset === 0}
                      onClick={() => setOffset(Math.max(0, offset - 25))}
                      className="px-3 py-1 rounded-[10px] border border-outline bg-surface disabled:opacity-40"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={offset + 25 >= total}
                      onClick={() => setOffset(offset + 25)}
                      className="px-3 py-1 rounded-[10px] border border-outline bg-surface disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                </div>
              </section>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}

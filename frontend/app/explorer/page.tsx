"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import {
  api,
  ApiError,
  LogRecord,
  MetricPoint,
  ScenarioInfo,
  SimulatorStatus,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

const METRIC_OPTIONS = [
  "http_request_duration_ms",
  "error_rate",
  "cpu_usage_percent",
  "memory_usage_bytes",
  "http_requests_total",
  "database_connection_count",
];

const SERVICE_OPTIONS = [
  "",
  "api-gateway",
  "user-service",
  "payment-service",
  "database-service",
];

export default function ExplorerPage() {
  const { token, user } = useAuth();
  const [tab, setTab] = useState<"logs" | "metrics">("logs");

  // Logs state
  const [logs, setLogs] = useState<LogRecord[]>([]);
  const [logsTotal, setLogsTotal] = useState(0);
  const [search, setSearch] = useState("");
  const [level, setLevel] = useState("");
  const [serviceFilter, setServiceFilter] = useState("");
  const [simFilter, setSimFilter] = useState<"" | "true" | "false">("");
  const [offset, setOffset] = useState(0);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  // Metrics state
  const [metrics, setMetrics] = useState<MetricPoint[]>([]);
  const [metricName, setMetricName] = useState("http_request_duration_ms");

  // Simulator state
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([]);
  const [selectedScenario, setSelectedScenario] = useState("api_latency_spike");
  const [simStatus, setSimStatus] = useState<SimulatorStatus | null>(null);

  // Shared UI states
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const isSim = simFilter === "" ? undefined : simFilter === "true";
      const [logRes, metricRes, scenList, statusRes] = await Promise.all([
        api.listLogs(token, {
          service_name: serviceFilter || undefined,
          level: level || undefined,
          search: search || undefined,
          is_simulated: isSim,
          limit: 25,
          offset,
        }),
        api.listMetrics(token, {
          service_name: serviceFilter || undefined,
          metric_name: metricName,
          is_simulated: isSim,
          limit: 100,
        }),
        api.listScenarios(token),
        api.getSimulatorStatus(token),
      ]);
      setLogs(logRes.items);
      setLogsTotal(logRes.total);
      setMetrics(metricRes.items);
      setScenarios(scenList);
      setSimStatus(statusRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load telemetry");
    } finally {
      setLoading(false);
    }
  }, [token, serviceFilter, level, search, simFilter, offset, metricName]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const chartData = useMemo(
    () =>
      [...metrics]
        .reverse()
        .map((m) => ({
          time: new Date(m.timestamp).toLocaleTimeString(),
          value: m.value,
          service: m.service_name,
        })),
    [metrics]
  );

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
      <div className="max-w-6xl mx-auto space-y-5">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Logs & Metrics Explorer</h1>
            <p className="text-sm text-[var(--text-muted)]">
              Query ingested telemetry and control synthetic failure scenarios
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setTab("logs")}
              className={`px-3 py-1.5 rounded-md text-sm font-medium ${
                tab === "logs"
                  ? "bg-blue-600 text-white"
                  : "border border-[var(--border-subtle)]"
              }`}
            >
              Logs Explorer ({logsTotal})
            </button>
            <button
              type="button"
              onClick={() => setTab("metrics")}
              className={`px-3 py-1.5 rounded-md text-sm font-medium ${
                tab === "metrics"
                  ? "bg-blue-600 text-white"
                  : "border border-[var(--border-subtle)]"
              }`}
            >
              Metrics Explorer ({metrics.length})
            </button>
          </div>
        </header>

        {!user ? (
          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-sm">
            Please{" "}
            <Link href="/login" className="text-blue-600 hover:underline">
              sign in
            </Link>{" "}
            to query telemetry.
          </div>
        ) : (
          <>
            {/* Simulator Control Bar */}
            <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 flex flex-wrap items-center justify-between gap-3">
              <div className="text-sm">
                <span className="font-medium">Simulator: </span>
                {simStatus?.running ? (
                  <span className="text-amber-600 font-medium">
                    Running {simStatus.active_scenario} ({simStatus.ticks_emitted} ticks)
                  </span>
                ) : (
                  <span className="text-[var(--text-muted)]">
                    Idle ({simStatus?.ticks_emitted ?? 0} ticks emitted)
                  </span>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={selectedScenario}
                  onChange={(e) => setSelectedScenario(e.target.value)}
                  className="rounded-md border border-[var(--border-subtle)] bg-transparent px-2.5 py-1.5 text-sm"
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
                  className="px-3 py-1.5 rounded-md border border-[var(--border-subtle)] text-sm hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  Emit Normal Tick
                </button>
                <button
                  type="button"
                  onClick={handleTrigger}
                  className="px-3 py-1.5 rounded-md bg-amber-600 text-white text-sm font-medium hover:bg-amber-700"
                >
                  Trigger Scenario
                </button>
                {simStatus?.running && (
                  <button
                    type="button"
                    onClick={handleStop}
                    className="px-3 py-1.5 rounded-md bg-red-600 text-white text-sm font-medium hover:bg-red-700"
                  >
                    Stop
                  </button>
                )}
              </div>
            </section>

            {/* Shared Filters */}
            <section className="grid grid-cols-1 sm:grid-cols-4 gap-3">
              <select
                value={serviceFilter}
                onChange={(e) => {
                  setOffset(0);
                  setServiceFilter(e.target.value);
                }}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-sm"
              >
                <option value="">All Services</option>
                {SERVICE_OPTIONS.filter(Boolean).map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>

              <select
                value={simFilter}
                onChange={(e) => {
                  setOffset(0);
                  setSimFilter(e.target.value as "" | "true" | "false");
                }}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-sm"
              >
                <option value="">All Sources (Real + Simulated)</option>
                <option value="true">Simulated Only</option>
                <option value="false">Real Telemetry Only</option>
              </select>

              {tab === "logs" ? (
                <>
                  <select
                    value={level}
                    onChange={(e) => {
                      setOffset(0);
                      setLevel(e.target.value);
                    }}
                    className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-sm"
                  >
                    <option value="">All Levels</option>
                    {["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"].map((lvl) => (
                      <option key={lvl} value={lvl}>
                        {lvl}
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    value={search}
                    onChange={(e) => {
                      setOffset(0);
                      setSearch(e.target.value);
                    }}
                    placeholder="Search log message..."
                    className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-sm"
                  />
                </>
              ) : (
                <select
                  value={metricName}
                  onChange={(e) => setMetricName(e.target.value)}
                  className="sm:col-span-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-sm"
                >
                  {METRIC_OPTIONS.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              )}
            </section>

            {error && (
              <div className="rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700 flex items-center justify-between">
                <span>{error}</span>
                <button type="button" onClick={loadData} className="underline font-medium">
                  Retry
                </button>
              </div>
            )}

            {loading ? (
              <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-center text-sm text-[var(--text-muted)]">
                Loading telemetry...
              </div>
            ) : tab === "logs" ? (
              <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
                {logs.length === 0 ? (
                  <p className="p-6 text-sm text-[var(--text-muted)]">
                    No logs match the current filters. Emit a simulator tick or ingest logs via API.
                  </p>
                ) : (
                  <div className="divide-y divide-[var(--border-subtle)]">
                    {logs.map((log) => (
                      <div key={log.id} className="p-3 text-sm">
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedId(expandedId === log.id ? null : log.id)
                          }
                          className="w-full text-left flex flex-wrap items-center gap-3"
                        >
                          <span className="font-mono text-xs text-[var(--text-muted)]">
                            {new Date(log.timestamp).toLocaleTimeString()}
                          </span>
                          <span className="font-semibold text-xs px-2 py-0.5 rounded bg-slate-200 dark:bg-slate-800">
                            {log.level}
                          </span>
                          <span className="font-medium">{log.service_name}</span>
                          {log.is_simulated && (
                            <span className="text-[10px] uppercase px-1.5 py-0.5 rounded bg-amber-100 text-amber-800">
                              Simulated
                            </span>
                          )}
                          <span className="flex-1 truncate">{log.message}</span>
                        </button>
                        {expandedId === log.id && (
                          <div className="mt-2 p-3 rounded bg-slate-50 dark:bg-slate-900 font-mono text-xs space-y-1">
                            <div>Environment: {log.environment}</div>
                            <div>Trace ID: {log.trace_id ?? "—"}</div>
                            <div>Span ID: {log.span_id ?? "—"}</div>
                            <div>Attributes: {JSON.stringify(log.attributes)}</div>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
                <div className="flex items-center justify-between px-4 py-3 border-t border-[var(--border-subtle)] text-xs text-[var(--text-muted)]">
                  <span>
                    Showing {logs.length} of {logsTotal} logs
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={offset === 0}
                      onClick={() => setOffset(Math.max(0, offset - 25))}
                      className="px-2.5 py-1 rounded border border-[var(--border-subtle)] disabled:opacity-40"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={offset + 25 >= logsTotal}
                      onClick={() => setOffset(offset + 25)}
                      className="px-2.5 py-1 rounded border border-[var(--border-subtle)] disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                </div>
              </section>
            ) : (
              <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                <h2 className="text-base font-semibold mb-4">
                  {metricName} {serviceFilter ? `(${serviceFilter})` : "(all services)"}
                </h2>
                {chartData.length === 0 ? (
                  <p className="text-sm text-[var(--text-muted)]">
                    No metric points recorded yet for {metricName}.
                  </p>
                ) : (
                  <div className="h-72 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={chartData}>
                        <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                        <XAxis dataKey="time" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Line
                          type="monotone"
                          dataKey="value"
                          stroke="#2563eb"
                          strokeWidth={2}
                          dot={false}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </section>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}

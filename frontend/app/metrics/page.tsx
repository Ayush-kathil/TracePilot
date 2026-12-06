"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { RefreshCw } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { MetricCard } from "@/components/ui/MetricCard";
import { PageHeader } from "@/components/ui/PageHeader";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  SignInPrompt,
} from "@/components/ui/StateViews";
import { api, ApiError, MetricPoint } from "@/lib/api";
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

export default function MetricsExplorerPage() {
  const { token, user } = useAuth();
  const [metricName, setMetricName] = useState("http_request_duration_ms");
  const [serviceName, setServiceName] = useState("");
  const [projectIdFilter, setProjectIdFilter] = useState("");
  const [simFilter, setSimFilter] = useState<"" | "true" | "false">("");
  const [points, setPoints] = useState<MetricPoint[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const pid = new URLSearchParams(window.location.search).get("project_id");
    if (pid) setProjectIdFilter(pid);
  }, []);

  const loadMetrics = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const isSim = simFilter === "" ? undefined : simFilter === "true";
      const res = await api.listMetrics(token, {
        project_id: projectIdFilter || undefined,
        metric_name: metricName,
        service_name: serviceName || undefined,
        is_simulated: isSim,
        limit: 120,
      });
      setPoints(res.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load metrics");
    } finally {
      setLoading(false);
    }
  }, [token, projectIdFilter, metricName, serviceName, simFilter]);

  useEffect(() => {
    loadMetrics();
  }, [loadMetrics]);

  const stats = useMemo(() => {
    if (points.length === 0) return null;
    const vals = points.map((p) => p.value);
    const sum = vals.reduce((a, b) => a + b, 0);
    return {
      latest: vals[0],
      mean: Math.round((sum / vals.length) * 100) / 100,
      min: Math.min(...vals),
      max: Math.max(...vals),
      unit: points[0].unit,
    };
  }, [points]);

  const chartData = useMemo(
    () =>
      [...points].reverse().map((p) => ({
        time: new Date(p.timestamp).toLocaleTimeString(),
        value: p.value,
        service: p.service_name,
      })),
    [points]
  );

  return (
    <AppShell>
      <div className="flex flex-col gap-5">
        <PageHeader
          title="Metrics Explorer"
          subtitle="Inspect time-series telemetry observations across monitored services."
          actions={
            user && (
              <button
                type="button"
                onClick={loadMetrics}
                className="inline-flex items-center gap-2 px-3.5 py-2 rounded-[10px] bg-surface border border-outline text-xs font-medium text-on-surface hover:bg-surface-secondary"
              >
                <RefreshCw className="w-3.5 h-3.5 text-text-secondary" />
                Refresh
              </button>
            )
          }
        />

        {!user ? (
          <SignInPrompt feature="the Metrics Explorer" />
        ) : (
          <>
            <section className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <select
                aria-label="Metric name"
                value={metricName}
                onChange={(e) => setMetricName(e.target.value)}
                className="rounded-[10px] border border-outline bg-surface px-3 py-2 text-[13px] text-on-surface font-mono"
              >
                {METRIC_OPTIONS.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>

              <select
                aria-label="Service filter"
                value={serviceName}
                onChange={(e) => setServiceName(e.target.value)}
                className="rounded-[10px] border border-outline bg-surface px-3 py-2 text-[13px] text-on-surface"
              >
                <option value="">All Services</option>
                {SERVICE_OPTIONS.filter(Boolean).map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>

              <select
                aria-label="Source filter"
                value={simFilter}
                onChange={(e) => setSimFilter(e.target.value as "" | "true" | "false")}
                className="rounded-[10px] border border-outline bg-surface px-3 py-2 text-[13px] text-on-surface"
              >
                <option value="">Real + Simulated</option>
                <option value="true">Simulated Only</option>
                <option value="false">Real Telemetry Only</option>
              </select>
            </section>

            {error && <ErrorState message={error} onRetry={loadMetrics} />}

            {stats && (
              <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                <MetricCard label="Latest" value={stats.latest} subtitle={stats.unit} />
                <MetricCard label="Window Mean" value={stats.mean} subtitle={`${points.length} samples`} />
                <MetricCard label="Minimum" value={stats.min} subtitle={stats.unit} />
                <MetricCard label="Maximum" value={stats.max} subtitle={stats.unit} />
              </section>
            )}

            {loading ? (
              <LoadingSkeleton rows={6} />
            ) : chartData.length === 0 ? (
              <EmptyState
                title="No metric observations found"
                description="Ingest metrics or emit a simulator tick in Logs Explorer to populate charts."
              />
            ) : (
              <section className="bg-surface border border-outline rounded-2xl p-5">
                <h2 className="text-[15px] font-semibold text-on-surface mb-4 font-mono">
                  {metricName} {serviceName ? `· ${serviceName}` : "· all services"}
                </h2>
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#EDF0F4" />
                      <XAxis dataKey="time" tick={{ fontSize: 11, fill: "#687386" }} />
                      <YAxis tick={{ fontSize: 11, fill: "#687386" }} />
                      <Tooltip />
                      <Area
                        type="monotone"
                        dataKey="value"
                        stroke="#4257D6"
                        fill="#EEF0FF"
                        strokeWidth={2}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </section>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}

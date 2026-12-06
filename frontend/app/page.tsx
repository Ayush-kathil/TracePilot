"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Activity, AlertTriangle, BellRing, RefreshCw, Server } from "lucide-react";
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
import { SeverityBadge, SimulatedBadge, StatusBadge } from "@/components/ui/Badge";
import { MetricCard } from "@/components/ui/MetricCard";
import { PageHeader } from "@/components/ui/PageHeader";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  SignInPrompt,
} from "@/components/ui/StateViews";
import {
  AnomalyItem,
  api,
  ApiError,
  HealthStatus,
  IncidentOverviewStats,
  IncidentSummary,
  MetricPoint,
  ServiceItem,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

type TrendTab = "requests" | "errors" | "latency";

const TREND_CONFIG: Record<
  TrendTab,
  { label: string; metricName: string; stroke: string; fill: string; unit: string }
> = {
  requests: {
    label: "Request Volume",
    metricName: "http_requests_total",
    stroke: "#4257D6",
    fill: "#EEF0FF",
    unit: "req/s",
  },
  errors: {
    label: "Error Rate",
    metricName: "error_rate",
    stroke: "#DC3545",
    fill: "#FFF0F1",
    unit: "ratio",
  },
  latency: {
    label: "P95 Latency",
    metricName: "http_request_duration_ms",
    stroke: "#E66A32",
    fill: "#FFF3EB",
    unit: "ms",
  },
};

export default function SystemOverviewPage() {
  const { token, user, loading: authLoading } = useAuth();
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [overview, setOverview] = useState<IncidentOverviewStats | null>(null);
  const [services, setServices] = useState<ServiceItem[]>([]);
  const [incidents, setIncidents] = useState<IncidentSummary[]>([]);
  const [anomalies, setAnomalies] = useState<AnomalyItem[]>([]);
  const [trendPoints, setTrendPoints] = useState<MetricPoint[]>([]);

  const [trendTab, setTrendTab] = useState<TrendTab>("requests");
  const [envFilter, setEnvFilter] = useState<string>("all");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    setError(null);
    try {
      const h = await api.health();
      setHealth(h);
    } catch {
      setHealth(null);
    }

    if (!token) return;
    setLoading(true);
    try {
      const isSim = envFilter === "simulator" ? true : envFilter === "production" ? false : undefined;
      const [ov, svcRes, incRes, anomRes, metricRes] = await Promise.all([
        api.getIncidentOverview(token),
        api.listServices(token),
        api.listIncidents(token, { is_simulated: isSim, limit: 5 }),
        api.listDetections(token, { limit: 6 }),
        api.listMetrics(token, {
          metric_name: TREND_CONFIG[trendTab].metricName,
          is_simulated: isSim,
          limit: 60,
        }),
      ]);
      setOverview(ov);
      setServices(
        envFilter === "all"
          ? svcRes.items
          : svcRes.items.filter((s) => s.environment === envFilter)
      );
      setIncidents(incRes.items);
      setAnomalies(anomRes.items);
      setTrendPoints(metricRes.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load system overview");
    } finally {
      setLoading(false);
    }
  }, [token, envFilter, trendTab]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const chartData = useMemo(
    () =>
      [...trendPoints].reverse().map((m) => ({
        time: new Date(m.timestamp).toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        }),
        value: m.value,
      })),
    [trendPoints]
  );

  const healthyServicesCount = services.filter((s) => s.health_status === "healthy").length;
  const degradedServicesCount = services.length - healthyServicesCount;
  const activeTrend = TREND_CONFIG[trendTab];

  return (
    <AppShell>
      <div className="flex flex-col gap-6">
        <PageHeader
          title="System Overview"
          subtitle={
            health
              ? `API ${health.status.toUpperCase()} · DB ${health.database.toUpperCase()} · ${health.environment}`
              : "Monitor service health, anomalies, and production incident activity."
          }
          actions={
            <>
              <select
                aria-label="Filter environment"
                value={envFilter}
                onChange={(e) => setEnvFilter(e.target.value)}
                className="py-2 pl-3 pr-8 rounded-[10px] bg-surface border border-outline text-xs font-medium text-on-surface focus:border-primary focus:outline-none"
              >
                <option value="all">All Environments</option>
                <option value="production">Production</option>
                <option value="simulator">Simulator</option>
              </select>
              <button
                type="button"
                onClick={loadDashboard}
                disabled={loading}
                className="inline-flex items-center gap-2 px-3.5 py-2 rounded-[10px] bg-surface border border-outline text-xs font-medium text-on-surface hover:bg-surface-secondary disabled:opacity-50 transition-colors duration-150"
              >
                <RefreshCw className={`w-3.5 h-3.5 text-text-secondary ${loading ? "animate-spin" : ""}`} />
                Refresh
              </button>
            </>
          }
        />

        {authLoading ? (
          <LoadingSkeleton rows={4} />
        ) : !user ? (
          <SignInPrompt feature="the System Overview" />
        ) : (
          <>
            {error && <ErrorState message={error} onRetry={loadDashboard} />}

            {/* 4 Primary KPI Cards */}
            <section
              aria-label="Key operational metrics"
              className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 items-stretch"
            >
              <MetricCard
                label="Active Incidents"
                value={overview ? overview.total_active : "—"}
                badgeText={overview ? `${overview.critical_active} critical` : undefined}
                badgeTone={overview && overview.critical_active > 0 ? "critical" : "healthy"}
                subtitle={
                  overview
                    ? `${overview.high_active} high · ${overview.acknowledged_count} acknowledged`
                    : "Loading incident counts"
                }
                icon={<AlertTriangle className="w-4 h-4 text-critical" />}
              />
              <MetricCard
                label="Critical Alerts"
                value={overview ? overview.critical_active : "—"}
                badgeText={
                  overview ? (overview.critical_active > 0 ? "P1 active" : "Clear") : undefined
                }
                badgeTone={overview && overview.critical_active > 0 ? "high" : "healthy"}
                subtitle="Live critical-severity incidents"
                icon={<BellRing className="w-4 h-4 text-high" />}
              />
              <MetricCard
                label="Services Monitored"
                value={services.length}
                badgeText={`${healthyServicesCount} healthy`}
                badgeTone={degradedServicesCount > 0 ? "medium" : "healthy"}
                subtitle={`${degradedServicesCount} degraded or non-healthy`}
                icon={<Server className="w-4 h-4 text-healthy" />}
              />
              <MetricCard
                label="Anomalies Detected"
                value={overview ? overview.recent_anomalies_count : "—"}
                badgeText="24h window"
                badgeTone="low"
                subtitle={`${overview ? overview.resolved_count : 0} resolved incidents`}
                icon={<Activity className="w-4 h-4 text-primary" />}
              />
            </section>

            {/* Performance Trends Time-Series */}
            <section
              aria-label="Performance Trends"
              className="bg-surface border border-outline rounded-2xl p-5 flex flex-col gap-4 shadow-[0_1px_2px_rgba(23,32,51,0.04)]"
            >
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <h2 className="text-xl font-semibold text-on-surface">Performance Trends</h2>
                  <p className="text-[13px] text-text-secondary">
                    Real-time telemetry from <span className="font-mono">{activeTrend.metricName}</span> ({activeTrend.unit})
                  </p>
                </div>
                <div
                  className="inline-flex items-center p-1 rounded-[10px] bg-surface-secondary border border-outline-subtle self-start"
                  role="tablist"
                  aria-label="Trend metrics"
                >
                  {(["requests", "errors", "latency"] as TrendTab[]).map((key) => {
                    const selected = trendTab === key;
                    return (
                      <button
                        key={key}
                        type="button"
                        role="tab"
                        aria-selected={selected}
                        onClick={() => setTrendTab(key)}
                        className={`px-3 py-1 rounded-[6px] text-xs font-medium transition-colors duration-150 ${
                          selected
                            ? "bg-surface text-on-surface shadow-xs"
                            : "text-text-secondary hover:text-on-surface"
                        }`}
                      >
                        {TREND_CONFIG[key].label}
                      </button>
                    );
                  })}
                </div>
              </div>

              {chartData.length === 0 ? (
                <EmptyState
                  title="No metric observations yet"
                  description="Ingest metrics or emit a simulator tick in Logs Explorer to populate live trends."
                  action={
                    <Link
                      href="/explorer"
                      className="inline-flex items-center px-3.5 py-2 rounded-[10px] bg-primary text-on-primary text-xs font-medium hover:bg-primary-hover"
                    >
                      Open Telemetry Explorer
                    </Link>
                  }
                />
              ) : (
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#EDF0F4" />
                      <XAxis dataKey="time" tick={{ fontSize: 11, fill: "#687386" }} />
                      <YAxis tick={{ fontSize: 11, fill: "#687386" }} />
                      <Tooltip />
                      <Area
                        type="monotone"
                        dataKey="value"
                        stroke={activeTrend.stroke}
                        fill={activeTrend.fill}
                        strokeWidth={2}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              )}
            </section>

            {/* Service Health + Incident Activity */}
            <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-stretch">
              <section
                aria-label="Service Health"
                className="xl:col-span-7 bg-surface border border-outline rounded-2xl flex flex-col overflow-hidden h-full shadow-[0_1px_2px_rgba(23,32,51,0.04)]"
              >
                <header className="px-5 py-4 border-b border-outline-subtle flex items-center justify-between gap-3">
                  <div>
                    <h2 className="text-xl font-semibold text-on-surface">Service Health</h2>
                    <p className="text-[13px] text-text-secondary">
                      Registered services from catalog and telemetry auto-discovery.
                    </p>
                  </div>
                  <Link
                    href="/services"
                    className="text-xs font-medium text-primary hover:text-primary-hover"
                  >
                    View all {services.length}
                  </Link>
                </header>

                {services.length === 0 ? (
                  <div className="p-6 text-[13px] text-text-secondary">
                    No services registered yet.
                  </div>
                ) : (
                  <div className="overflow-x-auto flex-1">
                    <table className="w-full min-w-[520px] text-left border-collapse">
                      <thead>
                        <tr className="bg-surface-secondary border-b border-outline">
                          <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                            Service
                          </th>
                          <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                            Status
                          </th>
                          <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                            Environment
                          </th>
                          <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                            Tier
                          </th>
                          <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                            Owner
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-outline-subtle">
                        {services.slice(0, 6).map((svc) => (
                          <tr
                            key={svc.id}
                            className="hover:bg-canvas transition-colors duration-150"
                          >
                            <td className="px-4 py-3 text-[13px] font-medium text-on-surface">
                              {svc.name}
                            </td>
                            <td className="px-4 py-3">
                              <StatusBadge status={svc.health_status} />
                            </td>
                            <td className="px-4 py-3 font-mono text-xs text-text-secondary">
                              {svc.environment}
                            </td>
                            <td className="px-4 py-3 font-mono text-xs text-text-secondary">
                              {svc.tier}
                            </td>
                            <td className="px-4 py-3 text-[13px] text-text-secondary">
                              {svc.owner_team}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>

              <section
                aria-label="Incident Activity"
                className="xl:col-span-5 bg-surface border border-outline rounded-2xl flex flex-col h-full shadow-[0_1px_2px_rgba(23,32,51,0.04)]"
              >
                <header className="px-5 py-4 border-b border-outline-subtle flex items-center justify-between gap-3">
                  <div>
                    <h2 className="text-xl font-semibold text-on-surface">Incident Activity</h2>
                    <p className="text-[13px] text-text-secondary">
                      Active and recently updated incidents.
                    </p>
                  </div>
                  <Link
                    href="/incidents"
                    className="text-xs font-medium text-primary hover:text-primary-hover"
                  >
                    All incidents
                  </Link>
                </header>

                {incidents.length === 0 ? (
                  <div className="p-6 text-[13px] text-text-secondary">
                    No incidents recorded yet.
                  </div>
                ) : (
                  <div className="divide-y divide-outline-subtle flex-1">
                    {incidents.map((inc) => (
                      <Link
                        key={inc.id}
                        href={`/incidents/${inc.id}`}
                        className="p-4 flex flex-col gap-2 hover:bg-canvas transition-colors duration-150"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <h3 className="text-[14px] font-semibold text-on-surface truncate">
                              {inc.title}
                            </h3>
                            <span className="font-mono text-xs text-text-muted">
                              {inc.service_name} · {inc.signal_name}
                            </span>
                          </div>
                          <SeverityBadge severity={inc.severity} />
                        </div>
                        <div className="flex items-center justify-between gap-2 text-xs text-text-secondary">
                          <span className="font-mono tabular-nums">
                            {new Date(inc.last_detected_at).toLocaleTimeString()}
                          </span>
                          <div className="flex items-center gap-1.5">
                            {inc.is_simulated && <SimulatedBadge />}
                            <StatusBadge status={inc.status} />
                          </div>
                        </div>
                      </Link>
                    ))}
                  </div>
                )}
              </section>
            </div>

            {/* Recent Activity Timeline */}
            <section
              aria-label="Recent Activity"
              className="bg-surface border border-outline rounded-2xl p-5 flex flex-col gap-4 shadow-[0_1px_2px_rgba(23,32,51,0.04)]"
            >
              <header className="flex items-center justify-between gap-2">
                <h2 className="text-xl font-semibold text-on-surface">Recent Anomaly Signals</h2>
                <Link
                  href="/anomalies"
                  className="text-xs font-medium text-primary hover:text-primary-hover"
                >
                  Inspect all detections
                </Link>
              </header>

              {anomalies.length === 0 ? (
                <p className="text-[13px] text-text-secondary">
                  No anomalies detected in the recent window.
                </p>
              ) : (
                <ol className="flex flex-col divide-y divide-outline-subtle">
                  {anomalies.map((a) => (
                    <li
                      key={a.id}
                      className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <SeverityBadge severity={a.severity} />
                        <span className="text-[13px] text-on-surface truncate">
                          <span className="font-mono">{a.service_name}</span> ·{" "}
                          <span className="font-mono">{a.metric_name}</span> observed{" "}
                          <span className="font-mono font-medium tabular-nums">
                            {a.observed_value}
                          </span>{" "}
                          (expected {a.expected_value}) via {a.detector_type}
                        </span>
                      </div>
                      <span className="font-mono text-xs text-text-muted tabular-nums shrink-0">
                        {new Date(a.detected_at).toLocaleTimeString()}
                      </span>
                    </li>
                  ))}
                </ol>
              )}
            </section>
          </>
        )}
      </div>
    </AppShell>
  );
}

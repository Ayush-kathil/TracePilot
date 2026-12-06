"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Play } from "lucide-react";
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
  api,
  ApiError,
  IncidentOverviewStats,
  IncidentSummary,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function IncidentsPage() {
  const { token, user } = useAuth();
  const [overview, setOverview] = useState<IncidentOverviewStats | null>(null);
  const [incidents, setIncidents] = useState<IncidentSummary[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [serviceFilter, setServiceFilter] = useState("");
  const [search, setSearch] = useState("");

  const [loading, setLoading] = useState(false);
  const [runningDetection, setRunningDetection] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const [ov, incRes] = await Promise.all([
        api.getIncidentOverview(token),
        api.listIncidents(token, {
          status: statusFilter || undefined,
          severity: severityFilter || undefined,
          service_name: serviceFilter || undefined,
          search: search || undefined,
          limit: 50,
        }),
      ]);
      setOverview(ov);
      setIncidents(incRes.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load incidents");
    } finally {
      setLoading(false);
    }
  }, [token, statusFilter, severityFilter, serviceFilter, search]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleRunDetection = async () => {
    if (!token) return;
    setRunningDetection(true);
    setError(null);
    try {
      await api.runDetection(token, true);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Detection run failed");
    } finally {
      setRunningDetection(false);
    }
  };

  return (
    <AppShell>
      <div className="flex flex-col gap-5">
        <PageHeader
          title="Incidents"
          subtitle="Track active incidents, correlated anomalies, and lifecycle state transitions."
          actions={
            user && (
              <button
                type="button"
                onClick={handleRunDetection}
                disabled={runningDetection}
                className="inline-flex items-center gap-2 px-3.5 py-2 rounded-[10px] bg-primary text-on-primary text-xs font-medium hover:bg-primary-hover disabled:opacity-50"
              >
                <Play className="w-3.5 h-3.5" />
                {runningDetection ? "Running Detection..." : "Run Detection Now"}
              </button>
            )
          }
        />

        {!user ? (
          <SignInPrompt feature="Incident Management" />
        ) : (
          <>
            {overview && (
              <section className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
                <MetricCard label="Total Active" value={overview.total_active} />
                <MetricCard
                  label="Critical"
                  value={overview.critical_active}
                  badgeTone={overview.critical_active > 0 ? "critical" : "healthy"}
                />
                <MetricCard label="High" value={overview.high_active} />
                <MetricCard label="Acknowledged" value={overview.acknowledged_count} />
                <MetricCard label="Resolved" value={overview.resolved_count} />
                <MetricCard label="Anomalies (24h)" value={overview.recent_anomalies_count} />
              </section>
            )}

            <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search incident title..."
                className="rounded-[10px] border border-outline bg-surface px-3 py-2 text-[13px] text-on-surface"
              />
              <select
                aria-label="Filter status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-[10px] border border-outline bg-surface px-3 py-2 text-[13px] text-on-surface"
              >
                <option value="">All Statuses</option>
                {["OPEN", "ACKNOWLEDGED", "INVESTIGATING", "RESOLVED", "CLOSED"].map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
              <select
                aria-label="Filter severity"
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
                className="rounded-[10px] border border-outline bg-surface px-3 py-2 text-[13px] text-on-surface"
              >
                <option value="">All Severities</option>
                {["CRITICAL", "HIGH", "MEDIUM", "LOW"].map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
              <input
                type="text"
                value={serviceFilter}
                onChange={(e) => setServiceFilter(e.target.value)}
                placeholder="Filter by service..."
                className="rounded-[10px] border border-outline bg-surface px-3 py-2 text-[13px] text-on-surface"
              />
            </section>

            {error && <ErrorState message={error} onRetry={loadData} />}

            {loading ? (
              <LoadingSkeleton rows={6} />
            ) : incidents.length === 0 ? (
              <EmptyState
                title="No incidents found"
                description="Trigger a failure scenario in Logs Explorer and click Run Detection Now."
              />
            ) : (
              <section className="bg-surface border border-outline rounded-2xl overflow-x-auto">
                <table className="w-full min-w-[760px] text-left border-collapse">
                  <thead>
                    <tr className="bg-surface-secondary border-b border-outline">
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">Title</th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">Service</th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">Severity</th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">Status</th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary text-right">
                        Anomalies
                      </th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">Assignee</th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary text-right">
                        Last Updated
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-outline-subtle">
                    {incidents.map((inc) => (
                      <tr key={inc.id} className="hover:bg-canvas transition-colors duration-150">
                        <td className="px-4 py-3 text-[13px] font-medium text-on-surface">
                          <Link
                            href={`/incidents/${inc.id}`}
                            className="text-primary hover:underline mr-2"
                          >
                            {inc.title}
                          </Link>
                          {inc.is_simulated && <SimulatedBadge />}
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-text-secondary">
                          {inc.service_name}
                        </td>
                        <td className="px-4 py-3">
                          <SeverityBadge severity={inc.severity} />
                        </td>
                        <td className="px-4 py-3">
                          <StatusBadge status={inc.status} />
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-xs tabular-nums">
                          {inc.anomaly_count}
                        </td>
                        <td className="px-4 py-3 text-xs text-text-secondary">
                          {inc.assigned_to_email ?? "Unassigned"}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-xs text-text-muted tabular-nums">
                          {new Date(inc.updated_at).toLocaleString()}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}

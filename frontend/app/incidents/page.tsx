"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import {
  AnomalyItem,
  api,
  ApiError,
  IncidentOverviewStats,
  IncidentSummary,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function IncidentsPage() {
  const { token, user } = useAuth();
  const [tab, setTab] = useState<"incidents" | "detections">("incidents");
  const [overview, setOverview] = useState<IncidentOverviewStats | null>(null);
  const [incidents, setIncidents] = useState<IncidentSummary[]>([]);
  const [detections, setDetections] = useState<AnomalyItem[]>([]);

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
      const [ov, incRes, detRes] = await Promise.all([
        api.getIncidentOverview(token),
        api.listIncidents(token, {
          status: statusFilter || undefined,
          severity: severityFilter || undefined,
          service_name: serviceFilter || undefined,
          search: search || undefined,
          limit: 50,
        }),
        api.listDetections(token, {
          service_name: serviceFilter || undefined,
          severity: severityFilter || undefined,
          limit: 50,
        }),
      ]);
      setOverview(ov);
      setIncidents(incRes.items);
      setDetections(detRes.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load incident data");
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
      <div className="max-w-6xl mx-auto space-y-5">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Incident Management</h1>
            <p className="text-sm text-[var(--text-muted)]">
              Correlated anomalies, active incident lifecycle, and detection runs
            </p>
          </div>
          {user && (
            <button
              type="button"
              onClick={handleRunDetection}
              disabled={runningDetection}
              className="px-3.5 py-2 rounded-md bg-blue-600 text-white text-sm font-medium hover:bg-blue-700 disabled:opacity-50"
            >
              {runningDetection ? "Running Detection..." : "Run Detection Now"}
            </button>
          )}
        </header>

        {!user ? (
          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-sm">
            Please{" "}
            <Link href="/login" className="text-blue-600 hover:underline">
              sign in
            </Link>{" "}
            to manage incidents and view detections.
          </div>
        ) : (
          <>
            {overview && (
              <section className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
                {[
                  { label: "Total Active", value: overview.total_active },
                  { label: "Critical", value: overview.critical_active },
                  { label: "High", value: overview.high_active },
                  { label: "Acknowledged", value: overview.acknowledged_count },
                  { label: "Resolved", value: overview.resolved_count },
                  { label: "Anomalies (24h)", value: overview.recent_anomalies_count },
                ].map((card) => (
                  <div
                    key={card.label}
                    className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3"
                  >
                    <p className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
                      {card.label}
                    </p>
                    <p className="mt-1 text-xl font-semibold">{card.value}</p>
                  </div>
                ))}
              </section>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setTab("incidents")}
                  className={`px-3 py-1.5 rounded-md text-sm font-medium ${
                    tab === "incidents"
                      ? "bg-blue-600 text-white"
                      : "border border-[var(--border-subtle)]"
                  }`}
                >
                  Incidents ({incidents.length})
                </button>
                <button
                  type="button"
                  onClick={() => setTab("detections")}
                  className={`px-3 py-1.5 rounded-md text-sm font-medium ${
                    tab === "detections"
                      ? "bg-blue-600 text-white"
                      : "border border-[var(--border-subtle)]"
                  }`}
                >
                  Detections ({detections.length})
                </button>
              </div>

              <div className="flex flex-wrap gap-2">
                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-sm"
                >
                  <option value="">All Statuses</option>
                  {["OPEN", "ACKNOWLEDGED", "INVESTIGATING", "RESOLVED", "CLOSED"].map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
                <select
                  value={severityFilter}
                  onChange={(e) => setSeverityFilter(e.target.value)}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-sm"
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
                  placeholder="Service..."
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-sm w-36"
                />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search title..."
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-sm w-44"
                />
              </div>
            </div>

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
                Loading...
              </div>
            ) : tab === "incidents" ? (
              <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-x-auto">
                {incidents.length === 0 ? (
                  <p className="p-6 text-sm text-[var(--text-muted)]">
                    No incidents found. Trigger a simulator scenario and click &ldquo;Run Detection Now&rdquo;.
                  </p>
                ) : (
                  <table className="w-full text-sm text-left">
                    <thead className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                      <tr>
                        <th className="py-2.5 px-3">Title</th>
                        <th className="py-2.5 px-3">Service</th>
                        <th className="py-2.5 px-3">Severity</th>
                        <th className="py-2.5 px-3">Status</th>
                        <th className="py-2.5 px-3">Anomalies</th>
                        <th className="py-2.5 px-3">Assignee</th>
                        <th className="py-2.5 px-3">Last Updated</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-subtle)]">
                      {incidents.map((inc) => (
                        <tr key={inc.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                          <td className="py-2.5 px-3 font-medium">
                            <Link
                              href={`/incidents/${inc.id}`}
                              className="text-blue-600 hover:underline"
                            >
                              {inc.title}
                            </Link>
                            {inc.is_simulated && (
                              <span className="ml-2 text-[10px] uppercase px-1.5 py-0.5 rounded bg-amber-100 text-amber-800">
                                Sim
                              </span>
                            )}
                          </td>
                          <td className="py-2.5 px-3">{inc.service_name}</td>
                          <td className="py-2.5 px-3 font-semibold">{inc.severity}</td>
                          <td className="py-2.5 px-3">{inc.status}</td>
                          <td className="py-2.5 px-3">{inc.anomaly_count}</td>
                          <td className="py-2.5 px-3 text-[var(--text-muted)]">
                            {inc.assigned_to_email ?? "Unassigned"}
                          </td>
                          <td className="py-2.5 px-3 text-xs text-[var(--text-muted)]">
                            {new Date(inc.updated_at).toLocaleString()}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </section>
            ) : (
              <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-x-auto">
                {detections.length === 0 ? (
                  <p className="p-6 text-sm text-[var(--text-muted)]">
                    No anomalies detected yet.
                  </p>
                ) : (
                  <table className="w-full text-sm text-left">
                    <thead className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                      <tr>
                        <th className="py-2.5 px-3">Detector</th>
                        <th className="py-2.5 px-3">Service</th>
                        <th className="py-2.5 px-3">Metric</th>
                        <th className="py-2.5 px-3">Observed / Expected</th>
                        <th className="py-2.5 px-3">Severity</th>
                        <th className="py-2.5 px-3">Detected At</th>
                        <th className="py-2.5 px-3">Incident</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-subtle)]">
                      {detections.map((d) => (
                        <tr key={d.id}>
                          <td className="py-2.5 px-3 font-mono text-xs">{d.detector_type}</td>
                          <td className="py-2.5 px-3">{d.service_name}</td>
                          <td className="py-2.5 px-3">{d.metric_name}</td>
                          <td className="py-2.5 px-3 font-mono text-xs">
                            {d.observed_value} / {d.expected_value}
                          </td>
                          <td className="py-2.5 px-3 font-semibold">{d.severity}</td>
                          <td className="py-2.5 px-3 text-xs text-[var(--text-muted)]">
                            {new Date(d.detected_at).toLocaleString()}
                          </td>
                          <td className="py-2.5 px-3">
                            {d.incident_id ? (
                              <Link
                                href={`/incidents/${d.incident_id}`}
                                className="text-blue-600 hover:underline text-xs"
                              >
                                View Incident
                              </Link>
                            ) : (
                              "—"
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </section>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}

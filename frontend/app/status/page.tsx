"use client";

import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { PublicPortalShell } from "@/components/PublicPortalShell";
import { StatusBadge } from "@/components/ui/Badge";

interface PlatformStatus {
  overall_status: string;
  checked_at: string;
  environment: string;
  components: Array<{ name: string; status: string; detail: string }>;
  active_incidents_count: number;
  recent_otlp_events_24h: number;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function StatusPage() {
  const [statusData, setStatusData] = useState<PlatformStatus | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const loadStatus = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await fetch(`${API_BASE}/api/v1/platform/status`);
      if (!res.ok) throw new Error(`Status endpoint returned HTTP ${res.status}`);
      setStatusData((await res.json()) as PlatformStatus);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch platform status");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  return (
    <PublicPortalShell>
      <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-text-primary">Platform Status</h1>
            <p className="text-sm text-text-secondary">
              Live availability derived directly from backend health checks and database records.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadStatus()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-border-default bg-bg-surface px-3 py-1.5 text-xs font-medium text-text-secondary hover:bg-bg-secondary"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        {error && (
          <div className="rounded-xl border border-status-critical/40 bg-status-critical/5 p-4 text-sm text-status-critical">
            {error}
          </div>
        )}

        {loading ? (
          <div className="rounded-xl border border-border-default bg-bg-surface p-6 text-sm text-text-muted">
            Checking live subsystem status...
          </div>
        ) : statusData ? (
          <>
            <div className="rounded-xl border border-border-default bg-bg-surface p-5 shadow-card flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-3">
                <StatusBadge
                  status={statusData.overall_status === "operational" ? "HEALTHY" : "DEGRADED"}
                />
                <span className="text-sm font-semibold text-text-primary">
                  Overall Status: {statusData.overall_status}
                </span>
              </div>
              <span className="font-mono text-xs text-text-muted">
                Checked: {new Date(statusData.checked_at).toLocaleString()} ({statusData.environment})
              </span>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="rounded-xl border border-border-default bg-bg-surface p-4 shadow-card">
                <div className="text-xs text-text-muted">Active Platform Incidents</div>
                <div className="mt-1 font-mono text-2xl font-bold tabular-nums text-text-primary">
                  {statusData.active_incidents_count}
                </div>
              </div>
              <div className="rounded-xl border border-border-default bg-bg-surface p-4 shadow-card">
                <div className="text-xs text-text-muted">Total Authenticated OTLP Events</div>
                <div className="mt-1 font-mono text-2xl font-bold tabular-nums text-text-primary">
                  {statusData.recent_otlp_events_24h}
                </div>
              </div>
            </div>

            <section className="rounded-xl border border-border-default bg-bg-surface divide-y divide-border-subtle shadow-card">
              {statusData.components.map((comp) => (
                <div key={comp.name} className="flex items-center justify-between gap-4 p-4">
                  <div>
                    <div className="text-sm font-semibold text-text-primary">{comp.name}</div>
                    <div className="text-xs text-text-muted">{comp.detail}</div>
                  </div>
                  <StatusBadge status={comp.status === "operational" ? "HEALTHY" : "DEGRADED"} />
                </div>
              ))}
            </section>

            <section className="rounded-xl border border-border-default bg-bg-surface p-5 shadow-card space-y-2">
              <h2 className="text-sm font-semibold text-text-primary">Scheduled Maintenance</h2>
              <p className="text-xs text-text-secondary">
                No scheduled maintenance windows are currently planned.
              </p>
            </section>
          </>
        ) : null}
      </div>
    </PublicPortalShell>
  );
}

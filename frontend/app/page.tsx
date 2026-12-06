"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { api, HealthStatus, ServiceItem } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function OverviewPage() {
  const { token, user, loading } = useAuth();
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [services, setServices] = useState<ServiceItem[]>([]);

  useEffect(() => {
    api
      .health()
      .then(setHealth)
      .catch((err: Error) => setHealthError(err.message));
  }, []);

  useEffect(() => {
    if (!token) return;
    api
      .listServices(token)
      .then((res) => setServices(res.items))
      .catch(() => setServices([]));
  }, [token]);

  return (
    <AppShell>
      <div className="max-w-6xl mx-auto space-y-6">
        <header className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Overview Dashboard</h1>
            <p className="text-sm text-[var(--text-muted)]">
              Live system status and registered service catalog
            </p>
          </div>
          <span className="text-xs px-2.5 py-1 rounded-full border border-[var(--border-subtle)]">
            Phase 1 Foundation
          </span>
        </header>

        <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <p className="text-xs uppercase tracking-wider text-[var(--text-muted)]">
              Backend API
            </p>
            <p className="mt-2 text-lg font-semibold">
              {health ? health.status.toUpperCase() : healthError ? "UNREACHABLE" : "Checking..."}
            </p>
            <p className="text-xs text-[var(--text-muted)] mt-1">
              {health ? `Environment: ${health.environment}` : healthError ?? "Connecting to /health"}
            </p>
          </div>

          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <p className="text-xs uppercase tracking-wider text-[var(--text-muted)]">
              Database
            </p>
            <p className="mt-2 text-lg font-semibold">
              {health ? health.database.toUpperCase() : "—"}
            </p>
            <p className="text-xs text-[var(--text-muted)] mt-1">
              PostgreSQL / SQLite async store
            </p>
          </div>

          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <p className="text-xs uppercase tracking-wider text-[var(--text-muted)]">
              Registered Services
            </p>
            <p className="mt-2 text-lg font-semibold">{user ? services.length : "Sign in"}</p>
            <p className="text-xs text-[var(--text-muted)] mt-1">
              {user ? "Live count from /api/v1/services" : "Authenticate to view service catalog"}
            </p>
          </div>
        </section>

        <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
          <h2 className="text-base font-semibold mb-3">Monitored Services</h2>
          {loading ? (
            <p className="text-sm text-[var(--text-muted)]">Loading session...</p>
          ) : !user ? (
            <p className="text-sm text-[var(--text-muted)]">
              Please{" "}
              <Link href="/login" className="text-blue-600 hover:underline">
                sign in
              </Link>{" "}
              to inspect monitored services.
            </p>
          ) : services.length === 0 ? (
            <p className="text-sm text-[var(--text-muted)]">
              No services registered yet. Services will appear as telemetry or catalog entries are added in Phase 2.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                  <tr>
                    <th className="py-2 pr-4">Name</th>
                    <th className="py-2 pr-4">Environment</th>
                    <th className="py-2 pr-4">Tier</th>
                    <th className="py-2 pr-4">Owner</th>
                    <th className="py-2">Health</th>
                  </tr>
                </thead>
                <tbody>
                  {services.map((svc) => (
                    <tr key={svc.id} className="border-b border-[var(--border-subtle)] last:border-0">
                      <td className="py-2 pr-4 font-medium">{svc.name}</td>
                      <td className="py-2 pr-4">{svc.environment}</td>
                      <td className="py-2 pr-4">{svc.tier}</td>
                      <td className="py-2 pr-4">{svc.owner_team}</td>
                      <td className="py-2">{svc.health_status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}

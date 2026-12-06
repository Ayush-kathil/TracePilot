"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/ui/Badge";
import { PageHeader } from "@/components/ui/PageHeader";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  SignInPrompt,
} from "@/components/ui/StateViews";
import { api, ApiError, IncidentSummary, ServiceItem } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function ServicesPage() {
  const { token, user } = useAuth();
  const [services, setServices] = useState<ServiceItem[]>([]);
  const [incidents, setIncidents] = useState<IncidentSummary[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const [svcRes, incRes] = await Promise.all([
        api.listServices(token),
        api.listIncidents(token, { limit: 100 }),
      ]);
      setServices(svcRes.items);
      setIncidents(incRes.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load services");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  return (
    <AppShell>
      <div className="flex flex-col gap-5">
        <PageHeader
          title="Services"
          subtitle="Monitored microservice catalog, ownership, health status, and active incident counts."
        />

        {!user ? (
          <SignInPrompt feature="the Services catalog" />
        ) : (
          <>
            {error && <ErrorState message={error} onRetry={loadData} />}

            {loading ? (
              <LoadingSkeleton rows={5} />
            ) : services.length === 0 ? (
              <EmptyState
                title="No services registered"
                description="Services are auto-registered when telemetry is ingested or added via API."
              />
            ) : (
              <section className="bg-surface border border-outline rounded-2xl overflow-x-auto">
                <table className="w-full min-w-[680px] text-left border-collapse">
                  <thead>
                    <tr className="bg-surface-secondary border-b border-outline">
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                        Service Name
                      </th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                        Health
                      </th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                        Environment
                      </th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">Tier</th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">Owner</th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary text-right">
                        Active Incidents
                      </th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary text-right">
                        Telemetry
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-outline-subtle">
                    {services.map((svc) => {
                      const activeCount = incidents.filter(
                        (i) =>
                          i.service_name === svc.name &&
                          ["OPEN", "ACKNOWLEDGED", "INVESTIGATING"].includes(i.status)
                      ).length;
                      return (
                        <tr key={svc.id} className="hover:bg-canvas transition-colors duration-150">
                          <td className="px-4 py-3 font-mono text-xs font-semibold text-on-surface">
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
                          <td className="px-4 py-3 text-right font-mono text-xs tabular-nums">
                            {activeCount}
                          </td>
                          <td className="px-4 py-3 text-right text-xs">
                            <Link
                              href={`/explorer?search=${encodeURIComponent(svc.name)}`}
                              className="text-primary hover:underline font-medium"
                            >
                              Logs →
                            </Link>
                          </td>
                        </tr>
                      );
                    })}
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

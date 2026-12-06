"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { SimulatedBadge, StatusBadge } from "@/components/ui/Badge";
import { PageHeader } from "@/components/ui/PageHeader";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  SignInPrompt,
} from "@/components/ui/StateViews";
import { api, ApiError, TraceDetail, TraceSummary } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function TracesPage() {
  const { token, user } = useAuth();
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [selected, setSelected] = useState<TraceDetail | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [serviceFilter, setServiceFilter] = useState("");
  const [projectIdFilter, setProjectIdFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const pid = new URLSearchParams(window.location.search).get("project_id");
    if (pid) setProjectIdFilter(pid);
  }, []);

  const inspectTrace = useCallback(
    async (traceId: string) => {
      if (!token) return;
      try {
        const detail = await api.getTraceDetail(token, traceId);
        setSelected(detail);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load trace details");
      }
    },
    [token]
  );

  const loadTraces = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.listTraces(token, {
        project_id: projectIdFilter || undefined,
        status: statusFilter || undefined,
        service_name: serviceFilter || undefined,
        limit: 30,
      });
      setTraces(res.items);

      const urlTraceId = new URLSearchParams(window.location.search).get("trace_id");
      if (urlTraceId) {
        await inspectTrace(urlTraceId);
      } else if (res.items[0] && !selected) {
        await inspectTrace(res.items[0].trace_id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load traces");
    } finally {
      setLoading(false);
    }
  }, [token, projectIdFilter, statusFilter, serviceFilter, inspectTrace, selected]);

  useEffect(() => {
    loadTraces();
  }, [loadTraces]);

  return (
    <AppShell>
      <div className="flex flex-col gap-5">
        <PageHeader
          title="Distributed Traces"
          subtitle="Inspect cross-service request waterfalls, span hierarchy, and failing operations."
          actions={
            user && (
              <div className="flex flex-wrap gap-2">
                <input
                  type="text"
                  value={serviceFilter}
                  onChange={(e) => setServiceFilter(e.target.value)}
                  placeholder="Filter service..."
                  className="rounded-[10px] border border-outline bg-surface px-3 py-1.5 text-xs text-on-surface"
                />
                <select
                  aria-label="Filter trace status"
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="rounded-[10px] border border-outline bg-surface px-3 py-1.5 text-xs text-on-surface"
                >
                  <option value="">All Statuses</option>
                  <option value="OK">OK</option>
                  <option value="ERROR">ERROR</option>
                </select>
              </div>
            )
          }
        />

        {!user ? (
          <SignInPrompt feature="Distributed Traces" />
        ) : (
          <>
            {error && <ErrorState message={error} onRetry={loadTraces} />}

            {loading && traces.length === 0 ? (
              <LoadingSkeleton rows={6} />
            ) : traces.length === 0 ? (
              <EmptyState
                title="No distributed traces found"
                description="Ingest trace spans or emit a simulator tick in Logs Explorer."
              />
            ) : (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
                <section className="lg:col-span-5 bg-surface border border-outline rounded-2xl overflow-hidden">
                  <div className="px-4 py-3 border-b border-outline-subtle text-[13px] font-semibold text-on-surface">
                    Recent Traces ({traces.length})
                  </div>
                  <div className="divide-y divide-outline-subtle max-h-[600px] overflow-y-auto">
                    {traces.map((t) => (
                      <button
                        key={t.trace_id}
                        type="button"
                        onClick={() => inspectTrace(t.trace_id)}
                        className={`w-full text-left p-3.5 hover:bg-canvas transition-colors duration-150 space-y-1.5 ${
                          selected?.trace_id === t.trace_id ? "bg-primary-container/50" : ""
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[13px] font-medium text-on-surface truncate">
                            <span className="font-mono">{t.root_service}</span> · {t.root_operation}
                          </span>
                          <StatusBadge status={t.error_count > 0 ? "ERROR" : "OK"} />
                        </div>
                        <div className="flex items-center justify-between text-xs text-text-muted font-mono tabular-nums">
                          <span>{t.trace_id.slice(0, 16)}...</span>
                          <span className="flex items-center gap-2">
                            {t.is_simulated && <SimulatedBadge />}
                            <span>
                              {t.span_count} spans · {t.total_duration_ms} ms
                            </span>
                          </span>
                        </div>
                      </button>
                    ))}
                  </div>
                </section>

                <section className="lg:col-span-7 bg-surface border border-outline rounded-2xl p-5 space-y-4">
                  <h2 className="text-[15px] font-semibold text-on-surface">Trace Waterfall</h2>
                  {!selected ? (
                    <p className="text-[13px] text-text-secondary">
                      Select a trace from the list to inspect parent-child span timing.
                    </p>
                  ) : (
                    <div className="space-y-4">
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-text-secondary font-mono bg-surface-secondary px-3 py-2 rounded-[10px]">
                        <span>Trace {selected.trace_id}</span>
                        <span className="tabular-nums">
                          {selected.span_count} spans · {selected.total_duration_ms} ms total
                        </span>
                      </div>
                      <div className="space-y-3">
                        {selected.spans.map((sp) => {
                          const pct = Math.max(
                            4,
                            Math.min(
                              100,
                              (sp.duration_ms / Math.max(selected.total_duration_ms, 1)) * 100
                            )
                          );
                          return (
                            <div
                              key={sp.id}
                              className={`text-xs space-y-1.5 ${
                                sp.parent_span_id ? "pl-4 border-l-2 border-outline" : ""
                              }`}
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-medium text-on-surface">
                                  <span className="font-mono">{sp.service_name}</span> —{" "}
                                  {sp.operation_name}
                                </span>
                                <span
                                  className={`font-mono tabular-nums ${
                                    sp.status === "ERROR"
                                      ? "text-critical font-semibold"
                                      : "text-text-secondary"
                                  }`}
                                >
                                  {sp.duration_ms} ms ({sp.status})
                                </span>
                              </div>
                              <div className="w-full h-2 rounded-full bg-surface-secondary overflow-hidden">
                                <div
                                  className={`h-full rounded-full ${
                                    sp.status === "ERROR" ? "bg-critical" : "bg-primary"
                                  }`}
                                  style={{ width: `${pct}%` }}
                                />
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </section>
              </div>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}

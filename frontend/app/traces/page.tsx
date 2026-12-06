"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { api, ApiError, TraceDetail, TraceSummary } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function TracesPage() {
  const { token, user } = useAuth();
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [selected, setSelected] = useState<TraceDetail | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadTraces = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.listTraces(token, {
        status: statusFilter || undefined,
        limit: 30,
      });
      setTraces(res.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load traces");
    } finally {
      setLoading(false);
    }
  }, [token, statusFilter]);

  useEffect(() => {
    loadTraces();
  }, [loadTraces]);

  const inspectTrace = async (traceId: string) => {
    if (!token) return;
    try {
      const detail = await api.getTraceDetail(token, traceId);
      setSelected(detail);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load trace details");
    }
  };

  return (
    <AppShell>
      <div className="max-w-6xl mx-auto space-y-5">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Distributed Trace Explorer</h1>
            <p className="text-sm text-[var(--text-muted)]">
              Inspect cross-service request waterfalls, span durations, and failed operations
            </p>
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-sm"
          >
            <option value="">All Statuses</option>
            <option value="OK">OK</option>
            <option value="ERROR">ERROR</option>
          </select>
        </header>

        {!user ? (
          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-sm">
            Please{" "}
            <Link href="/login" className="text-blue-600 hover:underline">
              sign in
            </Link>{" "}
            to inspect distributed traces.
          </div>
        ) : (
          <>
            {error && (
              <div className="rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700 flex items-center justify-between">
                <span>{error}</span>
                <button type="button" onClick={loadTraces} className="underline font-medium">
                  Retry
                </button>
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
                <div className="px-4 py-3 border-b border-[var(--border-subtle)] font-semibold text-sm">
                  Recent Traces ({traces.length})
                </div>
                {loading ? (
                  <p className="p-4 text-sm text-[var(--text-muted)]">Loading traces...</p>
                ) : traces.length === 0 ? (
                  <p className="p-4 text-sm text-[var(--text-muted)]">
                    No distributed traces recorded yet.
                  </p>
                ) : (
                  <div className="divide-y divide-[var(--border-subtle)]">
                    {traces.map((t) => (
                      <button
                        key={t.trace_id}
                        type="button"
                        onClick={() => inspectTrace(t.trace_id)}
                        className="w-full text-left p-3 hover:bg-slate-50 dark:hover:bg-slate-800/50 text-sm space-y-1"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-medium">
                            {t.root_service} · {t.root_operation}
                          </span>
                          <span
                            className={`text-xs px-2 py-0.5 rounded font-medium ${
                              t.error_count > 0
                                ? "bg-red-100 text-red-800"
                                : "bg-emerald-100 text-emerald-800"
                            }`}
                          >
                            {t.error_count > 0 ? `${t.error_count} errors` : "OK"}
                          </span>
                        </div>
                        <div className="flex items-center justify-between text-xs text-[var(--text-muted)]">
                          <span className="font-mono">{t.trace_id.slice(0, 16)}...</span>
                          <span>
                            {t.span_count} spans · {t.total_duration_ms} ms
                            {t.is_simulated ? " · Simulated" : ""}
                          </span>
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </section>

              <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                <h2 className="font-semibold text-sm mb-3">Trace Waterfall</h2>
                {!selected ? (
                  <p className="text-sm text-[var(--text-muted)]">
                    Select a trace from the list to inspect span parent-child timing.
                  </p>
                ) : (
                  <div className="space-y-3">
                    <div className="text-xs text-[var(--text-muted)] font-mono">
                      Trace {selected.trace_id} · {selected.total_duration_ms} ms total
                    </div>
                    <div className="space-y-2">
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
                            className={`text-xs space-y-1 ${sp.parent_span_id ? "pl-4 border-l-2 border-slate-300" : ""}`}
                          >
                            <div className="flex items-center justify-between">
                              <span className="font-medium">
                                {sp.service_name} — {sp.operation_name}
                              </span>
                              <span
                                className={
                                  sp.status === "ERROR" ? "text-red-600 font-semibold" : ""
                                }
                              >
                                {sp.duration_ms} ms ({sp.status})
                              </span>
                            </div>
                            <div className="w-full h-2 rounded bg-slate-200 dark:bg-slate-800 overflow-hidden">
                              <div
                                className={`h-full ${
                                  sp.status === "ERROR" ? "bg-red-500" : "bg-blue-600"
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
          </>
        )}
      </div>
    </AppShell>
  );
}

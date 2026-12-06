"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import {
  api,
  ApiError,
  InvestigationDetail,
  InvestigationSummary,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function InvestigationWorkspacePage() {
  const { token, user } = useAuth();
  const [list, setList] = useState<InvestigationSummary[]>([]);
  const [selected, setSelected] = useState<InvestigationDetail | null>(null);
  const [evidenceFilter, setEvidenceFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectInvestigation = useCallback(
    async (id: string) => {
      if (!token) return;
      try {
        const detail = await api.getInvestigationDetail(token, id);
        setSelected(detail);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load investigation");
      }
    },
    [token]
  );

  const loadAll = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.listInvestigations(token);
      setList(res.items);
      const urlId = new URLSearchParams(window.location.search).get("id");
      const targetId = urlId || res.items[0]?.id;
      if (targetId) {
        const detail = await api.getInvestigationDetail(token, targetId);
        setSelected(detail);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load investigations");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const filteredEvidence =
    selected?.evidence.filter((e) => !evidenceFilter || e.evidence_type === evidenceFilter) ?? [];

  return (
    <AppShell>
      <div className="max-w-6xl mx-auto space-y-5">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Investigation Workspace</h1>
            <p className="text-sm text-[var(--text-muted)]">
              Evidence-grounded root cause hypotheses, findings, and execution timeline
            </p>
          </div>
          <Link href="/incidents" className="text-sm text-blue-600 hover:underline">
            View Incidents →
          </Link>
        </header>

        {!user ? (
          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-sm">
            Please{" "}
            <Link href="/login" className="text-blue-600 hover:underline">
              sign in
            </Link>{" "}
            to inspect investigations.
          </div>
        ) : (
          <>
            {error && (
              <div className="rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700 flex items-center justify-between">
                <span>{error}</span>
                <button type="button" onClick={loadAll} className="underline font-medium">
                  Retry
                </button>
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
              {/* Left Sidebar: Investigation Runs */}
              <aside className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
                <div className="px-4 py-3 border-b border-[var(--border-subtle)] font-semibold text-sm">
                  Investigations ({list.length})
                </div>
                {loading && list.length === 0 ? (
                  <p className="p-4 text-xs text-[var(--text-muted)]">Loading...</p>
                ) : list.length === 0 ? (
                  <p className="p-4 text-xs text-[var(--text-muted)]">
                    No investigations yet. Open an incident and click &ldquo;Investigate Incident&rdquo;.
                  </p>
                ) : (
                  <div className="divide-y divide-[var(--border-subtle)]">
                    {list.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => selectInvestigation(item.id)}
                        className={`w-full text-left p-3 text-xs space-y-1 hover:bg-slate-50 dark:hover:bg-slate-800/40 ${
                          selected?.id === item.id ? "bg-blue-50 dark:bg-slate-800" : ""
                        }`}
                      >
                        <div className="flex justify-between font-semibold">
                          <span>{item.status}</span>
                          <span className="text-[var(--text-muted)]">{item.mode}</span>
                        </div>
                        <p className="line-clamp-2 text-[var(--text-muted)]">
                          {item.summary || item.id}
                        </p>
                      </button>
                    ))}
                  </div>
                )}
              </aside>

              {/* Main Workspace */}
              <div className="lg:col-span-3 space-y-4">
                {!selected ? (
                  <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-center text-sm text-[var(--text-muted)]">
                    Select an investigation to view root-cause hypotheses and evidence.
                  </div>
                ) : (
                  <>
                    <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <span className="text-xs font-semibold px-2 py-0.5 rounded bg-blue-100 text-blue-800 mr-2">
                            {selected.status}
                          </span>
                          <span className="text-xs text-[var(--text-muted)] font-mono">
                            Mode: {selected.mode} · {selected.step_count} steps ·{" "}
                            {selected.tool_call_count} tool calls · {selected.duration_ms} ms
                          </span>
                        </div>
                        <Link
                          href={`/incidents/${selected.incident_id}`}
                          className="text-xs text-blue-600 hover:underline"
                        >
                          Incident Details →
                        </Link>
                      </div>
                      <p className="text-sm font-medium">{selected.summary}</p>
                      {selected.uncertainty_notes && (
                        <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded px-3 py-2">
                          {selected.uncertainty_notes}
                        </p>
                      )}
                    </section>

                    {/* Root Cause Hypotheses */}
                    <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-3">
                      <h2 className="font-semibold text-sm">
                        Root-Cause Hypotheses ({selected.root_causes.length})
                      </h2>
                      <div className="space-y-2.5">
                        {selected.root_causes.map((rc) => (
                          <div
                            key={rc.id}
                            className="p-3 rounded border border-[var(--border-subtle)] space-y-1.5 text-xs"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-semibold text-sm">{rc.hypothesis}</span>
                              <span className="px-2 py-0.5 rounded bg-slate-200 dark:bg-slate-800 font-semibold">
                                {rc.confidence_category} ({Math.round(rc.confidence_score * 100)}%)
                              </span>
                            </div>
                            <p className="text-[var(--text-muted)]">
                              Component: <span className="font-mono">{rc.affected_component}</span>{" "}
                              · {rc.reasoning_summary}
                            </p>
                            <p className="text-[var(--text-muted)]">
                              Supporting Evidence IDs: {rc.supporting_evidence_ids.length}
                              {rc.validation_required ? ` · Next: ${rc.validation_required}` : ""}
                            </p>
                          </div>
                        ))}
                      </div>
                    </section>

                    {/* Structured Findings */}
                    <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-2.5">
                      <h2 className="font-semibold text-sm">
                        Findings ({selected.findings.length})
                      </h2>
                      {selected.findings.map((f) => (
                        <div
                          key={f.id}
                          className="p-2.5 rounded border border-[var(--border-subtle)] text-xs space-y-1"
                        >
                          <div className="flex justify-between font-medium">
                            <span>{f.title}</span>
                            <span className="font-mono text-[11px]">{f.category}</span>
                          </div>
                          <p className="text-[var(--text-muted)]">{f.description}</p>
                        </div>
                      ))}
                    </section>

                    {/* Evidence Explorer */}
                    <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-3">
                      <div className="flex items-center justify-between">
                        <h2 className="font-semibold text-sm">
                          Verified Evidence ({filteredEvidence.length})
                        </h2>
                        <select
                          value={evidenceFilter}
                          onChange={(e) => setEvidenceFilter(e.target.value)}
                          className="rounded border border-[var(--border-subtle)] bg-transparent px-2 py-1 text-xs"
                        >
                          <option value="">All Types</option>
                          {[
                            "ANOMALY",
                            "LOG",
                            "METRIC",
                            "TRACE",
                            "DOCUMENTATION",
                            "HISTORICAL_FINDING",
                            "INCIDENT",
                          ].map((t) => (
                            <option key={t} value={t}>
                              {t}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div className="space-y-2 max-h-80 overflow-y-auto text-xs">
                        {filteredEvidence.map((ev) => (
                          <div
                            key={ev.id}
                            className="p-2.5 rounded border border-[var(--border-subtle)] space-y-1"
                          >
                            <div className="flex justify-between font-medium">
                              <span>
                                [{ev.evidence_type}] {ev.service_name}
                              </span>
                              <span className="font-mono text-[var(--text-muted)]">
                                score {ev.relevance_score}
                              </span>
                            </div>
                            <p className="text-[var(--text-muted)]">{ev.relevance_explanation}</p>
                            <pre className="text-[11px] bg-slate-50 dark:bg-slate-900 p-1.5 rounded overflow-x-auto">
                              {JSON.stringify(ev.attributes)}
                            </pre>
                          </div>
                        ))}
                      </div>
                    </section>

                    {/* Execution Timeline & Recommended Steps */}
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-2">
                        <h2 className="font-semibold text-sm">Workflow Steps</h2>
                        {selected.steps.map((st) => (
                          <div key={st.id} className="text-xs border-l-2 border-blue-500 pl-2.5">
                            <div className="font-medium">
                              {st.step_index}. {st.step_name} ({st.duration_ms} ms)
                            </div>
                            <div className="text-[var(--text-muted)]">{st.summary}</div>
                          </div>
                        ))}
                      </section>

                      <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-2">
                        <h2 className="font-semibold text-sm">Recommended Diagnostic Steps</h2>
                        <ul className="list-disc pl-4 text-xs space-y-1 text-[var(--text-muted)]">
                          {selected.recommended_steps.map((step, i) => (
                            <li key={i}>{step}</li>
                          ))}
                        </ul>
                      </section>
                    </div>
                  </>
                )}
              </div>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}

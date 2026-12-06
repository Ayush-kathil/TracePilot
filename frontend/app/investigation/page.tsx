"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { SeverityBadge, StatusBadge } from "@/components/ui/Badge";
import { PageHeader } from "@/components/ui/PageHeader";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  SignInPrompt,
} from "@/components/ui/StateViews";
import { api, ApiError, InvestigationDetail, InvestigationSummary } from "@/lib/api";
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
        setSelected(await api.getInvestigationDetail(token, id));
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
        setSelected(await api.getInvestigationDetail(token, targetId));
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
      <div className="flex flex-col gap-5">
        <PageHeader
          title="Investigations"
          subtitle="Evidence-grounded root cause hypotheses, structured findings, and workflow timeline."
          actions={
            <Link
              href="/incidents"
              className="px-3.5 py-2 rounded-[10px] bg-surface border border-outline text-xs font-medium text-on-surface hover:bg-surface-secondary"
            >
              View Incidents
            </Link>
          }
        />

        {!user ? (
          <SignInPrompt feature="the Investigation Workspace" />
        ) : (
          <>
            {error && <ErrorState message={error} onRetry={loadAll} />}

            {loading && list.length === 0 ? (
              <LoadingSkeleton rows={6} />
            ) : list.length === 0 ? (
              <EmptyState
                title="No investigations run yet"
                description="Open an incident and click Investigate Incident to launch the bounded RCA workflow."
                action={
                  <Link
                    href="/incidents"
                    className="inline-flex items-center px-3.5 py-2 rounded-[10px] bg-primary text-on-primary text-xs font-medium"
                  >
                    Go to Incidents
                  </Link>
                }
              />
            ) : (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
                <aside className="lg:col-span-4 bg-surface border border-outline rounded-2xl overflow-hidden">
                  <div className="px-4 py-3 border-b border-outline-subtle text-[13px] font-semibold text-on-surface">
                    Investigation Runs ({list.length})
                  </div>
                  <div className="divide-y divide-outline-subtle max-h-[640px] overflow-y-auto">
                    {list.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => selectInvestigation(item.id)}
                        className={`w-full text-left p-3.5 text-xs space-y-1.5 hover:bg-canvas transition-colors duration-150 ${
                          selected?.id === item.id ? "bg-primary-container/50" : ""
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <StatusBadge status={item.status} />
                          <span className="font-mono text-text-muted">{item.mode}</span>
                        </div>
                        <p className="line-clamp-2 text-[13px] text-on-surface">
                          {item.summary || item.id}
                        </p>
                        <div className="font-mono text-[11px] text-text-muted tabular-nums">
                          {item.step_count} steps · {item.tool_call_count} tools · {item.duration_ms} ms
                        </div>
                      </button>
                    ))}
                  </div>
                </aside>

                <div className="lg:col-span-8 space-y-4">
                  {!selected ? (
                    <EmptyState
                      title="Select an investigation"
                      description="Choose an investigation run from the left panel to inspect findings and evidence."
                    />
                  ) : (
                    <>
                      <section className="bg-surface border border-outline rounded-2xl p-5 space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <StatusBadge status={selected.status} />
                            <span className="text-xs font-mono text-text-muted tabular-nums">
                              {selected.mode} · {selected.step_count} steps ·{" "}
                              {selected.tool_call_count} tool calls · {selected.duration_ms} ms
                            </span>
                          </div>
                          <Link
                            href={`/incidents/${selected.incident_id}`}
                            className="text-xs font-medium text-primary hover:underline"
                          >
                            Incident Details →
                          </Link>
                        </div>
                        <p className="text-[14px] font-medium text-on-surface">{selected.summary}</p>
                        {selected.uncertainty_notes && (
                          <div className="text-xs text-on-medium-container bg-medium-container rounded-[10px] px-3 py-2">
                            {selected.uncertainty_notes}
                          </div>
                        )}
                      </section>

                      <section className="bg-surface border border-outline rounded-2xl p-5 space-y-3">
                        <h2 className="text-[15px] font-semibold text-on-surface">
                          Root-Cause Hypotheses ({selected.root_causes.length})
                        </h2>
                        <div className="space-y-2.5">
                          {selected.root_causes.map((rc) => (
                            <div
                              key={rc.id}
                              className="p-3.5 rounded-[12px] border border-outline-subtle space-y-1.5 text-xs"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <span className="font-semibold text-[13px] text-on-surface">
                                  {rc.hypothesis}
                                </span>
                                <SeverityBadge severity={rc.confidence_category} />
                              </div>
                              <p className="text-text-secondary">
                                Component:{" "}
                                <span className="font-mono text-on-surface">
                                  {rc.affected_component}
                                </span>{" "}
                                · {rc.reasoning_summary}
                              </p>
                              <p className="font-mono text-[11px] text-text-muted tabular-nums">
                                Confidence: {Math.round(rc.confidence_score * 100)}% · Supporting
                                Evidence IDs: {rc.supporting_evidence_ids.length}
                                {rc.validation_required ? ` · Next: ${rc.validation_required}` : ""}
                              </p>
                            </div>
                          ))}
                        </div>
                      </section>

                      <section className="bg-surface border border-outline rounded-2xl p-5 space-y-2.5">
                        <h2 className="text-[15px] font-semibold text-on-surface">
                          Structured Findings ({selected.findings.length})
                        </h2>
                        {selected.findings.map((f) => (
                          <div
                            key={f.id}
                            className="p-3 rounded-[10px] border border-outline-subtle text-xs space-y-1"
                          >
                            <div className="flex justify-between gap-2 font-medium text-on-surface">
                              <span>{f.title}</span>
                              <span className="font-mono text-[11px] text-text-muted">
                                {f.category}
                              </span>
                            </div>
                            <p className="text-text-secondary">{f.description}</p>
                          </div>
                        ))}
                      </section>

                      <section className="bg-surface border border-outline rounded-2xl p-5 space-y-3">
                        <div className="flex items-center justify-between gap-2">
                          <h2 className="text-[15px] font-semibold text-on-surface">
                            Verified Evidence ({filteredEvidence.length})
                          </h2>
                          <select
                            aria-label="Filter evidence type"
                            value={evidenceFilter}
                            onChange={(e) => setEvidenceFilter(e.target.value)}
                            className="rounded-[10px] border border-outline bg-canvas px-2.5 py-1 text-xs"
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
                              className="p-3 rounded-[10px] border border-outline-subtle space-y-1"
                            >
                              <div className="flex justify-between font-medium text-on-surface">
                                <span className="font-mono">
                                  [{ev.evidence_type}] {ev.service_name}
                                </span>
                                <span className="font-mono text-text-muted tabular-nums">
                                  score {ev.relevance_score}
                                </span>
                              </div>
                              <p className="text-text-secondary">{ev.relevance_explanation}</p>
                              <pre className="text-[11px] bg-canvas border border-outline-subtle p-2 rounded-[6px] overflow-x-auto font-mono">
                                {JSON.stringify(ev.attributes)}
                              </pre>
                            </div>
                          ))}
                        </div>
                      </section>

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <section className="bg-surface border border-outline rounded-2xl p-4 space-y-2.5">
                          <h2 className="text-[14px] font-semibold text-on-surface">
                            Workflow Steps
                          </h2>
                          {selected.steps.map((st) => (
                            <div key={st.id} className="text-xs border-l-2 border-primary pl-3">
                              <div className="font-medium text-on-surface">
                                {st.step_index}. {st.step_name}{" "}
                                <span className="font-mono text-text-muted tabular-nums">
                                  ({st.duration_ms} ms)
                                </span>
                              </div>
                              <div className="text-text-secondary">{st.summary}</div>
                            </div>
                          ))}
                        </section>

                        <section className="bg-surface border border-outline rounded-2xl p-4 space-y-2.5">
                          <h2 className="text-[14px] font-semibold text-on-surface">
                            Recommended Diagnostic Steps
                          </h2>
                          <ul className="list-disc pl-4 text-xs space-y-1.5 text-text-secondary">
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
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}

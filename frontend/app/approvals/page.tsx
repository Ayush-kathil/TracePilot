"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import {
  api,
  ApiError,
  RemediationProposalDetail,
  RemediationProposalSummary,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function ApprovalsPage() {
  const { token, user } = useAuth();
  const [proposals, setProposals] = useState<RemediationProposalSummary[]>([]);
  const [selected, setSelected] = useState<RemediationProposalDetail | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [decisionReason, setDecisionReason] = useState("");
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectProposal = useCallback(
    async (id: string) => {
      if (!token) return;
      try {
        const detail = await api.getRemediationDetail(token, id);
        setSelected(detail);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load proposal");
      }
    },
    [token]
  );

  const loadAll = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.listRemediations(token, undefined, statusFilter || undefined);
      setProposals(res.items);
      const urlId = new URLSearchParams(window.location.search).get("id");
      const targetId = urlId || selected?.id || res.items[0]?.id;
      if (targetId) {
        const detail = await api.getRemediationDetail(token, targetId);
        setSelected(detail);
      } else {
        setSelected(null);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load remediations");
    } finally {
      setLoading(false);
    }
  }, [token, statusFilter, selected?.id]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleApprove = async () => {
    if (!token || !selected) return;
    if (!window.confirm(`Approve remediation '${selected.action_name}' on '${selected.target_service}'?`)) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await api.approveRemediation(token, selected.id, decisionReason);
      setSelected(updated);
      setDecisionReason("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Approval failed");
    } finally {
      setBusy(false);
    }
  };

  const handleReject = async () => {
    if (!token || !selected) return;
    if (!decisionReason.trim()) {
      setError("Please enter a rejection reason before rejecting.");
      return;
    }
    if (!window.confirm(`Reject remediation '${selected.action_name}'?`)) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await api.rejectRemediation(token, selected.id, decisionReason.trim());
      setSelected(updated);
      setDecisionReason("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Rejection failed");
    } finally {
      setBusy(false);
    }
  };

  const handleExecute = async () => {
    if (!token || !selected) return;
    if (!window.confirm(`Execute '${selected.action_name}' on simulated '${selected.target_service}'?`)) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.executeRemediation(token, selected.id);
      await selectProposal(selected.id);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Execution failed");
    } finally {
      setBusy(false);
    }
  };

  const handleVerify = async () => {
    if (!token || !selected) return;
    setBusy(true);
    setError(null);
    try {
      await api.verifyRemediation(token, selected.id);
      await selectProposal(selected.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Verification failed");
    } finally {
      setBusy(false);
    }
  };

  const handleRollback = async () => {
    if (!token || !selected) return;
    if (!window.confirm("Execute rollback handler for this remediation?")) return;
    setBusy(true);
    setError(null);
    try {
      await api.rollbackRemediation(token, selected.id);
      await selectProposal(selected.id);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Rollback failed");
    } finally {
      setBusy(false);
    }
  };

  const pendingCount = proposals.filter((p) => p.status === "PENDING_APPROVAL").length;
  const approvedCount = proposals.filter((p) => p.status === "APPROVED").length;
  const succeededCount = proposals.filter((p) => p.status === "SUCCEEDED").length;
  const failedCount = proposals.filter((p) =>
    ["FAILED", "VERIFICATION_FAILED"].includes(p.status)
  ).length;

  return (
    <AppShell>
      <div className="max-w-6xl mx-auto space-y-5">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              Remediation Approval & Verification Centre
            </h1>
            <p className="text-sm text-[var(--text-muted)]">
              Human-in-the-loop approval, controlled simulator execution, and recovery verification
            </p>
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-sm"
          >
            <option value="">All Statuses</option>
            {[
              "PENDING_APPROVAL",
              "APPROVED",
              "SUCCEEDED",
              "REJECTED",
              "FAILED",
              "ROLLED_BACK",
              "VERIFICATION_FAILED",
            ].map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </header>

        {!user ? (
          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-sm">
            Please{" "}
            <Link href="/login" className="text-blue-600 hover:underline">
              sign in
            </Link>{" "}
            to review and approve remediation proposals.
          </div>
        ) : (
          <>
            <section className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {[
                { label: "Pending Approval", value: pendingCount },
                { label: "Approved (Ready)", value: approvedCount },
                { label: "Succeeded", value: succeededCount },
                { label: "Failed / Verif. Failed", value: failedCount },
              ].map((c) => (
                <div
                  key={c.label}
                  className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3"
                >
                  <p className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
                    {c.label}
                  </p>
                  <p className="mt-1 text-xl font-semibold">{c.value}</p>
                </div>
              ))}
            </section>

            {error && (
              <div className="rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700">
                {error}
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
              <aside className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
                <div className="px-4 py-3 border-b border-[var(--border-subtle)] font-semibold text-sm">
                  Proposals ({proposals.length})
                </div>
                {loading && proposals.length === 0 ? (
                  <p className="p-4 text-xs text-[var(--text-muted)]">Loading...</p>
                ) : proposals.length === 0 ? (
                  <p className="p-4 text-xs text-[var(--text-muted)]">
                    No remediation proposals yet. Open an incident and click &ldquo;Propose Remediation&rdquo;.
                  </p>
                ) : (
                  <div className="divide-y divide-[var(--border-subtle)]">
                    {proposals.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => selectProposal(p.id)}
                        className={`w-full text-left p-3 text-xs space-y-1 hover:bg-slate-50 dark:hover:bg-slate-800/40 ${
                          selected?.id === p.id ? "bg-blue-50 dark:bg-slate-800" : ""
                        }`}
                      >
                        <div className="font-semibold">{p.action_name}</div>
                        <div className="text-[var(--text-muted)]">
                          {p.target_service} · {p.status}
                        </div>
                        <div className="text-[11px] text-[var(--text-muted)]">
                          Risk: {p.risk_category} ({p.risk_score})
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </aside>

              <div className="lg:col-span-3 space-y-4">
                {!selected ? (
                  <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-center text-sm text-[var(--text-muted)]">
                    Select a remediation proposal to inspect risk, approve, execute, or verify recovery.
                  </div>
                ) : (
                  <>
                    <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <h2 className="text-lg font-semibold">
                            {selected.action_name} → {selected.target_service}
                          </h2>
                          <p className="text-xs text-[var(--text-muted)] font-mono">
                            Status: {selected.status} · Risk: {selected.risk_category} (
                            {selected.risk_score}) · Evidence refs: {selected.evidence_refs.length}
                          </p>
                        </div>
                        <Link
                          href={`/incidents/${selected.incident_id}`}
                          className="text-xs text-blue-600 hover:underline"
                        >
                          View Incident →
                        </Link>
                      </div>

                      <p className="text-sm">{selected.expected_outcome}</p>
                      <div className="text-xs text-[var(--text-muted)] space-y-1">
                        <div>Risk Rationale: {selected.risk_rationale}</div>
                        <div>Rollback Strategy: {selected.rollback_strategy}</div>
                      </div>

                      {selected.status === "PENDING_APPROVAL" && (
                        <div className="pt-3 border-t border-[var(--border-subtle)] space-y-2">
                          <input
                            type="text"
                            value={decisionReason}
                            onChange={(e) => setDecisionReason(e.target.value)}
                            placeholder="Approval note or rejection reason..."
                            className="w-full rounded border border-[var(--border-subtle)] bg-transparent px-3 py-1.5 text-sm"
                          />
                          <div className="flex gap-2">
                            <button
                              type="button"
                              disabled={busy}
                              onClick={handleApprove}
                              className="px-3.5 py-1.5 rounded bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700 disabled:opacity-50"
                            >
                              Approve Proposal
                            </button>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={handleReject}
                              className="px-3.5 py-1.5 rounded bg-red-600 text-white text-xs font-medium hover:bg-red-700 disabled:opacity-50"
                            >
                              Reject Proposal
                            </button>
                          </div>
                        </div>
                      )}

                      {selected.status === "APPROVED" && (
                        <div className="pt-3 border-t border-[var(--border-subtle)]">
                          <button
                            type="button"
                            disabled={busy}
                            onClick={handleExecute}
                            className="px-4 py-1.5 rounded bg-blue-600 text-white text-xs font-medium hover:bg-blue-700 disabled:opacity-50"
                          >
                            {busy ? "Executing..." : "Execute on Simulator"}
                          </button>
                        </div>
                      )}

                      {(selected.status === "SUCCEEDED" ||
                        selected.status === "VERIFICATION_FAILED") && (
                        <div className="pt-3 border-t border-[var(--border-subtle)] flex gap-2">
                          <button
                            type="button"
                            disabled={busy}
                            onClick={handleVerify}
                            className="px-3.5 py-1.5 rounded bg-indigo-600 text-white text-xs font-medium hover:bg-indigo-700 disabled:opacity-50"
                          >
                            Verify Recovery
                          </button>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={handleRollback}
                            className="px-3.5 py-1.5 rounded border border-[var(--border-subtle)] text-xs font-medium"
                          >
                            Rollback Execution
                          </button>
                        </div>
                      )}
                    </section>

                    {selected.latest_verification && (
                      <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-3">
                        <div className="flex items-center justify-between">
                          <h3 className="font-semibold text-sm">Recovery Verification</h3>
                          <span className="text-xs font-semibold px-2 py-0.5 rounded bg-slate-200 dark:bg-slate-800">
                            {selected.latest_verification.status}
                          </span>
                        </div>
                        <p className="text-xs text-[var(--text-muted)]">
                          {selected.latest_verification.evaluation_summary}
                        </p>
                        <div className="overflow-x-auto">
                          <table className="w-full text-xs text-left">
                            <thead className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                              <tr>
                                <th className="py-1.5 pr-3">Metric</th>
                                <th className="py-1.5 pr-3">Baseline</th>
                                <th className="py-1.5 pr-3">Observed</th>
                                <th className="py-1.5 pr-3">Threshold</th>
                                <th className="py-1.5">Passed</th>
                              </tr>
                            </thead>
                            <tbody>
                              {selected.latest_verification.observations.map((obs) => (
                                <tr key={obs.id} className="border-b border-[var(--border-subtle)] last:border-0">
                                  <td className="py-1.5 pr-3 font-mono">{obs.metric_name}</td>
                                  <td className="py-1.5 pr-3">{obs.baseline_value ?? "—"}</td>
                                  <td className="py-1.5 pr-3">{obs.observed_value ?? "—"}</td>
                                  <td className="py-1.5 pr-3">{obs.threshold}</td>
                                  <td className="py-1.5 font-semibold">
                                    {obs.passed ? "PASS" : "FAIL"}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </section>
                    )}

                    <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-2">
                      <h3 className="font-semibold text-sm">Execution & Approval Timeline</h3>
                      <div className="space-y-1.5 text-xs">
                        {selected.events.map((ev) => (
                          <div key={ev.id} className="border-l-2 border-blue-500 pl-2.5">
                            <span className="font-medium">{ev.event_type}</span> ·{" "}
                            <span className="text-[var(--text-muted)]">
                              {new Date(ev.created_at).toLocaleString()}
                            </span>
                            <div className="text-[var(--text-muted)]">{ev.message}</div>
                          </div>
                        ))}
                      </div>
                    </section>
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

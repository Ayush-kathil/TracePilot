"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { SeverityBadge, StatusBadge } from "@/components/ui/Badge";
import { ConfirmationDialog } from "@/components/ui/ConfirmationDialog";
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
  RemediationProposalDetail,
  RemediationProposalSummary,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

type ConfirmAction = "approve" | "reject" | "execute" | "rollback" | null;

export default function ApprovalsPage() {
  const { token, user } = useAuth();
  const [proposals, setProposals] = useState<RemediationProposalSummary[]>([]);
  const [selected, setSelected] = useState<RemediationProposalDetail | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [decisionReason, setDecisionReason] = useState("");
  const [confirmAction, setConfirmAction] = useState<ConfirmAction>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectProposal = useCallback(
    async (id: string) => {
      if (!token) return;
      try {
        setSelected(await api.getRemediationDetail(token, id));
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
        setSelected(await api.getRemediationDetail(token, targetId));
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

  const executeConfirmedAction = async () => {
    const action = confirmAction;
    setConfirmAction(null);
    if (!token || !selected || !action) return;
    setBusy(true);
    setError(null);
    try {
      if (action === "approve") {
        setSelected(await api.approveRemediation(token, selected.id, decisionReason));
        setDecisionReason("");
      } else if (action === "reject") {
        setSelected(await api.rejectRemediation(token, selected.id, decisionReason.trim()));
        setDecisionReason("");
      } else if (action === "execute") {
        await api.executeRemediation(token, selected.id);
        await selectProposal(selected.id);
      } else if (action === "rollback") {
        await api.rollbackRemediation(token, selected.id);
        await selectProposal(selected.id);
      }
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Operation '${action}' failed`);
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

  const pendingCount = proposals.filter((p) => p.status === "PENDING_APPROVAL").length;
  const approvedCount = proposals.filter((p) => p.status === "APPROVED").length;
  const succeededCount = proposals.filter((p) => p.status === "SUCCEEDED").length;
  const failedCount = proposals.filter((p) =>
    ["FAILED", "VERIFICATION_FAILED"].includes(p.status)
  ).length;

  return (
    <AppShell>
      <div className="flex flex-col gap-5">
        <PageHeader
          title="Remediation Approval & Verification"
          subtitle="Human-in-the-loop approval, controlled simulator execution, and telemetry recovery verification."
          actions={
            user && (
              <select
                aria-label="Filter proposal status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-[10px] border border-outline bg-surface px-3 py-2 text-xs text-on-surface"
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
            )
          }
        />

        {!user ? (
          <SignInPrompt feature="the Remediation Approval Centre" />
        ) : (
          <>
            <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <MetricCard label="Pending Approval" value={pendingCount} />
              <MetricCard label="Approved (Ready)" value={approvedCount} />
              <MetricCard label="Succeeded" value={succeededCount} badgeTone="healthy" />
              <MetricCard
                label="Failed / Verif. Failed"
                value={failedCount}
                badgeTone={failedCount > 0 ? "critical" : "healthy"}
              />
            </section>

            {error && <ErrorState message={error} onRetry={loadAll} />}

            {loading && proposals.length === 0 ? (
              <LoadingSkeleton rows={6} />
            ) : proposals.length === 0 ? (
              <EmptyState
                title="No remediation proposals yet"
                description="Open an incident and click Propose Remediation to generate an allowlisted proposal."
              />
            ) : (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
                <aside className="lg:col-span-4 bg-surface border border-outline rounded-2xl overflow-hidden">
                  <div className="px-4 py-3 border-b border-outline-subtle text-[13px] font-semibold text-on-surface">
                    Proposals ({proposals.length})
                  </div>
                  <div className="divide-y divide-outline-subtle max-h-[620px] overflow-y-auto">
                    {proposals.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => selectProposal(p.id)}
                        className={`w-full text-left p-3.5 text-xs space-y-1.5 hover:bg-canvas transition-colors duration-150 ${
                          selected?.id === p.id ? "bg-primary-container/50" : ""
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-on-surface truncate">
                            {p.action_name}
                          </span>
                          <StatusBadge status={p.status} />
                        </div>
                        <div className="flex items-center justify-between text-text-secondary">
                          <span className="font-mono">{p.target_service}</span>
                          <SeverityBadge severity={p.risk_category} />
                        </div>
                      </button>
                    ))}
                  </div>
                </aside>

                <div className="lg:col-span-8 space-y-4">
                  {!selected ? (
                    <EmptyState
                      title="Select a proposal"
                      description="Choose a proposal to inspect risk, approve, execute, or verify recovery."
                    />
                  ) : (
                    <>
                      <section className="bg-surface border border-outline rounded-2xl p-5 space-y-4">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <h2 className="text-lg font-semibold text-on-surface font-mono">
                              {selected.action_name} → {selected.target_service}
                            </h2>
                            <div className="flex flex-wrap items-center gap-2 mt-1.5">
                              <StatusBadge status={selected.status} />
                              <SeverityBadge severity={selected.risk_category} />
                              <span className="font-mono text-xs text-text-muted tabular-nums">
                                Score: {selected.risk_score} · Evidence: {selected.evidence_refs.length}
                              </span>
                            </div>
                          </div>
                          <Link
                            href={`/incidents/${selected.incident_id}`}
                            className="text-xs font-medium text-primary hover:underline"
                          >
                            View Incident →
                          </Link>
                        </div>

                        <p className="text-[13px] text-on-surface">{selected.expected_outcome}</p>
                        <div className="text-xs text-text-secondary space-y-1 bg-canvas p-3 rounded-[10px] border border-outline-subtle">
                          <div>
                            <strong className="text-on-surface">Risk Rationale:</strong>{" "}
                            {selected.risk_rationale}
                          </div>
                          <div>
                            <strong className="text-on-surface">Rollback Strategy:</strong>{" "}
                            {selected.rollback_strategy}
                          </div>
                        </div>

                        {selected.status === "PENDING_APPROVAL" && (
                          <div className="pt-3 border-t border-outline-subtle space-y-2.5">
                            <input
                              type="text"
                              value={decisionReason}
                              onChange={(e) => setDecisionReason(e.target.value)}
                              placeholder="Approval note or rejection reason (required for reject)..."
                              className="w-full rounded-[10px] border border-outline bg-canvas px-3 py-2 text-[13px]"
                            />
                            <div className="flex gap-2">
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => setConfirmAction("approve")}
                                className="px-4 py-2 rounded-[10px] bg-healthy text-on-primary text-xs font-medium disabled:opacity-50"
                              >
                                Approve Proposal
                              </button>
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => {
                                  if (!decisionReason.trim()) {
                                    setError("Please enter a rejection reason before rejecting.");
                                    return;
                                  }
                                  setConfirmAction("reject");
                                }}
                                className="px-4 py-2 rounded-[10px] bg-critical text-on-critical text-xs font-medium disabled:opacity-50"
                              >
                                Reject Proposal
                              </button>
                            </div>
                          </div>
                        )}

                        {selected.status === "APPROVED" && (
                          <div className="pt-3 border-t border-outline-subtle">
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => setConfirmAction("execute")}
                              className="px-4 py-2 rounded-[10px] bg-primary text-on-primary text-xs font-medium hover:bg-primary-hover disabled:opacity-50"
                            >
                              {busy ? "Executing..." : "Execute on Simulator"}
                            </button>
                          </div>
                        )}

                        {(selected.status === "SUCCEEDED" ||
                          selected.status === "VERIFICATION_FAILED") && (
                          <div className="pt-3 border-t border-outline-subtle flex flex-wrap gap-2">
                            <button
                              type="button"
                              disabled={busy}
                              onClick={handleVerify}
                              className="px-4 py-2 rounded-[10px] bg-primary text-on-primary text-xs font-medium hover:bg-primary-hover disabled:opacity-50"
                            >
                              Verify Recovery
                            </button>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => setConfirmAction("rollback")}
                              className="px-4 py-2 rounded-[10px] border border-outline bg-surface text-xs font-medium text-on-surface hover:bg-surface-secondary"
                            >
                              Rollback Execution
                            </button>
                          </div>
                        )}
                      </section>

                      {selected.latest_verification && (
                        <section className="bg-surface border border-outline rounded-2xl p-5 space-y-3">
                          <div className="flex items-center justify-between">
                            <h3 className="text-[15px] font-semibold text-on-surface">
                              Recovery Verification
                            </h3>
                            <StatusBadge status={selected.latest_verification.status} />
                          </div>
                          <p className="text-[13px] text-text-secondary">
                            {selected.latest_verification.evaluation_summary}
                          </p>
                          <div className="overflow-x-auto">
                            <table className="w-full text-xs text-left border-collapse">
                              <thead>
                                <tr className="bg-surface-secondary border-b border-outline">
                                  <th className="px-3 py-2 font-medium text-text-secondary">
                                    Metric
                                  </th>
                                  <th className="px-3 py-2 font-medium text-text-secondary text-right">
                                    Baseline
                                  </th>
                                  <th className="px-3 py-2 font-medium text-text-secondary text-right">
                                    Observed
                                  </th>
                                  <th className="px-3 py-2 font-medium text-text-secondary text-right">
                                    Threshold
                                  </th>
                                  <th className="px-3 py-2 font-medium text-text-secondary text-right">
                                    Result
                                  </th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-outline-subtle">
                                {selected.latest_verification.observations.map((obs) => (
                                  <tr key={obs.id}>
                                    <td className="px-3 py-2 font-mono">{obs.metric_name}</td>
                                    <td className="px-3 py-2 text-right font-mono tabular-nums">
                                      {obs.baseline_value ?? "—"}
                                    </td>
                                    <td className="px-3 py-2 text-right font-mono tabular-nums">
                                      {obs.observed_value ?? "—"}
                                    </td>
                                    <td className="px-3 py-2 text-right font-mono tabular-nums">
                                      {obs.threshold}
                                    </td>
                                    <td className="px-3 py-2 text-right">
                                      <StatusBadge status={obs.passed ? "OK" : "FAILED"} />
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </section>
                      )}

                      <section className="bg-surface border border-outline rounded-2xl p-5 space-y-2.5">
                        <h3 className="text-[15px] font-semibold text-on-surface">
                          Execution & Approval Timeline
                        </h3>
                        <div className="space-y-2 text-xs">
                          {selected.events.map((ev) => (
                            <div key={ev.id} className="border-l-2 border-primary pl-3 py-0.5">
                              <span className="font-medium text-on-surface">{ev.event_type}</span> ·{" "}
                              <span className="font-mono text-text-muted tabular-nums">
                                {new Date(ev.created_at).toLocaleString()}
                              </span>
                              <div className="text-text-secondary">{ev.message}</div>
                            </div>
                          ))}
                        </div>
                      </section>
                    </>
                  )}
                </div>
              </div>
            )}
          </>
        )}

        <ConfirmationDialog
          open={confirmAction !== null}
          title={
            confirmAction === "approve"
              ? "Approve Remediation Proposal"
              : confirmAction === "reject"
              ? "Reject Remediation Proposal"
              : confirmAction === "execute"
              ? "Execute Remediation on Simulator"
              : "Rollback Remediation Execution"
          }
          description={
            selected
              ? `Confirm ${confirmAction} for '${selected.action_name}' on '${selected.target_service}'.`
              : ""
          }
          confirmLabel="Confirm"
          tone={confirmAction === "reject" || confirmAction === "rollback" ? "critical" : "primary"}
          onConfirm={executeConfirmedAction}
          onCancel={() => setConfirmAction(null)}
        />
      </div>
    </AppShell>
  );
}

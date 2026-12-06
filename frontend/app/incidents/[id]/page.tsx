"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { AppShell } from "@/components/AppShell";
import { SeverityBadge, SimulatedBadge, StatusBadge } from "@/components/ui/Badge";
import { ConfirmationDialog } from "@/components/ui/ConfirmationDialog";
import { ErrorState, LoadingSkeleton, SignInPrompt } from "@/components/ui/StateViews";
import {
  api,
  ApiError,
  IncidentDetail,
  InvestigationSummary,
  RemediationProposalSummary,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function IncidentDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const incidentId = params?.id;
  const { token, user } = useAuth();

  const [incident, setIncident] = useState<IncidentDetail | null>(null);
  const [investigations, setInvestigations] = useState<InvestigationSummary[]>([]);
  const [remediations, setRemediations] = useState<RemediationProposalSummary[]>([]);
  const [noteText, setNoteText] = useState("");
  const [resolutionText, setResolutionText] = useState("");
  const [investigating, setInvestigating] = useState(false);
  const [proposing, setProposing] = useState(false);
  const [confirmCloseOpen, setConfirmCloseOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadDetail = useCallback(async () => {
    if (!token || !incidentId) return;
    setLoading(true);
    setError(null);
    try {
      const [detail, invRes, remRes] = await Promise.all([
        api.getIncidentDetail(token, incidentId),
        api.listInvestigations(token, incidentId),
        api.listRemediations(token, incidentId),
      ]);
      setIncident(detail);
      setInvestigations(invRes.items);
      setRemediations(remRes.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load incident");
    } finally {
      setLoading(false);
    }
  }, [token, incidentId]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handleStartInvestigation = async () => {
    if (!token || !incident) return;
    setInvestigating(true);
    setError(null);
    try {
      const inv = await api.startInvestigation(token, incident.id);
      router.push(`/investigation?id=${encodeURIComponent(inv.id)}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to start investigation");
    } finally {
      setInvestigating(false);
    }
  };

  const handleProposeRemediation = async () => {
    if (!token || !incident) return;
    setProposing(true);
    setError(null);
    try {
      const prop = await api.createRemediation(token, incident.id);
      router.push(`/approvals?id=${encodeURIComponent(prop.id)}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to propose remediation");
    } finally {
      setProposing(false);
    }
  };

  const handleAcknowledge = async () => {
    if (!token || !incident) return;
    try {
      setIncident(await api.acknowledgeIncident(token, incident.id));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Acknowledge failed");
    }
  };

  const handleInvestigateStatus = async () => {
    if (!token || !incident) return;
    try {
      setIncident(
        await api.updateIncidentStatus(token, incident.id, "INVESTIGATING", "Started investigation")
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Status update failed");
    }
  };

  const handleResolve = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !incident || resolutionText.trim().length < 5) return;
    try {
      setIncident(await api.resolveIncident(token, incident.id, resolutionText.trim()));
      setResolutionText("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Resolve failed");
    }
  };

  const handleCloseConfirmed = async () => {
    setConfirmCloseOpen(false);
    if (!token || !incident) return;
    try {
      setIncident(await api.closeIncident(token, incident.id));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Close failed");
    }
  };

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !incident || !noteText.trim()) return;
    try {
      await api.addIncidentNote(token, incident.id, noteText.trim());
      setNoteText("");
      await loadDetail();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Adding note failed");
    }
  };

  return (
    <AppShell>
      <div className="flex flex-col gap-5">
        <div>
          <Link href="/incidents" className="text-xs font-medium text-primary hover:underline">
            ← Back to Incidents
          </Link>
        </div>

        {!user ? (
          <SignInPrompt feature="Incident Details" />
        ) : (
          <>
            {error && <ErrorState message={error} onRetry={loadDetail} />}

            {loading || !incident ? (
              <LoadingSkeleton rows={6} />
            ) : (
              <>
                <header className="bg-surface border border-outline rounded-2xl p-5 space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h1 className="text-xl font-semibold text-on-surface">{incident.title}</h1>
                      <p className="text-xs text-text-muted font-mono mt-1">
                        ID: {incident.id} · Service: {incident.service_name} · Signal:{" "}
                        {incident.signal_name}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      {incident.is_simulated && <SimulatedBadge />}
                      <SeverityBadge severity={incident.severity} />
                      <StatusBadge status={incident.status} />
                    </div>
                  </div>

                  {incident.description && (
                    <p className="text-[13px] text-text-secondary">{incident.description}</p>
                  )}

                  <div className="pt-3 border-t border-outline-subtle flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={handleStartInvestigation}
                      disabled={investigating}
                      className="px-3.5 py-2 rounded-[10px] bg-primary text-on-primary text-xs font-medium hover:bg-primary-hover disabled:opacity-50"
                    >
                      {investigating ? "Investigating..." : "Investigate Incident"}
                    </button>
                    <button
                      type="button"
                      onClick={handleProposeRemediation}
                      disabled={proposing}
                      className="px-3.5 py-2 rounded-[10px] border border-outline bg-surface text-xs font-medium text-on-surface hover:bg-surface-secondary disabled:opacity-50"
                    >
                      {proposing ? "Generating Proposal..." : "Propose Remediation"}
                    </button>
                    {incident.status === "OPEN" && (
                      <button
                        type="button"
                        onClick={handleAcknowledge}
                        className="px-3.5 py-2 rounded-[10px] border border-outline bg-surface text-xs font-medium text-on-surface hover:bg-surface-secondary"
                      >
                        Acknowledge Incident
                      </button>
                    )}
                    {(incident.status === "OPEN" || incident.status === "ACKNOWLEDGED") && (
                      <button
                        type="button"
                        onClick={handleInvestigateStatus}
                        className="px-3.5 py-2 rounded-[10px] border border-outline bg-surface text-xs font-medium text-on-surface hover:bg-surface-secondary"
                      >
                        Mark Investigating
                      </button>
                    )}
                    {incident.status === "RESOLVED" && (
                      <button
                        type="button"
                        onClick={() => setConfirmCloseOpen(true)}
                        className="px-3.5 py-2 rounded-[10px] bg-on-surface text-surface text-xs font-medium"
                      >
                        Close Incident
                      </button>
                    )}
                  </div>

                  {incident.status !== "RESOLVED" && incident.status !== "CLOSED" && (
                    <form onSubmit={handleResolve} className="pt-3 flex flex-wrap gap-2">
                      <input
                        type="text"
                        required
                        minLength={5}
                        value={resolutionText}
                        onChange={(e) => setResolutionText(e.target.value)}
                        placeholder="Resolution summary (required to resolve)..."
                        className="flex-1 min-w-[240px] rounded-[10px] border border-outline bg-canvas px-3 py-2 text-[13px]"
                      />
                      <button
                        type="submit"
                        className="px-3.5 py-2 rounded-[10px] bg-healthy text-on-primary text-xs font-medium"
                      >
                        Resolve Incident
                      </button>
                    </form>
                  )}
                </header>

                {/* Investigations & Remediation Proposals */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <section className="bg-surface border border-outline rounded-2xl p-4 space-y-3">
                    <h2 className="text-[15px] font-semibold text-on-surface">
                      Investigations ({investigations.length})
                    </h2>
                    {investigations.length === 0 ? (
                      <p className="text-xs text-text-secondary">
                        No investigations run yet. Click Investigate Incident above.
                      </p>
                    ) : (
                      <div className="space-y-2 text-xs">
                        {investigations.map((inv) => (
                          <div
                            key={inv.id}
                            className="p-3 rounded-[10px] border border-outline-subtle flex items-center justify-between gap-2"
                          >
                            <div className="min-w-0">
                              <div className="flex items-center gap-2">
                                <StatusBadge status={inv.status} />
                                <span className="font-mono text-text-muted">{inv.mode}</span>
                              </div>
                              <p className="mt-1 text-text-secondary truncate">
                                {inv.summary || inv.id}
                              </p>
                            </div>
                            <Link
                              href={`/investigation?id=${encodeURIComponent(inv.id)}`}
                              className="text-primary hover:underline font-medium shrink-0"
                            >
                              Workspace →
                            </Link>
                          </div>
                        ))}
                      </div>
                    )}
                  </section>

                  <section className="bg-surface border border-outline rounded-2xl p-4 space-y-3">
                    <h2 className="text-[15px] font-semibold text-on-surface">
                      Remediation Proposals ({remediations.length})
                    </h2>
                    {remediations.length === 0 ? (
                      <p className="text-xs text-text-secondary">
                        No remediation proposals yet. Click Propose Remediation above.
                      </p>
                    ) : (
                      <div className="space-y-2 text-xs">
                        {remediations.map((rem) => (
                          <div
                            key={rem.id}
                            className="p-3 rounded-[10px] border border-outline-subtle flex items-center justify-between gap-2"
                          >
                            <div className="min-w-0">
                              <div className="flex items-center gap-2">
                                <span className="font-mono font-semibold">{rem.action_name}</span>
                                <StatusBadge status={rem.status} />
                              </div>
                              <p className="mt-1 text-text-secondary">
                                Risk: {rem.risk_category} ({rem.risk_score})
                              </p>
                            </div>
                            <Link
                              href={`/approvals?id=${encodeURIComponent(rem.id)}`}
                              className="text-primary hover:underline font-medium shrink-0"
                            >
                              Approvals →
                            </Link>
                          </div>
                        ))}
                      </div>
                    )}
                  </section>
                </div>

                {/* Correlated Anomalies */}
                <section className="bg-surface border border-outline rounded-2xl p-4 space-y-3">
                  <h2 className="text-[15px] font-semibold text-on-surface">
                    Correlated Anomalies ({incident.anomalies.length})
                  </h2>
                  {incident.anomalies.length === 0 ? (
                    <p className="text-xs text-text-secondary">No anomalies linked.</p>
                  ) : (
                    <div className="space-y-2 text-xs">
                      {incident.anomalies.map((a) => (
                        <div
                          key={a.id}
                          className="p-3 rounded-[10px] border border-outline-subtle space-y-1"
                        >
                          <div className="flex flex-wrap justify-between gap-2 font-medium">
                            <span className="font-mono">
                              {a.detector_type} · {a.metric_name}
                            </span>
                            <span className="font-mono tabular-nums">
                              Observed {a.observed_value} vs Expected {a.expected_value}
                            </span>
                          </div>
                          <p className="text-text-secondary">{a.confidence_rationale}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </section>

                {/* Notes + Timeline */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <section className="bg-surface border border-outline rounded-2xl p-4 space-y-3">
                    <h2 className="text-[15px] font-semibold text-on-surface">
                      Investigation Notes
                    </h2>
                    <form onSubmit={handleAddNote} className="flex gap-2">
                      <input
                        type="text"
                        value={noteText}
                        onChange={(e) => setNoteText(e.target.value)}
                        placeholder="Add investigation note..."
                        className="flex-1 rounded-[10px] border border-outline bg-canvas px-3 py-1.5 text-[13px]"
                      />
                      <button
                        type="submit"
                        className="px-3.5 py-1.5 rounded-[10px] bg-primary text-on-primary text-xs font-medium"
                      >
                        Add Note
                      </button>
                    </form>
                    <div className="space-y-2 text-xs">
                      {incident.notes.map((n) => (
                        <div key={n.id} className="p-3 rounded-[10px] border border-outline-subtle">
                          <div className="font-medium text-on-surface">
                            {n.author_email} ·{" "}
                            <span className="font-mono text-text-muted">
                              {new Date(n.created_at).toLocaleString()}
                            </span>
                          </div>
                          <p className="mt-1 text-text-secondary">{n.content}</p>
                        </div>
                      ))}
                    </div>
                  </section>

                  <section className="bg-surface border border-outline rounded-2xl p-4 space-y-3">
                    <h2 className="text-[15px] font-semibold text-on-surface">Incident Timeline</h2>
                    <div className="space-y-2 text-xs">
                      {incident.events.map((ev) => (
                        <div
                          key={ev.id}
                          className="border-l-2 border-primary pl-3 py-0.5 space-y-0.5"
                        >
                          <div className="flex justify-between font-medium">
                            <span>{ev.event_type}</span>
                            <span className="font-mono text-text-muted tabular-nums">
                              {new Date(ev.created_at).toLocaleString()}
                            </span>
                          </div>
                          <p className="text-text-secondary">{ev.message}</p>
                        </div>
                      ))}
                    </div>
                  </section>
                </div>
              </>
            )}
          </>
        )}

        <ConfirmationDialog
          open={confirmCloseOpen}
          title="Close Incident Permanently"
          description="Closing this incident marks its lifecycle as terminal. Are you sure?"
          confirmLabel="Close Incident"
          tone="critical"
          onConfirm={handleCloseConfirmed}
          onCancel={() => setConfirmCloseOpen(false)}
        />
      </div>
    </AppShell>
  );
}

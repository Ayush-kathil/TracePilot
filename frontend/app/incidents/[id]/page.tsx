"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { AppShell } from "@/components/AppShell";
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
  const [investigating, setInvestigating] = useState(false);
  const [proposing, setProposing] = useState(false);
  const [noteText, setNoteText] = useState("");
  const [resolutionText, setResolutionText] = useState("");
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
      const updated = await api.acknowledgeIncident(token, incident.id);
      setIncident(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Acknowledge failed");
    }
  };

  const handleInvestigate = async () => {
    if (!token || !incident) return;
    try {
      const updated = await api.updateIncidentStatus(
        token,
        incident.id,
        "INVESTIGATING",
        "Started investigation"
      );
      setIncident(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Status update failed");
    }
  };

  const handleResolve = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !incident || resolutionText.trim().length < 5) return;
    try {
      const updated = await api.resolveIncident(token, incident.id, resolutionText.trim());
      setIncident(updated);
      setResolutionText("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Resolve failed");
    }
  };

  const handleClose = async () => {
    if (!token || !incident) return;
    if (!window.confirm("Permanently close this incident?")) return;
    try {
      const updated = await api.closeIncident(token, incident.id);
      setIncident(updated);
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
      <div className="max-w-6xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <Link href="/incidents" className="text-sm text-blue-600 hover:underline">
            ← Back to Incident Management
          </Link>
        </div>

        {!user ? (
          <p className="text-sm">
            Please{" "}
            <Link href="/login" className="text-blue-600 hover:underline">
              sign in
            </Link>{" "}
            to view incident details.
          </p>
        ) : error ? (
          <div className="rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        ) : loading || !incident ? (
          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-center text-sm text-[var(--text-muted)]">
            Loading incident details...
          </div>
        ) : (
          <>
            <header className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h1 className="text-xl font-semibold">{incident.title}</h1>
                  <p className="text-xs text-[var(--text-muted)] font-mono mt-1">
                    ID: {incident.id} · Service: {incident.service_name} · Signal:{" "}
                    {incident.signal_name}
                  </p>
                </div>
                <div className="flex items-center gap-2 text-xs font-semibold">
                  <span className="px-2.5 py-1 rounded bg-slate-200 dark:bg-slate-800">
                    {incident.severity}
                  </span>
                  <span className="px-2.5 py-1 rounded bg-blue-100 text-blue-800">
                    {incident.status}
                  </span>
                </div>
              </div>
              <p className="text-sm text-[var(--text-muted)]">{incident.description}</p>

              {/* Lifecycle Action Controls */}
              <div className="pt-3 border-t border-[var(--border-subtle)] flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={handleStartInvestigation}
                  disabled={investigating}
                  className="px-3 py-1.5 rounded-md bg-indigo-600 text-white text-xs font-medium hover:bg-indigo-700 disabled:opacity-50"
                >
                  {investigating ? "Investigating..." : "Investigate Incident"}
                </button>
                <button
                  type="button"
                  onClick={handleProposeRemediation}
                  disabled={proposing}
                  className="px-3 py-1.5 rounded-md bg-amber-600 text-white text-xs font-medium hover:bg-amber-700 disabled:opacity-50"
                >
                  {proposing ? "Generating Proposal..." : "Propose Remediation"}
                </button>
                {incident.status === "OPEN" && (
                  <button
                    type="button"
                    onClick={handleAcknowledge}
                    className="px-3 py-1.5 rounded-md bg-blue-600 text-white text-xs font-medium hover:bg-blue-700"
                  >
                    Acknowledge
                  </button>
                )}
                {(incident.status === "OPEN" || incident.status === "ACKNOWLEDGED") && (
                  <button
                    type="button"
                    onClick={handleInvestigate}
                    className="px-3 py-1.5 rounded-md border border-[var(--border-subtle)] text-xs font-medium"
                  >
                    Start Investigating
                  </button>
                )}
                {incident.status === "RESOLVED" && (
                  <button
                    type="button"
                    onClick={handleClose}
                    className="px-3 py-1.5 rounded-md bg-slate-800 text-white text-xs font-medium"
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
                    className="flex-1 min-w-[240px] rounded-md border border-[var(--border-subtle)] bg-transparent px-3 py-1.5 text-sm"
                  />
                  <button
                    type="submit"
                    className="px-3 py-1.5 rounded-md bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700"
                  >
                    Resolve Incident
                  </button>
                </form>
              )}
            </header>

            <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
              <h2 className="font-semibold text-sm mb-3">
                Investigations ({investigations.length})
              </h2>
              {investigations.length === 0 ? (
                <p className="text-xs text-[var(--text-muted)]">
                  No investigations run yet. Click &ldquo;Investigate Incident&rdquo; above to launch the bounded RCA workflow.
                </p>
              ) : (
                <div className="space-y-2 text-xs">
                  {investigations.map((inv) => (
                    <div
                      key={inv.id}
                      className="p-3 rounded border border-[var(--border-subtle)] flex flex-wrap items-center justify-between gap-2"
                    >
                      <div>
                        <span className="font-semibold">{inv.status}</span> · {inv.mode} ·{" "}
                        {inv.summary || "Pending summary"}
                      </div>
                      <Link
                        href={`/investigation?id=${encodeURIComponent(inv.id)}`}
                        className="text-blue-600 hover:underline font-medium"
                      >
                        Open Workspace →
                      </Link>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
              <h2 className="font-semibold text-sm mb-3">
                Remediation Proposals ({remediations.length})
              </h2>
              {remediations.length === 0 ? (
                <p className="text-xs text-[var(--text-muted)]">
                  No remediation proposals yet. Click &ldquo;Propose Remediation&rdquo; above.
                </p>
              ) : (
                <div className="space-y-2 text-xs">
                  {remediations.map((rem) => (
                    <div
                      key={rem.id}
                      className="p-3 rounded border border-[var(--border-subtle)] flex flex-wrap items-center justify-between gap-2"
                    >
                      <div>
                        <span className="font-semibold">{rem.action_name}</span> · {rem.status} ·
                        Risk: {rem.risk_category} ({rem.risk_score})
                      </div>
                      <Link
                        href={`/approvals?id=${encodeURIComponent(rem.id)}`}
                        className="text-blue-600 hover:underline font-medium"
                      >
                        Open Approval Centre →
                      </Link>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
              <h2 className="font-semibold text-sm mb-3">
                Correlated Anomalies ({incident.anomalies.length})
              </h2>
              {incident.anomalies.length === 0 ? (
                <p className="text-sm text-[var(--text-muted)]">No anomalies linked.</p>
              ) : (
                <div className="space-y-2 text-xs">
                  {incident.anomalies.map((a) => (
                    <div
                      key={a.id}
                      className="p-3 rounded border border-[var(--border-subtle)] space-y-1"
                    >
                      <div className="flex justify-between font-medium">
                        <span>
                          {a.detector_type} · {a.metric_name}
                        </span>
                        <span>
                          Observed {a.observed_value} vs Expected {a.expected_value} ({a.severity})
                        </span>
                      </div>
                      <p className="text-[var(--text-muted)]">{a.confidence_rationale}</p>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-3">
                <h2 className="font-semibold text-sm">Investigation Notes</h2>
                <form onSubmit={handleAddNote} className="flex gap-2">
                  <input
                    type="text"
                    value={noteText}
                    onChange={(e) => setNoteText(e.target.value)}
                    placeholder="Add investigation note..."
                    className="flex-1 rounded-md border border-[var(--border-subtle)] bg-transparent px-3 py-1.5 text-sm"
                  />
                  <button
                    type="submit"
                    className="px-3 py-1.5 rounded-md bg-blue-600 text-white text-xs font-medium"
                  >
                    Add Note
                  </button>
                </form>
                <div className="space-y-2 text-xs">
                  {incident.notes.map((n) => (
                    <div key={n.id} className="p-2.5 rounded border border-[var(--border-subtle)]">
                      <div className="font-medium">
                        {n.author_email} · {new Date(n.created_at).toLocaleString()}
                      </div>
                      <p className="mt-1">{n.content}</p>
                    </div>
                  ))}
                </div>
              </section>

              <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-3">
                <h2 className="font-semibold text-sm">Incident Timeline</h2>
                <div className="space-y-2 text-xs">
                  {incident.events.map((ev) => (
                    <div key={ev.id} className="p-2.5 rounded border border-[var(--border-subtle)]">
                      <div className="flex justify-between font-medium">
                        <span>{ev.event_type}</span>
                        <span className="text-[var(--text-muted)]">
                          {new Date(ev.created_at).toLocaleString()}
                        </span>
                      </div>
                      <p className="mt-1 text-[var(--text-muted)]">{ev.message}</p>
                    </div>
                  ))}
                </div>
              </section>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}

"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Play } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SeverityBadge, SimulatedBadge, StatusBadge } from "@/components/ui/Badge";
import { PageHeader } from "@/components/ui/PageHeader";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  SignInPrompt,
} from "@/components/ui/StateViews";
import { AnomalyItem, api, ApiError, DetectionRuleItem } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function AnomaliesPage() {
  const { token, user } = useAuth();
  const [anomalies, setAnomalies] = useState<AnomalyItem[]>([]);
  const [rules, setRules] = useState<DetectionRuleItem[]>([]);
  const [tab, setTab] = useState<"anomalies" | "rules">("anomalies");
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const [anomRes, ruleRes] = await Promise.all([
        api.listDetections(token, { limit: 50 }),
        api.listDetectionRules(token),
      ]);
      setAnomalies(anomRes.items);
      setRules(ruleRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load anomaly data");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleRunDetection = async () => {
    if (!token) return;
    setRunning(true);
    setError(null);
    try {
      await api.runDetection(token, true);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Detection run failed");
    } finally {
      setRunning(false);
    }
  };

  const handleToggleRule = async (rule: DetectionRuleItem) => {
    if (!token) return;
    setError(null);
    try {
      await api.updateDetectionRule(token, rule.id, !rule.enabled);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update rule");
    }
  };

  return (
    <AppShell>
      <div className="flex flex-col gap-5">
        <PageHeader
          title="Anomalies & Detection Rules"
          subtitle="Inspect statistical and threshold detections and manage persistent rule configurations."
          actions={
            user && (
              <button
                type="button"
                onClick={handleRunDetection}
                disabled={running}
                className="inline-flex items-center gap-2 px-3.5 py-2 rounded-[10px] bg-primary text-on-primary text-xs font-medium hover:bg-primary-hover disabled:opacity-50"
              >
                <Play className="w-3.5 h-3.5" />
                {running ? "Evaluating..." : "Run Detection"}
              </button>
            )
          }
        />

        {!user ? (
          <SignInPrompt feature="Anomaly Detection" />
        ) : (
          <>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setTab("anomalies")}
                className={`px-3 py-1.5 rounded-[10px] text-xs font-medium ${
                  tab === "anomalies"
                    ? "bg-primary text-on-primary"
                    : "bg-surface border border-outline text-on-surface"
                }`}
              >
                Detected Anomalies ({anomalies.length})
              </button>
              <button
                type="button"
                onClick={() => setTab("rules")}
                className={`px-3 py-1.5 rounded-[10px] text-xs font-medium ${
                  tab === "rules"
                    ? "bg-primary text-on-primary"
                    : "bg-surface border border-outline text-on-surface"
                }`}
              >
                Detection Rules ({rules.length})
              </button>
            </div>

            {error && <ErrorState message={error} onRetry={loadData} />}

            {loading ? (
              <LoadingSkeleton rows={6} />
            ) : tab === "anomalies" ? (
              anomalies.length === 0 ? (
                <EmptyState
                  title="No anomalies detected"
                  description="Ingest telemetry or trigger a simulator scenario and run detection."
                />
              ) : (
                <section className="bg-surface border border-outline rounded-2xl overflow-x-auto">
                  <table className="w-full min-w-[760px] text-left border-collapse">
                    <thead>
                      <tr className="bg-surface-secondary border-b border-outline">
                        <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                          Detector
                        </th>
                        <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                          Service
                        </th>
                        <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                          Metric
                        </th>
                        <th className="px-4 py-2.5 text-xs font-medium text-text-secondary text-right">
                          Observed / Expected
                        </th>
                        <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                          Severity
                        </th>
                        <th className="px-4 py-2.5 text-xs font-medium text-text-secondary text-right">
                          Confidence
                        </th>
                        <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                          Incident
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-outline-subtle">
                      {anomalies.map((a) => (
                        <tr key={a.id} className="hover:bg-canvas transition-colors duration-150">
                          <td className="px-4 py-3 font-mono text-xs text-on-surface">
                            {a.detector_type}
                          </td>
                          <td className="px-4 py-3 font-mono text-xs text-text-secondary">
                            {a.service_name} {a.is_simulated && <SimulatedBadge />}
                          </td>
                          <td className="px-4 py-3 font-mono text-xs text-text-secondary">
                            {a.metric_name}
                          </td>
                          <td className="px-4 py-3 text-right font-mono text-xs tabular-nums">
                            {a.observed_value} / {a.expected_value}
                          </td>
                          <td className="px-4 py-3">
                            <SeverityBadge severity={a.severity} />
                          </td>
                          <td className="px-4 py-3 text-right font-mono text-xs tabular-nums">
                            {a.confidence !== null ? `${Math.round(a.confidence * 100)}%` : "—"}
                          </td>
                          <td className="px-4 py-3 text-xs">
                            {a.incident_id ? (
                              <Link
                                href={`/incidents/${a.incident_id}`}
                                className="text-primary hover:underline font-medium"
                              >
                                View Incident
                              </Link>
                            ) : (
                              "—"
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </section>
              )
            ) : (
              <section className="bg-surface border border-outline rounded-2xl overflow-x-auto">
                <table className="w-full min-w-[700px] text-left border-collapse">
                  <thead>
                    <tr className="bg-surface-secondary border-b border-outline">
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">Rule</th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                        Detector
                      </th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">Metric</th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">Status</th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-outline-subtle">
                    {rules.map((r) => (
                      <tr key={r.id}>
                        <td className="px-4 py-3 text-[13px] font-medium text-on-surface">
                          {r.name}
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-text-secondary">
                          {r.detector_type}
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-text-secondary">
                          {r.metric_name}
                        </td>
                        <td className="px-4 py-3">
                          <StatusBadge status={r.enabled ? "OK" : "PAUSED"} />
                        </td>
                        <td className="px-4 py-3">
                          <button
                            type="button"
                            onClick={() => handleToggleRule(r)}
                            className="text-xs font-medium text-primary hover:underline"
                          >
                            {r.enabled ? "Disable" : "Enable"}
                          </button>
                        </td>
                      </tr>
                    ))}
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

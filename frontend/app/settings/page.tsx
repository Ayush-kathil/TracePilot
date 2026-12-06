"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/ui/Badge";
import { ConfirmationDialog } from "@/components/ui/ConfirmationDialog";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorState, LoadingSkeleton, SignInPrompt } from "@/components/ui/StateViews";
import {
  api,
  ApiError,
  DetectionRuleItem,
  RemediationPolicyItem,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function SettingsPage() {
  const { token, user } = useAuth();
  const [rules, setRules] = useState<DetectionRuleItem[]>([]);
  const [policies, setPolicies] = useState<RemediationPolicyItem[]>([]);
  const [retentionHours, setRetentionHours] = useState(168);
  const [confirmPurge, setConfirmPurge] = useState(false);
  const [purgeResult, setPurgeResult] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadSettings = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const [r, p] = await Promise.all([
        api.listDetectionRules(token),
        api.listRemediationPolicies(token),
      ]);
      setRules(r);
      setPolicies(p);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load settings");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const handleTogglePolicy = async (pol: RemediationPolicyItem) => {
    if (!token) return;
    setError(null);
    try {
      await api.updateRemediationPolicy(token, pol.id, { enabled: !pol.enabled });
      await loadSettings();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update policy");
    }
  };

  const handlePurgeConfirmed = async () => {
    setConfirmPurge(false);
    if (!token) return;
    setError(null);
    try {
      const res = await api.purgeRetention(token, retentionHours);
      setPurgeResult(
        `Purged ${res.deleted_logs} logs, ${res.deleted_metrics} metrics, ${res.deleted_spans} spans older than ${res.retention_hours}h.`
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Retention purge failed");
    }
  };

  return (
    <AppShell>
      <div className="flex flex-col gap-5">
        <PageHeader
          title="Settings"
          subtitle="Manage profile context, detection rules, remediation policies, and telemetry retention."
        />

        {!user ? (
          <SignInPrompt feature="System Settings" />
        ) : (
          <>
            {error && <ErrorState message={error} onRetry={loadSettings} />}

            {/* Profile & Authentication */}
            <section className="bg-surface border border-outline rounded-2xl p-5 space-y-2">
              <h2 className="text-[15px] font-semibold text-on-surface">
                Profile & Authentication
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs pt-2">
                <div>
                  <span className="text-text-muted block">Full Name</span>
                  <span className="font-medium text-on-surface">{user.full_name}</span>
                </div>
                <div>
                  <span className="text-text-muted block">Email</span>
                  <span className="font-mono text-on-surface">{user.email}</span>
                </div>
                <div>
                  <span className="text-text-muted block">Assigned Roles</span>
                  <span className="font-mono text-on-surface">{user.roles.join(", ")}</span>
                </div>
              </div>
            </section>

            {/* Telemetry Retention */}
            <section className="bg-surface border border-outline rounded-2xl p-5 space-y-3">
              <h2 className="text-[15px] font-semibold text-on-surface">Telemetry Retention</h2>
              <p className="text-[13px] text-text-secondary">
                Purge persisted logs, metrics, and trace spans older than the specified retention window.
              </p>
              <div className="flex flex-wrap items-center gap-3">
                <input
                  type="number"
                  min={1}
                  max={8760}
                  value={retentionHours}
                  onChange={(e) => setRetentionHours(Number(e.target.value) || 168)}
                  className="w-32 rounded-[10px] border border-outline bg-canvas px-3 py-1.5 text-xs font-mono"
                />
                <span className="text-xs text-text-muted">hours</span>
                <button
                  type="button"
                  onClick={() => setConfirmPurge(true)}
                  className="px-3.5 py-2 rounded-[10px] bg-critical text-on-critical text-xs font-medium"
                >
                  Run Retention Purge
                </button>
              </div>
              {purgeResult && (
                <p className="text-xs text-on-healthy-container bg-healthy-container px-3 py-2 rounded-[10px]">
                  {purgeResult}
                </p>
              )}
            </section>

            {loading ? (
              <LoadingSkeleton rows={5} />
            ) : (
              <>
                {/* Remediation Policies */}
                <section className="bg-surface border border-outline rounded-2xl overflow-x-auto">
                  <div className="px-4 py-3 border-b border-outline-subtle text-[13px] font-semibold text-on-surface">
                    Remediation Policies ({policies.length})
                  </div>
                  <table className="w-full min-w-[640px] text-left border-collapse">
                    <thead>
                      <tr className="bg-surface-secondary border-b border-outline">
                        <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                          Action
                        </th>
                        <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                          Allowed Roles
                        </th>
                        <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                          Approval Required
                        </th>
                        <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                          Status
                        </th>
                        <th className="px-4 py-2.5 text-xs font-medium text-text-secondary text-right">
                          Toggle
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-outline-subtle">
                      {policies.map((pol) => (
                        <tr key={pol.id}>
                          <td className="px-4 py-3 font-mono text-xs font-medium">
                            {pol.action_name}
                          </td>
                          <td className="px-4 py-3 font-mono text-xs text-text-secondary">
                            {pol.allowed_roles.join(", ")}
                          </td>
                          <td className="px-4 py-3 text-xs">
                            {pol.require_approval ? "Yes" : "No"}
                          </td>
                          <td className="px-4 py-3">
                            <StatusBadge status={pol.enabled ? "OK" : "DISABLED"} />
                          </td>
                          <td className="px-4 py-3 text-right">
                            <button
                              type="button"
                              onClick={() => handleTogglePolicy(pol)}
                              className="text-xs font-medium text-primary hover:underline"
                            >
                              {pol.enabled ? "Disable" : "Enable"}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </section>

                {/* Detection Rules Summary */}
                <section className="bg-surface border border-outline rounded-2xl p-5 space-y-2">
                  <h2 className="text-[15px] font-semibold text-on-surface">
                    Active Detection Rules ({rules.filter((r) => r.enabled).length} / {rules.length})
                  </h2>
                  <p className="text-xs text-text-secondary">
                    Manage individual rule thresholds and enable/disable toggles in the Anomalies view.
                  </p>
                </section>
              </>
            )}
          </>
        )}

        <ConfirmationDialog
          open={confirmPurge}
          title="Confirm Telemetry Retention Purge"
          description={`Delete logs, metrics, and trace spans older than ${retentionHours} hours?`}
          confirmLabel="Purge Telemetry"
          tone="critical"
          onConfirm={handlePurgeConfirmed}
          onCancel={() => setConfirmPurge(false)}
        />
      </div>
    </AppShell>
  );
}

"use client";

import React from "react";

const SEVERITY_STYLES: Record<string, { bg: string; text: string; dot: string }> = {
  CRITICAL: {
    bg: "bg-critical-container",
    text: "text-on-critical-container",
    dot: "bg-critical",
  },
  HIGH: {
    bg: "bg-high-container",
    text: "text-on-high-container",
    dot: "bg-high",
  },
  MEDIUM: {
    bg: "bg-medium-container",
    text: "text-on-medium-container",
    dot: "bg-medium",
  },
  LOW: {
    bg: "bg-low-container",
    text: "text-on-low-container",
    dot: "bg-low",
  },
  INFO: {
    bg: "bg-neutral-container",
    text: "text-on-neutral-container",
    dot: "bg-neutral",
  },
};

const STATUS_STYLES: Record<string, { bg: string; text: string; dot: string }> = {
  HEALTHY: {
    bg: "bg-healthy-container",
    text: "text-on-healthy-container",
    dot: "bg-healthy",
  },
  RESOLVED: {
    bg: "bg-healthy-container",
    text: "text-on-healthy-container",
    dot: "bg-healthy",
  },
  SUCCEEDED: {
    bg: "bg-healthy-container",
    text: "text-on-healthy-container",
    dot: "bg-healthy",
  },
  RECOVERED: {
    bg: "bg-healthy-container",
    text: "text-on-healthy-container",
    dot: "bg-healthy",
  },
  COMPLETED: {
    bg: "bg-healthy-container",
    text: "text-on-healthy-container",
    dot: "bg-healthy",
  },
  OK: {
    bg: "bg-healthy-container",
    text: "text-on-healthy-container",
    dot: "bg-healthy",
  },
  OPEN: {
    bg: "bg-critical-container",
    text: "text-on-critical-container",
    dot: "bg-critical",
  },
  ERROR: {
    bg: "bg-critical-container",
    text: "text-on-critical-container",
    dot: "bg-critical",
  },
  FAILED: {
    bg: "bg-critical-container",
    text: "text-on-critical-container",
    dot: "bg-critical",
  },
  NOT_RECOVERED: {
    bg: "bg-critical-container",
    text: "text-on-critical-container",
    dot: "bg-critical",
  },
  VERIFICATION_FAILED: {
    bg: "bg-critical-container",
    text: "text-on-critical-container",
    dot: "bg-critical",
  },
  INVESTIGATING: {
    bg: "bg-primary-container",
    text: "text-on-primary-container",
    dot: "bg-primary",
  },
  APPROVED: {
    bg: "bg-primary-container",
    text: "text-on-primary-container",
    dot: "bg-primary",
  },
  RUNNING: {
    bg: "bg-primary-container",
    text: "text-on-primary-container",
    dot: "bg-primary",
  },
  PENDING_APPROVAL: {
    bg: "bg-medium-container",
    text: "text-on-medium-container",
    dot: "bg-medium",
  },
  PARTIAL: {
    bg: "bg-medium-container",
    text: "text-on-medium-container",
    dot: "bg-medium",
  },
  PARTIALLY_RECOVERED: {
    bg: "bg-medium-container",
    text: "text-on-medium-container",
    dot: "bg-medium",
  },
  DEGRADED: {
    bg: "bg-high-container",
    text: "text-on-high-container",
    dot: "bg-high",
  },
};

export function SeverityBadge({ severity }: { severity: string }) {
  const key = severity.toUpperCase();
  const style = SEVERITY_STYLES[key] ?? SEVERITY_STYLES.INFO;
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium ${style.bg} ${style.text}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${style.dot}`} aria-hidden="true" />
      {key}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const key = status.toUpperCase();
  const style = STATUS_STYLES[key] ?? {
    bg: "bg-neutral-container",
    text: "text-on-neutral-container",
    dot: "bg-neutral",
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium ${style.bg} ${style.text}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${style.dot}`} aria-hidden="true" />
      {status}
    </span>
  );
}

export function SimulatedBadge() {
  return (
    <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-medium-container text-on-medium-container text-[11px] font-medium">
      Simulated
    </span>
  );
}

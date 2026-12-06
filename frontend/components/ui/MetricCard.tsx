"use client";

import React from "react";

interface MetricCardProps {
  label: string;
  value: string | number;
  badgeText?: string;
  badgeTone?: "critical" | "high" | "medium" | "low" | "healthy" | "neutral";
  subtitle?: string;
  icon?: React.ReactNode;
}

const TONE_MAP: Record<NonNullable<MetricCardProps["badgeTone"]>, string> = {
  critical: "bg-critical-container text-on-critical-container",
  high: "bg-high-container text-on-high-container",
  medium: "bg-medium-container text-on-medium-container",
  low: "bg-low-container text-on-low-container",
  healthy: "bg-healthy-container text-on-healthy-container",
  neutral: "bg-neutral-container text-on-neutral-container",
};

export function MetricCard({
  label,
  value,
  badgeText,
  badgeTone = "neutral",
  subtitle,
  icon,
}: MetricCardProps) {
  return (
    <article className="bg-surface border border-outline rounded-2xl p-5 flex flex-col justify-between gap-3 h-full shadow-[0_1px_2px_rgba(23,32,51,0.04)]">
      <header className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-text-secondary">{label}</span>
        {icon && <span aria-hidden="true">{icon}</span>}
      </header>
      <div className="flex items-baseline gap-2.5">
        <span className="text-[28px] leading-9 font-semibold tracking-tight text-on-surface tabular-nums">
          {value}
        </span>
        {badgeText && (
          <span
            className={`text-[11px] font-medium px-2 py-0.5 rounded-full ${TONE_MAP[badgeTone]}`}
          >
            {badgeText}
          </span>
        )}
      </div>
      {subtitle && <p className="text-[13px] text-text-muted">{subtitle}</p>}
    </article>
  );
}

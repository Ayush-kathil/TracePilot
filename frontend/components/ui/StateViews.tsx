"use client";

import React from "react";
import Link from "next/link";
import { AlertCircle, Inbox, RefreshCw } from "lucide-react";

export function LoadingSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div
      className="bg-surface border border-outline rounded-2xl p-5 space-y-3"
      aria-busy="true"
      aria-label="Loading content"
    >
      {Array.from({ length: rows }).map((_, idx) => (
        <div
          key={idx}
          className="h-4 rounded bg-surface-secondary animate-pulse"
          style={{ width: `${88 - (idx % 3) * 14}%` }}
        />
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="bg-surface border border-outline rounded-2xl p-8 text-center flex flex-col items-center gap-2.5">
      <div className="w-10 h-10 rounded-full bg-surface-secondary flex items-center justify-center text-text-muted">
        <Inbox className="w-5 h-5" />
      </div>
      <h3 className="text-[15px] font-semibold text-on-surface">{title}</h3>
      <p className="text-[13px] text-text-secondary max-w-md">{description}</p>
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="bg-critical-container border border-critical/30 rounded-2xl px-4 py-3.5 flex flex-wrap items-center justify-between gap-3"
    >
      <div className="flex items-center gap-2.5 text-[13px] text-on-critical-container">
        <AlertCircle className="w-4 h-4 shrink-0" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-[10px] bg-surface border border-outline text-xs font-medium text-on-surface hover:bg-surface-secondary transition-colors duration-150"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Retry
        </button>
      )}
    </div>
  );
}

export function SignInPrompt({ feature }: { feature: string }) {
  return (
    <EmptyState
      title="Authentication required"
      description={`Sign in to access ${feature} and query live TracePilot telemetry.`}
      action={
        <Link
          href="/login"
          className="inline-flex items-center px-4 py-2 rounded-[10px] bg-primary text-on-primary text-xs font-medium hover:bg-primary-hover transition-colors duration-150"
        >
          Sign in to TracePilot
        </Link>
      }
    />
  );
}

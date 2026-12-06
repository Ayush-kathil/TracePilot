"use client";

import React from "react";
import { PublicPortalShell } from "@/components/PublicPortalShell";

const RELEASES = [
  {
    version: "v1.0.0 — Developer Platform & OTLP Gateway",
    date: "2026-12-06",
    items: [
      "Added public Developer Documentation Portal (/docs) with live OpenAPI 3.1 endpoint reference (72 routes)",
      "Upgraded /integrations to 10-step onboarding wizard with framework/method selection and downloadable configs",
      "Released @tracepilot/cli and @tracepilot/mcp-server built on shared @tracepilot/integration-core",
      "Added multi-tenant organizations, projects, SHA-256 ingestion credentials, and authenticated /v1/{traces,metrics,logs} OTLP/HTTP endpoints",
      "Added Trust & Legal Centre (/trust, /legal/*) and live Platform Status (/status)",
    ],
  },
  {
    version: "v0.6.0 — Stitch UI Integration",
    date: "2026-12-06",
    items: [
      "Integrated Precision Minimalism design system across 14 Next.js App Router views",
      "Added dedicated Metrics Explorer (/metrics), Anomalies (/anomalies), Services (/services), and Settings (/settings)",
    ],
  },
  {
    version: "v0.1.0 – v0.5.0 — Core Platform",
    date: "2026-12-05",
    items: [
      "FastAPI backend, RBAC auth, PostgreSQL/SQLite bounded telemetry storage, and 6-scenario microservices simulator",
      "4 statistical anomaly detectors, LangGraph + RAG investigation engine, and controlled simulator remediation",
    ],
  },
];

const SDK_MATRIX = [
  { sdk: "Python (opentelemetry-exporter-otlp-proto-http)", protocol: "OTLP/HTTP protobuf", status: "Verified Live E2E" },
  { sdk: "Node.js (@opentelemetry/sdk-node + otlp-proto)", protocol: "OTLP/HTTP protobuf", status: "Tested Example" },
  { sdk: "OpenTelemetry Collector (otlphttp)", protocol: "OTLP/HTTP gzip", status: "Configured & Supported" },
  { sdk: "Java (opentelemetry-exporter-otlp)", protocol: "OTLP/HTTP protobuf", status: "Reference Example" },
  { sdk: "Go (otlptracehttp / otlpmetrichttp / otlploghttp)", protocol: "OTLP/HTTP protobuf", status: "Reference Example" },
];

export default function ChangelogPage() {
  return (
    <PublicPortalShell>
      <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6 space-y-8">
        <header className="space-y-2">
          <h1 className="text-2xl font-bold text-text-primary">Changelog &amp; SDK Compatibility</h1>
          <p className="text-sm text-text-secondary">
            Release history, API deprecation policy, and verified OpenTelemetry SDK support.
          </p>
        </header>

        <section className="rounded-xl border border-border-default bg-bg-surface p-5 shadow-card space-y-2">
          <h2 className="text-sm font-semibold text-text-primary">API Versioning &amp; Deprecation Policy</h2>
          <p className="text-xs text-text-secondary">
            All management endpoints use URL path versioning (<code className="font-mono">/api/v1</code>).
            OTLP endpoints follow the OpenTelemetry specification (<code className="font-mono">/v1/traces</code>,{" "}
            <code className="font-mono">/v1/metrics</code>, <code className="font-mono">/v1/logs</code>).
            Breaking changes require a new version prefix and a minimum 90-day deprecation notice.
          </p>
        </section>

        <section className="rounded-xl border border-border-default bg-bg-surface p-5 shadow-card space-y-3">
          <h2 className="text-sm font-semibold text-text-primary">SDK Compatibility Matrix</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-bg-secondary text-text-secondary">
                <tr>
                  <th className="px-3 py-2 font-semibold">SDK / Exporter</th>
                  <th className="px-3 py-2 font-semibold">Protocol</th>
                  <th className="px-3 py-2 font-semibold">Verification Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {SDK_MATRIX.map((row) => (
                  <tr key={row.sdk}>
                    <td className="px-3 py-2 font-mono text-text-primary">{row.sdk}</td>
                    <td className="px-3 py-2 text-text-secondary">{row.protocol}</td>
                    <td className="px-3 py-2 font-medium text-accent-primary">{row.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="space-y-4">
          {RELEASES.map((rel) => (
            <div
              key={rel.version}
              className="rounded-xl border border-border-default bg-bg-surface p-5 shadow-card space-y-2"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-base font-semibold text-text-primary">{rel.version}</h3>
                <span className="font-mono text-xs text-text-muted">{rel.date}</span>
              </div>
              <ul className="list-disc space-y-1 pl-5 text-sm text-text-secondary">
                {rel.items.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          ))}
        </section>
      </div>
    </PublicPortalShell>
  );
}

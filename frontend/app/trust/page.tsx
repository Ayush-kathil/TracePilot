"use client";

import React from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, FileText, ShieldCheck } from "lucide-react";
import { PublicPortalShell } from "@/components/PublicPortalShell";

const LEGAL_DOCS = [
  { slug: "terms", title: "Terms of Service", status: "Draft (Review Required)" },
  { slug: "privacy", title: "Privacy Policy", status: "Draft (Review Required)" },
  { slug: "acceptable-use", title: "Acceptable Use Policy", status: "Draft (Review Required)" },
  { slug: "cookies", title: "Cookie Policy", status: "Draft (Review Required)" },
  { slug: "dpa", title: "Data Processing Agreement (DPA)", status: "Draft (Review Required)" },
  { slug: "retention", title: "Data Retention & Deletion Policy", status: "Draft (Review Required)" },
  { slug: "subprocessors", title: "Subprocessor Disclosure", status: "Draft (Review Required)" },
  { slug: "security-disclosure", title: "Security & Vulnerability Reporting Policy", status: "Published (Operational)" },
];

const IMPLEMENTED_CONTROLS = [
  "SHA-256 hashed project-scoped ingestion credentials (tp_ing_...) with one-time plaintext display, rotation, revocation, and expiration",
  "Strict separation between dashboard user JWTs (Argon2id + HS256) and narrow-scope ingestion tokens",
  "Organization and project membership enforcement on all management and telemetry query endpoints",
  "Configurable TLS-only OTLP ingestion (OTLP_REQUIRE_TLS), payload limits (MAX_PAYLOAD_BYTES), per-key rate limits, and daily quotas",
  "Automated secret and PII redaction in both the Collector configuration and backend ingestion pipeline",
  "Configurable telemetry retention (TELEMETRY_RETENTION_HOURS) with audited purge endpoint",
  "Security event monitoring (IntegrationSecurityEvent) for invalid/revoked/expired tokens and rate/quota blocks",
];

export default function TrustCentrePage() {
  return (
    <PublicPortalShell>
      <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 space-y-8">
        <header className="space-y-2">
          <div className="inline-flex items-center gap-2 rounded-full border border-border-default bg-bg-surface px-3 py-1 text-xs font-medium text-text-secondary">
            <ShieldCheck className="h-3.5 w-3.5 text-accent-primary" />
            TracePilot Trust &amp; Legal Centre
          </div>
          <h1 className="text-3xl font-bold tracking-tight text-text-primary">
            Security, Privacy &amp; Governance
          </h1>
          <p className="text-sm text-text-secondary max-w-2xl">
            Transparent overview of TracePilot&apos;s actual operational security controls,
            draft legal policies, and current compliance status.
          </p>
        </header>

        {/* Compliance & SLA Honesty Banner */}
        <section className="rounded-xl border border-status-warning/40 bg-status-warning/5 p-5 space-y-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-text-primary">
            <AlertTriangle className="h-4 w-4 text-status-warning" />
            Certifications, SLA &amp; Draft Legal Notice
          </div>
          <p className="text-xs leading-relaxed text-text-secondary">
            <strong>Certifications:</strong> TracePilot has not undergone third-party SOC 2, ISO
            27001, or HIPAA audits at this time.{" "}
            <strong>SLA:</strong> No contractual uptime SLA is currently offered.{" "}
            <strong>Legal Policies:</strong> Policy documents below marked{" "}
            <em>Draft (Review Required)</em> are templates prepared for legal counsel review prior
            to public commercial launch.
          </p>
        </section>

        {/* Implemented Controls */}
        <section className="rounded-xl border border-border-default bg-bg-surface p-6 shadow-card space-y-4">
          <h2 className="text-base font-semibold text-text-primary">
            Operational Security Controls (Implemented)
          </h2>
          <ul className="space-y-2.5">
            {IMPLEMENTED_CONTROLS.map((ctrl) => (
              <li key={ctrl} className="flex items-start gap-2.5 text-sm text-text-secondary">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-status-healthy" />
                <span>{ctrl}</span>
              </li>
            ))}
          </ul>
        </section>

        {/* Legal Documents */}
        <section className="rounded-xl border border-border-default bg-bg-surface p-6 shadow-card space-y-4">
          <h2 className="text-base font-semibold text-text-primary">
            Legal &amp; Governance Documents
          </h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {LEGAL_DOCS.map((doc) => (
              <Link
                key={doc.slug}
                href={`/legal/${doc.slug}`}
                className="flex items-center justify-between rounded-lg border border-border-subtle bg-bg-canvas p-4 hover:border-accent-primary/50"
              >
                <div className="flex items-center gap-2.5">
                  <FileText className="h-4 w-4 text-text-muted" />
                  <span className="text-sm font-medium text-text-primary">{doc.title}</span>
                </div>
                <span className="rounded bg-bg-secondary px-2 py-0.5 text-[10px] font-medium text-text-muted">
                  {doc.status}
                </span>
              </Link>
            ))}
          </div>
        </section>
      </div>
    </PublicPortalShell>
  );
}

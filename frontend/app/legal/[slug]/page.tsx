import React from "react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { PublicPortalShell } from "@/components/PublicPortalShell";

const LEGAL_CONTENT: Record<
  string,
  { title: string; status: string; sections: Array<{ heading: string; body: string }> }
> = {
  terms: {
    title: "Terms of Service",
    status: "DRAFT — Legal Review Required Before Public Publication",
    sections: [
      {
        heading: "1. Scope of Service",
        body: "TracePilot provides OpenTelemetry-compatible telemetry ingestion, anomaly detection, incident investigation, and controlled simulator remediation tooling. Customers are responsible for configuring SDKs and Collectors to avoid emitting unauthorized sensitive data.",
      },
      {
        heading: "2. Customer Responsibilities",
        body: "You are responsible for safeguarding project ingestion credentials (tp_ing_...), rotating keys if compromised, and complying with applicable data protection laws for telemetry sent to TracePilot.",
      },
    ],
  },
  privacy: {
    title: "Privacy Policy",
    status: "DRAFT — Legal Review Required Before Public Publication",
    sections: [
      {
        heading: "1. Data Collected",
        body: "TracePilot stores user account emails, display names, Argon2id password hashes, organization/project metadata, and telemetry intentionally emitted by configured SDKs/Collectors. By default, TracePilot does not collect source code, environment variable dumps, or file contents.",
      },
      {
        heading: "2. Redaction & Minimization",
        body: "Common secrets (Bearer tokens, passwords, API keys) and PII patterns are redacted during ingestion. However, no automated redaction filter can guarantee 100% removal of custom sensitive fields.",
      },
    ],
  },
  "acceptable-use": {
    title: "Acceptable Use Policy",
    status: "DRAFT — Legal Review Required Before Public Publication",
    sections: [
      {
        heading: "1. Prohibited Uses",
        body: "Users may not bypass rate limits or organization daily quotas, probe other tenants' resources, or ingest unlawful content.",
      },
    ],
  },
  cookies: {
    title: "Cookie Policy",
    status: "DRAFT — Legal Review Required Before Public Publication",
    sections: [
      {
        heading: "1. Browser Storage",
        body: "TracePilot uses browser localStorage solely for the authenticated user's short-lived session token (tracepilot_access_token) and does not use third-party advertising cookies.",
      },
    ],
  },
  dpa: {
    title: "Data Processing Agreement (DPA)",
    status: "DRAFT — Legal Review Required Before Public Publication",
    sections: [
      {
        heading: "1. Processing Scope",
        body: "TracePilot processes telemetry data strictly on behalf of the Customer's Organization in accordance with tenant isolation controls and configured retention windows.",
      },
    ],
  },
  retention: {
    title: "Data Retention & Deletion Policy",
    status: "DRAFT — Legal Review Required Before Public Publication",
    sections: [
      {
        heading: "1. Configurable Retention",
        body: "Telemetry retention is controlled by TELEMETRY_RETENTION_HOURS (default 168 hours / 7 days). Authorized admins and SREs can trigger immediate purges via POST /api/v1/telemetry/retention/purge or the Settings page.",
      },
    ],
  },
  subprocessors: {
    title: "Subprocessor Disclosure",
    status: "DRAFT — Legal Review Required Before Public Publication",
    sections: [
      {
        heading: "1. Optional External Providers",
        body: "In default local/deterministic mode, TracePilot sends zero data to external subprocessors. If an administrator explicitly enables external LLM providers (OpenAI, Gemini, Anthropic) in configuration, investigation prompts (sanitized of secrets) are sent to the configured provider.",
      },
    ],
  },
  "security-disclosure": {
    title: "Security & Vulnerability Reporting Policy",
    status: "PUBLISHED (Operational)",
    sections: [
      {
        heading: "1. Responsible Reporting",
        body: "If you discover a security vulnerability in TracePilot, report it privately to security@tracepilot.local with reproduction steps. Do not exploit cross-tenant vulnerabilities or exfiltrate data.",
      },
    ],
  },
};

export default async function LegalDocumentPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const doc = LEGAL_CONTENT[slug];
  if (!doc) {
    notFound();
  }

  return (
    <PublicPortalShell>
      <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6 space-y-6">
        <Link href="/trust" className="text-xs font-medium text-accent-primary hover:underline">
          ← Back to Trust &amp; Legal Centre
        </Link>

        <article className="rounded-xl border border-border-default bg-bg-surface p-6 sm:p-8 shadow-card space-y-6">
          <div className="space-y-2 border-b border-border-subtle pb-4">
            <span className="inline-block rounded bg-status-warning/10 px-2.5 py-1 text-[11px] font-semibold text-status-warning">
              {doc.status}
            </span>
            <h1 className="text-2xl font-bold text-text-primary">{doc.title}</h1>
          </div>

          {doc.sections.map((sec) => (
            <section key={sec.heading} className="space-y-2">
              <h2 className="text-base font-semibold text-text-primary">{sec.heading}</h2>
              <p className="text-sm leading-relaxed text-text-secondary">{sec.body}</p>
            </section>
          ))}
        </article>
      </div>
    </PublicPortalShell>
  );
}

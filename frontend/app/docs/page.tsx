"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  Search,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import { PublicPortalShell } from "@/components/PublicPortalShell";
import { DOC_CATEGORIES, DOC_PAGES, DocCodeTab, DocPage } from "@/lib/docs-catalog";
import openApiSpec from "@/content/openapi/tracepilot.openapi.json";

interface OpenApiEndpointRow {
  method: string;
  path: string;
  summary: string;
  tag: string;
}

function extractOpenApiEndpoints(): OpenApiEndpointRow[] {
  const paths = (openApiSpec as { paths?: Record<string, Record<string, { summary?: string; tags?: string[] }>> }).paths ?? {};
  const rows: OpenApiEndpointRow[] = [];
  for (const [path, methods] of Object.entries(paths)) {
    for (const [method, meta] of Object.entries(methods)) {
      if (["get", "post", "put", "patch", "delete"].includes(method.toLowerCase())) {
        rows.push({
          method: method.toUpperCase(),
          path,
          summary: meta.summary ?? "",
          tag: meta.tags?.[0] ?? "general",
        });
      }
    }
  }
  return rows;
}

function CodeBlock({
  code,
  title,
  copiedId,
  onCopy,
  id,
}: {
  code: string;
  title?: string;
  copiedId: string;
  onCopy: (id: string, text: string) => void;
  id: string;
}) {
  return (
    <div className="overflow-hidden rounded-lg border border-border-default bg-bg-canvas">
      <div className="flex items-center justify-between border-b border-border-subtle bg-bg-secondary px-3 py-1.5">
        <span className="font-mono text-[11px] text-text-muted">{title ?? "snippet"}</span>
        <button
          type="button"
          onClick={() => onCopy(id, code)}
          className="inline-flex items-center gap-1 text-[11px] font-medium text-text-secondary hover:text-text-primary"
        >
          {copiedId === id ? (
            <Check className="h-3 w-3 text-status-healthy" />
          ) : (
            <Copy className="h-3 w-3" />
          )}
          {copiedId === id ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="overflow-x-auto p-3 font-mono text-xs leading-relaxed text-text-primary">
        {code}
      </pre>
    </div>
  );
}

function TabbedCode({
  tabs,
  copiedId,
  onCopy,
  baseId,
}: {
  tabs: DocCodeTab[];
  copiedId: string;
  onCopy: (id: string, text: string) => void;
  baseId: string;
}) {
  const [activeIdx, setActiveIdx] = useState(0);
  const current = tabs[activeIdx] ?? tabs[0];
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-1 border-b border-border-subtle pb-2">
        {tabs.map((tab, idx) => (
          <button
            key={tab.label}
            type="button"
            onClick={() => setActiveIdx(idx)}
            className={`rounded-md px-2.5 py-1 text-xs font-medium ${
              idx === activeIdx
                ? "bg-accent-primary text-white"
                : "bg-bg-secondary text-text-secondary hover:text-text-primary"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>
      <CodeBlock
        id={`${baseId}-${current.label}`}
        title={current.language}
        code={current.code}
        copiedId={copiedId}
        onCopy={onCopy}
      />
    </div>
  );
}

export default function DocsPage() {
  const [activeSlug, setActiveSlug] = useState<string>("introduction");
  const [searchQuery, setSearchQuery] = useState("");
  const [version, setVersion] = useState("v1.0");
  const [copiedId, setCopiedId] = useState("");
  const [feedback, setFeedback] = useState<Record<string, "up" | "down">>({});

  const openApiEndpoints = useMemo(() => extractOpenApiEndpoints(), []);

  const filteredPages = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return DOC_PAGES;
    return DOC_PAGES.filter(
      (p) =>
        p.title.toLowerCase().includes(q) ||
        p.summary.toLowerCase().includes(q) ||
        p.category.toLowerCase().includes(q) ||
        p.sections.some(
          (s) =>
            s.heading.toLowerCase().includes(q) ||
            (s.paragraphs ?? []).some((para) => para.toLowerCase().includes(q))
        )
    );
  }, [searchQuery]);

  const activeIndex = DOC_PAGES.findIndex((p) => p.slug === activeSlug);
  const currentDoc: DocPage = DOC_PAGES[activeIndex >= 0 ? activeIndex : 0];
  const prevDoc = activeIndex > 0 ? DOC_PAGES[activeIndex - 1] : null;
  const nextDoc = activeIndex < DOC_PAGES.length - 1 ? DOC_PAGES[activeIndex + 1] : null;

  const handleCopy = async (id: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(""), 2000);
  };

  return (
    <PublicPortalShell>
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
        <div className="grid grid-cols-1 gap-8 lg:grid-cols-[260px_1fr]">
          {/* Sidebar */}
          <aside className="space-y-5">
            <div className="space-y-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-text-muted" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search docs..."
                  className="w-full rounded-lg border border-border-default bg-bg-surface py-2 pl-8 pr-3 text-xs text-text-primary placeholder:text-text-muted"
                />
              </div>
              <div className="flex items-center justify-between text-xs">
                <span className="text-text-muted">Version</span>
                <select
                  value={version}
                  onChange={(e) => setVersion(e.target.value)}
                  className="rounded border border-border-default bg-bg-surface px-2 py-1 font-mono text-[11px]"
                >
                  <option value="v1.0">v1.0 (Current)</option>
                </select>
              </div>
            </div>

            <nav className="space-y-4">
              {DOC_CATEGORIES.map((cat) => {
                const items = filteredPages.filter((p) => p.category === cat);
                if (items.length === 0) return null;
                return (
                  <div key={cat} className="space-y-1">
                    <p className="px-2 text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                      {cat}
                    </p>
                    {items.map((page) => (
                      <button
                        key={page.slug}
                        type="button"
                        onClick={() => setActiveSlug(page.slug)}
                        className={`block w-full rounded-lg px-2.5 py-1.5 text-left text-xs font-medium ${
                          currentDoc.slug === page.slug
                            ? "bg-accent-primary/10 text-accent-primary"
                            : "text-text-secondary hover:bg-bg-secondary hover:text-text-primary"
                        }`}
                      >
                        {page.title}
                      </button>
                    ))}
                  </div>
                );
              })}
            </nav>
          </aside>

          {/* Main Doc Content */}
          <article className="min-w-0 rounded-xl border border-border-default bg-bg-surface p-6 sm:p-8 shadow-card space-y-6">
            {/* Breadcrumbs */}
            <div className="flex flex-wrap items-center gap-2 text-xs text-text-muted">
              <span>Docs</span>
              <span>/</span>
              <span>{currentDoc.category}</span>
              <span>/</span>
              <span className="font-medium text-text-primary">{currentDoc.title}</span>
              <span className="ml-auto rounded bg-bg-secondary px-2 py-0.5 font-mono text-[10px]">
                {version}
              </span>
            </div>

            <header className="border-b border-border-subtle pb-4 space-y-2">
              <h1 className="text-2xl font-bold tracking-tight text-text-primary">
                {currentDoc.title}
              </h1>
              <p className="text-sm text-text-secondary">{currentDoc.summary}</p>
            </header>

            <div className="space-y-6">
              {currentDoc.sections.map((sec, idx) => (
                <section key={sec.heading} className="space-y-3">
                  <h2 className="text-lg font-semibold text-text-primary">{sec.heading}</h2>
                  {(sec.paragraphs ?? []).map((p, pIdx) => (
                    <p key={pIdx} className="text-sm leading-relaxed text-text-secondary">
                      {p}
                    </p>
                  ))}
                  {sec.callout && (
                    <div
                      className={`rounded-lg border p-3 text-xs ${
                        sec.callout.tone === "warning"
                          ? "border-status-warning/40 bg-status-warning/5 text-text-primary"
                          : "border-accent-primary/30 bg-accent-primary/5 text-text-primary"
                      }`}
                    >
                      {sec.callout.text}
                    </div>
                  )}
                  {sec.bullets && (
                    <ul className="list-disc space-y-1.5 pl-5 text-sm text-text-secondary">
                      {sec.bullets.map((b, bIdx) => (
                        <li key={bIdx}>{b}</li>
                      ))}
                    </ul>
                  )}
                  {sec.code && (
                    <CodeBlock
                      id={`${currentDoc.slug}-${idx}`}
                      title={sec.code.title ?? sec.code.language}
                      code={sec.code.content}
                      copiedId={copiedId}
                      onCopy={handleCopy}
                    />
                  )}
                  {sec.tabs && (
                    <TabbedCode
                      tabs={sec.tabs}
                      copiedId={copiedId}
                      onCopy={handleCopy}
                      baseId={`${currentDoc.slug}-${idx}`}
                    />
                  )}
                  {sec.table && (
                    <div className="overflow-x-auto rounded-lg border border-border-default">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-bg-secondary text-text-secondary">
                          <tr>
                            {sec.table.headers.map((h) => (
                              <th key={h} className="px-3 py-2 font-semibold">
                                {h}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border-subtle">
                          {sec.table.rows.map((row, rIdx) => (
                            <tr key={rIdx}>
                              {row.map((cell, cIdx) => (
                                <td
                                  key={cIdx}
                                  className={`px-3 py-2 text-text-secondary ${
                                    cIdx === 0 ? "font-mono text-text-primary" : ""
                                  }`}
                                >
                                  {cell}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </section>
              ))}

              {/* Live OpenAPI Endpoint Explorer inside API Reference */}
              {currentDoc.slug === "api-reference" && (
                <section className="space-y-3 pt-2">
                  <div className="flex items-center justify-between">
                    <h2 className="text-lg font-semibold text-text-primary">
                      Live OpenAPI 3.1 Endpoint Reference ({openApiEndpoints.length} routes)
                    </h2>
                    <span className="font-mono text-xs text-text-muted">
                      Generated from FastAPI app.openapi()
                    </span>
                  </div>
                  <div className="max-h-96 overflow-y-auto rounded-lg border border-border-default">
                    <table className="w-full text-left text-xs">
                      <thead className="sticky top-0 bg-bg-secondary text-text-secondary">
                        <tr>
                          <th className="px-3 py-2 font-semibold">Method</th>
                          <th className="px-3 py-2 font-semibold">Path</th>
                          <th className="px-3 py-2 font-semibold">Tag</th>
                          <th className="px-3 py-2 font-semibold">Summary</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border-subtle">
                        {openApiEndpoints.map((ep, idx) => (
                          <tr key={`${ep.method}-${ep.path}-${idx}`}>
                            <td className="px-3 py-2 font-mono font-semibold text-accent-primary">
                              {ep.method}
                            </td>
                            <td className="px-3 py-2 font-mono text-text-primary">{ep.path}</td>
                            <td className="px-3 py-2 text-text-muted">{ep.tag}</td>
                            <td className="px-3 py-2 text-text-secondary">{ep.summary}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}
            </div>

            {/* Related docs & Page Feedback */}
            <div className="border-t border-border-subtle pt-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div className="flex items-center gap-2 text-xs text-text-secondary">
                  <span>Was this page helpful?</span>
                  <button
                    type="button"
                    onClick={() => setFeedback((f) => ({ ...f, [currentDoc.slug]: "up" }))}
                    className={`rounded border p-1.5 ${
                      feedback[currentDoc.slug] === "up"
                        ? "border-status-healthy bg-status-healthy/10 text-status-healthy"
                        : "border-border-default hover:bg-bg-secondary"
                    }`}
                    aria-label="Helpful"
                  >
                    <ThumbsUp className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setFeedback((f) => ({ ...f, [currentDoc.slug]: "down" }))}
                    className={`rounded border p-1.5 ${
                      feedback[currentDoc.slug] === "down"
                        ? "border-status-critical bg-status-critical/10 text-status-critical"
                        : "border-border-default hover:bg-bg-secondary"
                    }`}
                    aria-label="Not helpful"
                  >
                    <ThumbsDown className="h-3.5 w-3.5" />
                  </button>
                  {feedback[currentDoc.slug] && (
                    <span className="text-[11px] text-text-muted">Thanks for the feedback.</span>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="text-text-muted">Related:</span>
                  {currentDoc.related.map((relSlug) => {
                    const rel = DOC_PAGES.find((p) => p.slug === relSlug);
                    if (!rel) return null;
                    return (
                      <button
                        key={relSlug}
                        type="button"
                        onClick={() => setActiveSlug(relSlug)}
                        className="rounded bg-bg-secondary px-2 py-1 text-text-primary hover:underline"
                      >
                        {rel.title}
                      </button>
                    );
                  })}
                  <Link href="/integrations" className="text-accent-primary hover:underline ml-2">
                    Open Wizard →
                  </Link>
                </div>
              </div>

              <div className="flex items-center justify-between pt-2">
                {prevDoc ? (
                  <button
                    type="button"
                    onClick={() => setActiveSlug(prevDoc.slug)}
                    className="inline-flex items-center gap-1 rounded-lg border border-border-default px-3 py-1.5 text-xs font-medium text-text-secondary hover:bg-bg-secondary"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                    {prevDoc.title}
                  </button>
                ) : (
                  <span />
                )}
                {nextDoc ? (
                  <button
                    type="button"
                    onClick={() => setActiveSlug(nextDoc.slug)}
                    className="inline-flex items-center gap-1 rounded-lg border border-border-default px-3 py-1.5 text-xs font-medium text-text-secondary hover:bg-bg-secondary"
                  >
                    {nextDoc.title}
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                ) : null}
              </div>
            </div>
          </article>
        </div>
      </div>
    </PublicPortalShell>
  );
}

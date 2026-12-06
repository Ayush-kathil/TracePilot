"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  Menu,
  Search,
  ThumbsDown,
  ThumbsUp,
  X,
} from "lucide-react";
import { PublicPortalShell } from "@/components/PublicPortalShell";
import { AnimatedModal, AnimatedTabPill, PageFadeIn } from "@/components/ui/Motion";
import { DOC_CATEGORIES, DOC_PAGES, DocCodeTab, DocPage } from "@/lib/docs-catalog";
import openApiSpec from "@/content/openapi/tracepilot.openapi.json";

interface OpenApiEndpointRow {
  method: string;
  path: string;
  summary: string;
  tag: string;
}

interface SearchHit {
  slug: string;
  category: string;
  title: string;
  sectionHeading?: string;
  snippet: string;
}

function extractOpenApiEndpoints(): OpenApiEndpointRow[] {
  const paths =
    (
      openApiSpec as {
        paths?: Record<string, Record<string, { summary?: string; tags?: string[] }>>;
      }
    ).paths ?? {};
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

function highlightMatch(text: string, query: string): React.ReactNode {
  const q = query.trim();
  if (!q) return text;
  const idx = text.toLowerCase().indexOf(q.toLowerCase());
  if (idx < 0) return text;
  return (
    <>
      {text.slice(0, idx)}
      <mark className="rounded bg-accent-primary/15 px-0.5 text-accent-primary font-semibold">
        {text.slice(idx, idx + q.length)}
      </mark>
      {text.slice(idx + q.length)}
    </>
  );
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
        <span className="font-mono text-[11px] font-medium text-text-muted">
          {title ?? "snippet"}
        </span>
        <button
          type="button"
          onClick={() => onCopy(id, code)}
          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-text-secondary transition-colors hover:bg-bg-surface hover:text-text-primary active:scale-95"
        >
          {copiedId === id ? (
            <Check className="h-3 w-3 text-status-healthy" />
          ) : (
            <Copy className="h-3 w-3" />
          )}
          {copiedId === id ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="overflow-x-auto p-3.5 font-mono text-[13px] leading-relaxed text-text-primary">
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
        {tabs.map((tab, idx) => {
          const active = idx === activeIdx;
          return (
            <button
              key={tab.label}
              type="button"
              onClick={() => setActiveIdx(idx)}
              className={`relative rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                active ? "text-white" : "text-text-secondary hover:text-text-primary"
              }`}
            >
              {active && <AnimatedTabPill layoutId={`tab-${baseId}`} />}
              <span className="relative z-10">{tab.label}</span>
            </button>
          );
        })}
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
  const [activeSectionId, setActiveSectionId] = useState<string>("");
  const [version, setVersion] = useState("v1.0");
  const [copiedId, setCopiedId] = useState("");
  const [feedback, setFeedback] = useState<Record<string, "up" | "down">>({});
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  // Search Modal (Ctrl+K / Cmd+K)
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedHitIdx, setSelectedHitIdx] = useState(0);
  const [readingProgress, setReadingProgress] = useState(0);

  const openApiEndpoints = useMemo(() => extractOpenApiEndpoints(), []);

  // Build real full-text search hits across all pages and sections
  const searchHits = useMemo<SearchHit[]>(() => {
    const q = searchQuery.trim().toLowerCase();
    const hits: SearchHit[] = [];
    for (const page of DOC_PAGES) {
      if (
        !q ||
        page.title.toLowerCase().includes(q) ||
        page.summary.toLowerCase().includes(q) ||
        page.category.toLowerCase().includes(q)
      ) {
        hits.push({
          slug: page.slug,
          category: page.category,
          title: page.title,
          snippet: page.summary,
        });
      }
      if (q) {
        for (const sec of page.sections) {
          const joined = [...(sec.paragraphs ?? []), ...(sec.bullets ?? [])].join(" ");
          if (
            sec.heading.toLowerCase().includes(q) ||
            joined.toLowerCase().includes(q)
          ) {
            hits.push({
              slug: page.slug,
              category: page.category,
              title: page.title,
              sectionHeading: sec.heading,
              snippet: joined.slice(0, 120) || page.summary,
            });
          }
        }
      }
    }
    return hits.slice(0, 12);
  }, [searchQuery]);

  // Ctrl+K / Cmd+K shortcut
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((v) => !v);
        setSelectedHitIdx(0);
      } else if (e.key === "Escape" && searchOpen) {
        setSearchOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [searchOpen]);

  // Reading progress listener
  useEffect(() => {
    const onScroll = () => {
      const el = document.documentElement;
      const total = el.scrollHeight - el.clientHeight;
      if (total > 0) {
        setReadingProgress(Math.min(100, Math.round((window.scrollY / total) * 100)));
      }
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const selectSearchHit = useCallback((hit: SearchHit) => {
    setActiveSlug(hit.slug);
    setSearchOpen(false);
    setSearchQuery("");
    if (hit.sectionHeading) {
      const anchor = hit.sectionHeading.toLowerCase().replace(/[^a-z0-9]+/g, "-");
      setActiveSectionId(anchor);
      setTimeout(() => {
        document.getElementById(anchor)?.scrollIntoView({ behavior: "smooth" });
      }, 80);
    } else {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }, []);

  const handleSearchKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedHitIdx((i) => Math.min(searchHits.length - 1, i + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedHitIdx((i) => Math.max(0, i - 1));
    } else if (e.key === "Enter" && searchHits[selectedHitIdx]) {
      e.preventDefault();
      selectSearchHit(searchHits[selectedHitIdx]);
    }
  };

  const activeIndex = DOC_PAGES.findIndex((p) => p.slug === activeSlug);
  const currentDoc: DocPage = DOC_PAGES[activeIndex >= 0 ? activeIndex : 0];
  const prevDoc = activeIndex > 0 ? DOC_PAGES[activeIndex - 1] : null;
  const nextDoc = activeIndex < DOC_PAGES.length - 1 ? DOC_PAGES[activeIndex + 1] : null;

  const handleCopy = async (id: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(""), 1800);
  };

  return (
    <PublicPortalShell>
      <div className="mx-auto max-w-[1440px] px-4 py-6 sm:px-8">
        {/* Mobile Docs Bar */}
        <div className="mb-4 flex items-center justify-between gap-2 lg:hidden">
          <button
            type="button"
            onClick={() => setMobileNavOpen((v) => !v)}
            className="inline-flex items-center gap-2 rounded-lg border border-border-default bg-bg-surface px-3 py-2 text-xs font-medium text-text-primary"
          >
            {mobileNavOpen ? <X className="h-3.5 w-3.5" /> : <Menu className="h-3.5 w-3.5" />}
            Documentation Menu
          </button>
          <button
            type="button"
            onClick={() => setSearchOpen(true)}
            className="inline-flex items-center gap-2 rounded-lg border border-border-default bg-bg-surface px-3 py-2 text-xs text-text-muted"
          >
            <Search className="h-3.5 w-3.5" />
            Search
          </button>
        </div>

        <div className="grid grid-cols-1 gap-8 lg:grid-cols-[260px_minmax(0,1fr)] xl:grid-cols-[260px_minmax(0,740px)_220px] xl:justify-between">
          {/* LEFT SIDEBAR (260px) */}
          <aside className={`${mobileNavOpen ? "block" : "hidden"} lg:block`}>
            <div className="sticky top-20 space-y-5">
              {/* Compact Expandable Search Trigger */}
              <button
                type="button"
                onClick={() => {
                  setSearchOpen(true);
                  setSelectedHitIdx(0);
                }}
                className="group flex w-full items-center justify-between rounded-lg border border-border-default bg-bg-surface px-3 py-2 text-xs text-text-muted transition-all hover:border-accent-primary/60 focus:outline-none focus:ring-2 focus:ring-accent-primary/20"
              >
                <span className="inline-flex items-center gap-2">
                  <Search className="h-3.5 w-3.5 text-text-muted group-hover:text-accent-primary" />
                  Search docs...
                </span>
                <kbd className="rounded border border-border-subtle bg-bg-secondary px-1.5 py-0.5 font-mono text-[10px] text-text-muted">
                  Ctrl+K
                </kbd>
              </button>

              <div className="flex items-center justify-between px-1 text-xs">
                <span className="text-text-muted">Version</span>
                <select
                  value={version}
                  onChange={(e) => setVersion(e.target.value)}
                  className="rounded border border-border-default bg-bg-surface px-2 py-1 font-mono text-[11px]"
                >
                  <option value="v1.0">v1.0 (Current)</option>
                </select>
              </div>

              <nav className="space-y-4">
                {DOC_CATEGORIES.map((cat) => {
                  const items = DOC_PAGES.filter((p) => p.category === cat);
                  return (
                    <div key={cat} className="space-y-1">
                      <p className="px-2.5 text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                        {cat}
                      </p>
                      {items.map((page) => {
                        const active = currentDoc.slug === page.slug;
                        return (
                          <button
                            key={page.slug}
                            type="button"
                            onClick={() => {
                              setActiveSlug(page.slug);
                              setMobileNavOpen(false);
                              window.scrollTo({ top: 0, behavior: "smooth" });
                            }}
                            className={`relative block w-full rounded-lg px-2.5 py-1.5 text-left text-[13px] font-medium transition-colors ${
                              active
                                ? "bg-accent-primary/10 text-accent-primary"
                                : "text-text-secondary hover:bg-bg-secondary hover:text-text-primary"
                            }`}
                          >
                            {page.title}
                          </button>
                        );
                      })}
                    </div>
                  );
                })}
              </nav>
            </div>
          </aside>

          {/* MAIN READING COLUMN */}
          <PageFadeIn
            keyProp={currentDoc.slug}
            className="min-w-0 rounded-xl border border-border-default bg-bg-surface p-6 sm:p-10 space-y-8"
          >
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

            <header className="border-b border-border-subtle pb-5 space-y-2">
              <h1 className="text-3xl font-bold tracking-tight text-text-primary">
                {currentDoc.title}
              </h1>
              <p className="text-[15px] leading-relaxed text-text-secondary">
                {currentDoc.summary}
              </p>
            </header>

            <div className="space-y-8">
              {currentDoc.sections.map((sec, idx) => {
                const anchorId = sec.heading.toLowerCase().replace(/[^a-z0-9]+/g, "-");
                return (
                  <section key={sec.heading} id={anchorId} className="scroll-mt-24 space-y-3">
                    <h2 className="text-xl font-semibold tracking-tight text-text-primary">
                      {sec.heading}
                    </h2>
                    {(sec.paragraphs ?? []).map((p, pIdx) => (
                      <p key={pIdx} className="text-[15px] leading-7 text-text-secondary">
                        {p}
                      </p>
                    ))}
                    {sec.callout && (
                      <div
                        className={`rounded-r-lg border border-border-default border-l-[3px] p-3.5 text-xs leading-relaxed ${
                          sec.callout.tone === "warning"
                            ? "border-l-status-warning bg-status-warning/5 text-text-primary"
                            : "border-l-accent-primary bg-bg-secondary text-text-primary"
                        }`}
                      >
                        {sec.callout.text}
                      </div>
                    )}
                    {sec.bullets && (
                      <ul className="list-disc space-y-2 pl-5 text-[15px] text-text-secondary">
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
                );
              })}

              {/* Live OpenAPI Endpoint Explorer inside API Reference */}
              {currentDoc.slug === "api-reference" && (
                <section id="live-openapi-reference" className="scroll-mt-24 space-y-3 pt-2">
                  <div className="flex items-center justify-between">
                    <h2 className="text-xl font-semibold text-text-primary">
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

            {/* Related & Prev/Next Navigation */}
            <div className="border-t border-border-subtle pt-6 space-y-4">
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
                      className="rounded-md bg-bg-secondary px-2.5 py-1 text-text-primary hover:bg-bg-canvas"
                    >
                      {rel.title}
                    </button>
                  );
                })}
                <Link href="/integrations" className="ml-auto font-medium text-accent-primary hover:underline">
                  Open Quick Connect Wizard →
                </Link>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 pt-2">
                {prevDoc ? (
                  <button
                    type="button"
                    onClick={() => setActiveSlug(prevDoc.slug)}
                    className="flex items-center gap-2 rounded-lg border border-border-default p-3 text-left text-xs font-medium text-text-secondary transition-colors hover:border-accent-primary hover:text-text-primary"
                  >
                    <ChevronLeft className="h-4 w-4 shrink-0" />
                    <div>
                      <div className="text-[10px] uppercase text-text-muted">Previous</div>
                      <div className="text-text-primary">{prevDoc.title}</div>
                    </div>
                  </button>
                ) : (
                  <div />
                )}
                {nextDoc && (
                  <button
                    type="button"
                    onClick={() => setActiveSlug(nextDoc.slug)}
                    className="flex items-center justify-end gap-2 rounded-lg border border-border-default p-3 text-right text-xs font-medium text-text-secondary transition-colors hover:border-accent-primary hover:text-text-primary"
                  >
                    <div>
                      <div className="text-[10px] uppercase text-text-muted">Next</div>
                      <div className="text-text-primary">{nextDoc.title}</div>
                    </div>
                    <ChevronRight className="h-4 w-4 shrink-0" />
                  </button>
                )}
              </div>
            </div>
          </PageFadeIn>

          {/* RIGHT SIDEBAR (220px): On This Page, Progress, Feedback */}
          <aside className="hidden xl:block">
            <div className="sticky top-20 space-y-6">
              <div className="space-y-2">
                <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                  <span>On this page</span>
                  <span className="font-mono">{readingProgress}%</span>
                </div>
                <div className="h-1 w-full overflow-hidden rounded-full bg-bg-secondary">
                  <div
                    className="h-full bg-accent-primary transition-all duration-150"
                    style={{ width: `${readingProgress}%` }}
                  />
                </div>
                <ul className="space-y-1.5 pt-1 text-xs">
                  {currentDoc.sections.map((sec) => {
                    const anchorId = sec.heading.toLowerCase().replace(/[^a-z0-9]+/g, "-");
                    const isActive = activeSectionId === anchorId;
                    return (
                      <li key={sec.heading}>
                        <a
                          href={`#${anchorId}`}
                          onClick={() => setActiveSectionId(anchorId)}
                          className={`block border-l-2 pl-2.5 py-0.5 transition-colors ${
                            isActive
                              ? "border-accent-primary font-medium text-accent-primary"
                              : "border-transparent text-text-muted hover:text-text-primary"
                          }`}
                        >
                          {sec.heading}
                        </a>
                      </li>
                    );
                  })}
                </ul>
              </div>

              <div className="rounded-lg border border-border-default bg-bg-surface p-3.5 space-y-2">
                <p className="text-xs font-medium text-text-primary">Was this page helpful?</p>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setFeedback((f) => ({ ...f, [currentDoc.slug]: "up" }))}
                    className={`rounded border p-1.5 transition-colors ${
                      feedback[currentDoc.slug] === "up"
                        ? "border-status-healthy bg-status-healthy/10 text-status-healthy"
                        : "border-border-default text-text-secondary hover:bg-bg-secondary"
                    }`}
                    aria-label="Helpful"
                  >
                    <ThumbsUp className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setFeedback((f) => ({ ...f, [currentDoc.slug]: "down" }))}
                    className={`rounded border p-1.5 transition-colors ${
                      feedback[currentDoc.slug] === "down"
                        ? "border-status-critical bg-status-critical/10 text-status-critical"
                        : "border-border-default text-text-secondary hover:bg-bg-secondary"
                    }`}
                    aria-label="Not helpful"
                  >
                    <ThumbsDown className="h-3.5 w-3.5" />
                  </button>
                </div>
                {feedback[currentDoc.slug] && (
                  <p className="text-[11px] text-text-muted">Thanks for your feedback.</p>
                )}
              </div>
            </div>
          </aside>
        </div>
      </div>

      {/* Ctrl+K / Cmd+K Expandable Search Modal */}
      <AnimatedModal open={searchOpen} onClose={() => setSearchOpen(false)} maxWidth="max-w-xl">
        <div className="border-b border-border-subtle px-4 py-3 flex items-center gap-2.5">
          <Search className="h-4 w-4 text-accent-primary" />
          <input
            type="text"
            autoFocus
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              setSelectedHitIdx(0);
            }}
            onKeyDown={handleSearchKeyDown}
            placeholder="Search documentation, OTLP setup, CLI commands, API reference..."
            className="flex-1 bg-transparent text-sm text-text-primary placeholder:text-text-muted focus:outline-none"
          />
          <kbd className="rounded border border-border-subtle bg-bg-secondary px-1.5 py-0.5 font-mono text-[10px] text-text-muted">
            ESC
          </kbd>
        </div>
        <div className="max-h-80 overflow-y-auto p-2 space-y-1">
          {searchHits.length === 0 ? (
            <div className="p-6 text-center text-xs text-text-muted">
              No matching documentation sections found.
            </div>
          ) : (
            searchHits.map((hit, idx) => (
              <button
                key={`${hit.slug}-${hit.sectionHeading ?? "page"}-${idx}`}
                type="button"
                onClick={() => selectSearchHit(hit)}
                className={`w-full rounded-lg px-3 py-2.5 text-left transition-colors ${
                  idx === selectedHitIdx ? "bg-accent-primary/10" : "hover:bg-bg-secondary"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-text-primary">
                    {highlightMatch(hit.sectionHeading ?? hit.title, searchQuery)}
                  </span>
                  <span className="rounded bg-bg-secondary px-1.5 py-0.5 text-[10px] text-text-muted">
                    {hit.category}
                  </span>
                </div>
                <p className="mt-0.5 line-clamp-1 text-[11px] text-text-secondary">
                  {highlightMatch(hit.snippet, searchQuery)}
                </p>
              </button>
            ))
          )}
        </div>
      </AnimatedModal>
    </PublicPortalShell>
  );
}

"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Upload } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/ui/Badge";
import { ConfirmationDialog } from "@/components/ui/ConfirmationDialog";
import { PageHeader } from "@/components/ui/PageHeader";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  SignInPrompt,
} from "@/components/ui/StateViews";
import {
  api,
  ApiError,
  KnowledgeDocumentItem,
  KnowledgeSearchHitItem,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function KnowledgeBasePage() {
  const { token, user } = useAuth();
  const [docs, setDocs] = useState<KnowledgeDocumentItem[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [serviceName, setServiceName] = useState("*");
  const [uploading, setUploading] = useState(false);

  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<KnowledgeSearchHitItem[]>([]);
  const [deleteTargetId, setDeleteTargetId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadDocs = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.listKnowledgeDocuments(token);
      setDocs(res.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load documents");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    loadDocs();
  }, [loadDocs]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !file) return;
    setUploading(true);
    setError(null);
    try {
      await api.uploadKnowledgeDocument(token, file, title, serviceName);
      setFile(null);
      setTitle("");
      await loadDocs();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const confirmDelete = async () => {
    const id = deleteTargetId;
    setDeleteTargetId(null);
    if (!token || !id) return;
    try {
      await api.deleteKnowledgeDocument(token, id);
      await loadDocs();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed");
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || query.trim().length < 2) return;
    setError(null);
    try {
      setHits(await api.searchKnowledge(token, query.trim()));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Search failed");
    }
  };

  return (
    <AppShell>
      <div className="flex flex-col gap-5">
        <PageHeader
          title="Knowledge Base"
          subtitle="Upload and index technical runbooks, architecture docs, and postmortems (.md, .txt, .pdf)."
        />

        {!user ? (
          <SignInPrompt feature="the Knowledge Base" />
        ) : (
          <>
            {error && <ErrorState message={error} onRetry={loadDocs} />}

            <section className="bg-surface border border-outline rounded-2xl p-5 space-y-3">
              <h2 className="text-[15px] font-semibold text-on-surface">Upload Documentation</h2>
              <form onSubmit={handleUpload} className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                <input
                  type="file"
                  accept=".md,.txt,.pdf"
                  required
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                  className="text-xs border border-outline rounded-[10px] bg-canvas px-2.5 py-2"
                />
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Document title (optional)"
                  className="rounded-[10px] border border-outline bg-canvas px-3 py-2 text-[13px]"
                />
                <input
                  type="text"
                  value={serviceName}
                  onChange={(e) => setServiceName(e.target.value)}
                  placeholder="Service (* for global)"
                  className="rounded-[10px] border border-outline bg-canvas px-3 py-2 text-[13px] font-mono"
                />
                <button
                  type="submit"
                  disabled={uploading || !file}
                  className="inline-flex items-center justify-center gap-2 rounded-[10px] bg-primary text-on-primary text-xs font-medium px-4 py-2 hover:bg-primary-hover disabled:opacity-50"
                >
                  <Upload className="w-3.5 h-3.5" />
                  {uploading ? "Indexing..." : "Upload & Index"}
                </button>
              </form>
            </section>

            <section className="bg-surface border border-outline rounded-2xl p-5 space-y-3">
              <h2 className="text-[15px] font-semibold text-on-surface">Semantic Search</h2>
              <form onSubmit={handleSearch} className="flex flex-wrap gap-2">
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search runbooks (e.g. database connection pool timeout)..."
                  className="flex-1 min-w-[220px] rounded-[10px] border border-outline bg-canvas px-3 py-2 text-[13px]"
                />
                <button
                  type="submit"
                  className="rounded-[10px] bg-on-surface text-surface text-xs font-medium px-4 py-2"
                >
                  Search Chunks
                </button>
              </form>
              {hits.length > 0 && (
                <div className="space-y-2 text-xs">
                  {hits.map((h) => (
                    <div
                      key={h.chunk_id}
                      className="p-3 rounded-[10px] border border-outline-subtle space-y-1"
                    >
                      <div className="flex justify-between font-medium text-on-surface">
                        <span>
                          {h.document_title} (<span className="font-mono">{h.filename}</span>) ·{" "}
                          <span className="font-mono">{h.service_name}</span>
                        </span>
                        <span className="font-mono text-text-muted tabular-nums">
                          score {h.score}
                        </span>
                      </div>
                      <p className="text-text-secondary">{h.content}</p>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {loading ? (
              <LoadingSkeleton rows={4} />
            ) : docs.length === 0 ? (
              <EmptyState
                title="No documents indexed yet"
                description="Upload a Markdown, TXT, or PDF runbook above to enable RAG retrieval during investigations."
              />
            ) : (
              <section className="bg-surface border border-outline rounded-2xl overflow-x-auto">
                <div className="px-4 py-3 border-b border-outline-subtle text-[13px] font-semibold text-on-surface">
                  Indexed Documents ({docs.length})
                </div>
                <table className="w-full min-w-[640px] text-left border-collapse">
                  <thead>
                    <tr className="bg-surface-secondary border-b border-outline">
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">Title</th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                        Filename
                      </th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                        Service
                      </th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary text-right">
                        Chunks
                      </th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary">
                        Status
                      </th>
                      <th className="px-4 py-2.5 text-xs font-medium text-text-secondary text-right">
                        Actions
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-outline-subtle">
                    {docs.map((d) => (
                      <tr key={d.id} className="hover:bg-canvas transition-colors duration-150">
                        <td className="px-4 py-3 text-[13px] font-medium text-on-surface">
                          {d.title}
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-text-secondary">
                          {d.filename}
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-text-secondary">
                          {d.service_name}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-xs tabular-nums">
                          {d.chunk_count}
                        </td>
                        <td className="px-4 py-3">
                          <StatusBadge status={d.status} />
                        </td>
                        <td className="px-4 py-3 text-right">
                          <button
                            type="button"
                            onClick={() => setDeleteTargetId(d.id)}
                            className="text-xs font-medium text-critical hover:underline"
                          >
                            Delete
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

        <ConfirmationDialog
          open={deleteTargetId !== null}
          title="Delete Knowledge Document"
          description="This will remove the document and all indexed chunks from the knowledge base."
          confirmLabel="Delete Document"
          tone="critical"
          onConfirm={confirmDelete}
          onCancel={() => setDeleteTargetId(null)}
        />
      </div>
    </AppShell>
  );
}

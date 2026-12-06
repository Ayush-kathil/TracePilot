"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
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
  const [error, setError] = useState<string | null>(null);

  const loadDocs = useCallback(async () => {
    if (!token) return;
    setError(null);
    try {
      const res = await api.listKnowledgeDocuments(token);
      setDocs(res.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load documents");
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

  const handleDelete = async (id: string) => {
    if (!token || !window.confirm("Delete this document from the knowledge base?")) return;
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
      const res = await api.searchKnowledge(token, query.trim());
      setHits(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Search failed");
    }
  };

  return (
    <AppShell>
      <div className="max-w-6xl mx-auto space-y-6">
        <header className="border-b border-[var(--border-subtle)] pb-4">
          <h1 className="text-2xl font-semibold tracking-tight">Knowledge Base (RAG)</h1>
          <p className="text-sm text-[var(--text-muted)]">
            Upload runbooks, architecture notes, and postmortems (.md, .txt, .pdf) for investigation retrieval
          </p>
        </header>

        {!user ? (
          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-sm">
            Please{" "}
            <Link href="/login" className="text-blue-600 hover:underline">
              sign in
            </Link>{" "}
            to manage technical documentation.
          </div>
        ) : (
          <>
            {error && (
              <div className="rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700">
                {error}
              </div>
            )}

            <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
              <h2 className="font-semibold text-sm mb-3">Upload Documentation</h2>
              <form onSubmit={handleUpload} className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                <input
                  type="file"
                  accept=".md,.txt,.pdf"
                  required
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                  className="text-xs border border-[var(--border-subtle)] rounded px-2 py-1.5"
                />
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Document title (optional)"
                  className="rounded border border-[var(--border-subtle)] bg-transparent px-3 py-1.5 text-sm"
                />
                <input
                  type="text"
                  value={serviceName}
                  onChange={(e) => setServiceName(e.target.value)}
                  placeholder="Service (* for global)"
                  className="rounded border border-[var(--border-subtle)] bg-transparent px-3 py-1.5 text-sm"
                />
                <button
                  type="submit"
                  disabled={uploading || !file}
                  className="rounded bg-blue-600 text-white text-sm font-medium px-4 py-1.5 hover:bg-blue-700 disabled:opacity-50"
                >
                  {uploading ? "Indexing..." : "Upload & Index"}
                </button>
              </form>
            </section>

            <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-3">
              <h2 className="font-semibold text-sm">Semantic Search Test</h2>
              <form onSubmit={handleSearch} className="flex gap-2">
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search runbooks (e.g. database connection pool timeout)..."
                  className="flex-1 rounded border border-[var(--border-subtle)] bg-transparent px-3 py-1.5 text-sm"
                />
                <button
                  type="submit"
                  className="rounded bg-slate-800 text-white text-sm font-medium px-4 py-1.5"
                >
                  Search
                </button>
              </form>
              {hits.length > 0 && (
                <div className="space-y-2 text-xs">
                  {hits.map((h) => (
                    <div key={h.chunk_id} className="p-3 rounded border border-[var(--border-subtle)]">
                      <div className="flex justify-between font-medium">
                        <span>
                          {h.document_title} ({h.filename}) · Service: {h.service_name}
                        </span>
                        <span className="font-mono">score {h.score}</span>
                      </div>
                      <p className="mt-1 text-[var(--text-muted)]">{h.content}</p>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-x-auto">
              <div className="px-4 py-3 border-b border-[var(--border-subtle)] font-semibold text-sm">
                Indexed Documents ({docs.length})
              </div>
              {docs.length === 0 ? (
                <p className="p-4 text-sm text-[var(--text-muted)]">No documents uploaded yet.</p>
              ) : (
                <table className="w-full text-sm text-left">
                  <thead className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                    <tr>
                      <th className="py-2 px-3">Title</th>
                      <th className="py-2 px-3">Filename</th>
                      <th className="py-2 px-3">Service</th>
                      <th className="py-2 px-3">Chunks</th>
                      <th className="py-2 px-3">Status</th>
                      <th className="py-2 px-3">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {docs.map((d) => (
                      <tr key={d.id}>
                        <td className="py-2 px-3 font-medium">{d.title}</td>
                        <td className="py-2 px-3 font-mono text-xs">{d.filename}</td>
                        <td className="py-2 px-3">{d.service_name}</td>
                        <td className="py-2 px-3">{d.chunk_count}</td>
                        <td className="py-2 px-3">{d.status}</td>
                        <td className="py-2 px-3">
                          <button
                            type="button"
                            onClick={() => handleDelete(d.id)}
                            className="text-xs text-red-600 hover:underline"
                          >
                            Delete
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
          </>
        )}
      </div>
    </AppShell>
  );
}

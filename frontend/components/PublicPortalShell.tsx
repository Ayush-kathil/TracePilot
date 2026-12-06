"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, BookOpen, Menu, Shield, Sparkles, Terminal, X } from "lucide-react";

const PUBLIC_NAV = [
  { href: "/docs", label: "Docs", icon: BookOpen },
  { href: "/integrations", label: "Integrations", icon: Terminal },
  { href: "/status", label: "Status", icon: Activity },
  { href: "/changelog", label: "Changelog", icon: Sparkles },
  { href: "/trust", label: "Trust & Legal", icon: Shield },
];

export function PublicPortalShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="min-h-screen bg-bg-canvas text-text-primary flex flex-col">
      <header className="sticky top-0 z-30 h-14 border-b border-border-default bg-bg-surface/95 backdrop-blur">
        <div className="mx-auto flex h-full max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-6">
            <Link href="/" className="flex items-center gap-2 font-semibold text-text-primary">
              <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-accent-primary text-xs font-bold text-white">
                TP
              </span>
              <span className="text-sm tracking-tight">TracePilot</span>
              <span className="rounded bg-bg-secondary px-1.5 py-0.5 font-mono text-[10px] font-medium text-text-muted">
                Developers
              </span>
            </Link>

            <nav className="hidden md:flex items-center gap-1">
              {PUBLIC_NAV.map((item) => {
                const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
                const Icon = item.icon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                      active
                        ? "bg-accent-primary/10 text-accent-primary"
                        : "text-text-secondary hover:bg-bg-secondary hover:text-text-primary"
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-3">
            <Link
              href="/"
              className="hidden sm:inline-flex items-center rounded-lg border border-border-default bg-bg-surface px-3 py-1.5 text-xs font-medium text-text-primary hover:bg-bg-secondary"
            >
              Open Console
            </Link>
            <button
              type="button"
              onClick={() => setMobileOpen((v) => !v)}
              className="inline-flex md:hidden rounded-lg border border-border-default p-1.5 text-text-secondary"
              aria-label="Toggle navigation"
            >
              {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
          </div>
        </div>

        {mobileOpen && (
          <div className="md:hidden border-b border-border-default bg-bg-surface px-4 py-3 space-y-1">
            {PUBLIC_NAV.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className="block rounded-lg px-3 py-2 text-sm font-medium text-text-secondary hover:bg-bg-secondary"
              >
                {item.label}
              </Link>
            ))}
            <Link
              href="/"
              onClick={() => setMobileOpen(false)}
              className="block rounded-lg px-3 py-2 text-sm font-medium text-accent-primary"
            >
              Open Console
            </Link>
          </div>
        )}
      </header>

      <main className="flex-1">{children}</main>

      <footer className="border-t border-border-default bg-bg-surface py-6">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 sm:px-6 text-xs text-text-muted">
          <span>TracePilot Developer Platform · Vendor-Neutral OpenTelemetry Observability</span>
          <div className="flex flex-wrap items-center gap-4">
            <Link href="/docs" className="hover:text-text-primary">
              Documentation
            </Link>
            <Link href="/status" className="hover:text-text-primary">
              Status
            </Link>
            <Link href="/changelog" className="hover:text-text-primary">
              Changelog
            </Link>
            <Link href="/trust" className="hover:text-text-primary">
              Trust &amp; Security
            </Link>
            <Link href="/legal/privacy" className="hover:text-text-primary">
              Privacy
            </Link>
            <Link href="/legal/terms" className="hover:text-text-primary">
              Terms
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}

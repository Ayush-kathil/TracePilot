"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  LogOut,
  Moon,
  Search,
  ShieldCheck,
  Sun,
} from "lucide-react";
import { useAuth } from "@/lib/auth";

const NAV_ITEMS = [
  { href: "/", label: "Overview Dashboard", icon: Activity, phase: "Active" },
  { href: "/incidents", label: "Incident Management", icon: AlertTriangle, phase: "Active" },
  { href: "/investigation", label: "Investigation Workspace", icon: Search, phase: "Active" },
  { href: "/knowledge", label: "Knowledge Base", icon: Search, phase: "Active" },
  { href: "/explorer", label: "Logs & Metrics Explorer", icon: Activity, phase: "Active" },
  { href: "/traces", label: "Trace Explorer", icon: Search, phase: "Active" },
  { href: "/approvals", label: "Remediation Approvals", icon: ShieldCheck, phase: "Phase 5" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const [dark, setDark] = useState(false);

  const toggleTheme = () => {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
  };

  return (
    <div className="min-h-screen flex bg-[var(--bg-primary)] text-[var(--text-primary)]">
      <aside className="w-64 border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] flex flex-col justify-between p-4">
        <div>
          <div className="flex items-center gap-2 px-2 py-3 mb-6">
            <CheckCircle2 className="w-6 h-6 text-blue-600" />
            <div>
              <p className="font-semibold tracking-tight text-base">TracePilot</p>
              <p className="text-xs text-[var(--text-muted)]">Incident Intelligence</p>
            </div>
          </div>

          <nav className="space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              const available = item.phase === "Active";
              return (
                <Link
                  key={item.href}
                  href={available ? item.href : "#"}
                  aria-disabled={!available}
                  className={`flex items-center justify-between px-3 py-2 rounded-md text-sm transition-colors ${
                    active
                      ? "bg-blue-600 text-white font-medium"
                      : available
                      ? "hover:bg-slate-100 dark:hover:bg-slate-800"
                      : "opacity-50 cursor-not-allowed"
                  }`}
                >
                  <span className="flex items-center gap-2">
                    <Icon className="w-4 h-4" />
                    {item.label}
                  </span>
                  {!available && (
                    <span className="text-[10px] uppercase tracking-wider px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800 text-[var(--text-muted)]">
                      {item.phase}
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="border-t border-[var(--border-subtle)] pt-4 space-y-3">
          <button
            type="button"
            onClick={toggleTheme}
            className="w-full flex items-center justify-between px-3 py-2 text-sm rounded-md border border-[var(--border-subtle)] hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <span>{dark ? "Dark Mode" : "Light Mode"}</span>
            {dark ? <Moon className="w-4 h-4" /> : <Sun className="w-4 h-4" />}
          </button>

          {user ? (
            <div className="px-2 py-1 text-xs space-y-1">
              <p className="font-medium truncate">{user.full_name}</p>
              <p className="text-[var(--text-muted)] truncate">{user.email}</p>
              <p className="text-[var(--text-muted)]">Roles: {user.roles.join(", ")}</p>
              <button
                type="button"
                onClick={logout}
                className="mt-2 inline-flex items-center gap-1.5 text-red-600 hover:underline"
              >
                <LogOut className="w-3.5 h-3.5" />
                Sign out
              </button>
            </div>
          ) : (
            <Link
              href="/login"
              className="block text-center px-3 py-2 rounded-md bg-blue-600 text-white text-sm font-medium hover:bg-blue-700"
            >
              Sign in
            </Link>
          )}
        </div>
      </aside>

      <main className="flex-1 p-6 overflow-y-auto">{children}</main>
    </div>
  );
}

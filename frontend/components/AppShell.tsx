"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  BookOpen,
  FileText,
  GitBranch,
  LayoutDashboard,
  LineChart,
  LogOut,
  Menu,
  Plug,
  Search,
  SearchCheck,
  Server,
  Settings,
  ShieldCheck,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface NavGroup {
  label: string;
  items: Array<{
    href: string;
    label: string;
    icon: React.ComponentType<{ className?: string }>;
    badgeKey?: "activeIncidents";
  }>;
}

const NAV_GROUPS: NavGroup[] = [
  {
    label: "Overview",
    items: [{ href: "/", label: "Dashboard", icon: LayoutDashboard }],
  },
  {
    label: "Observability",
    items: [
      { href: "/explorer", label: "Logs Explorer", icon: FileText },
      { href: "/metrics", label: "Metrics Explorer", icon: LineChart },
      { href: "/traces", label: "Distributed Traces", icon: GitBranch },
      { href: "/services", label: "Services", icon: Server },
    ],
  },
  {
    label: "Incident Management",
    items: [
      {
        href: "/incidents",
        label: "Incidents",
        icon: AlertTriangle,
        badgeKey: "activeIncidents",
      },
      { href: "/anomalies", label: "Anomalies", icon: Activity },
      { href: "/investigation", label: "Investigations", icon: SearchCheck },
      { href: "/approvals", label: "Remediation", icon: ShieldCheck },
    ],
  },
  {
    label: "Knowledge",
    items: [{ href: "/knowledge", label: "Knowledge Base", icon: BookOpen }],
  },
  {
    label: "System",
    items: [
      { href: "/integrations", label: "Integrations", icon: Plug },
      { href: "/docs", label: "Developer Docs", icon: BookOpen },
      { href: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

function getBreadcrumbs(pathname: string): { group: string; page: string } {
  if (pathname === "/") return { group: "Overview", page: "System Overview" };
  if (pathname.startsWith("/incidents/")) {
    return { group: "Incident Management", page: "Incident Details" };
  }
  for (const grp of NAV_GROUPS) {
    for (const item of grp.items) {
      if (item.href !== "/" && pathname.startsWith(item.href)) {
        return { group: grp.label, page: item.label };
      }
    }
  }
  return { group: "TracePilot", page: "Workspace" };
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/);
  if (parts.length === 0 || !parts[0]) return "TP";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { token, user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [activeIncidents, setActiveIncidents] = useState<number | null>(null);
  const [globalQuery, setGlobalQuery] = useState("");

  useEffect(() => {
    if (!token) {
      setActiveIncidents(null);
      return;
    }
    api
      .getIncidentOverview(token)
      .then((ov) => setActiveIncidents(ov.total_active))
      .catch(() => setActiveIncidents(null));
  }, [token, pathname]);

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  const crumbs = getBreadcrumbs(pathname);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = globalQuery.trim();
    if (!q) return;
    if (/^[a-fA-F0-9]{16,64}$/.test(q)) {
      router.push(`/traces?trace_id=${encodeURIComponent(q)}`);
    } else {
      router.push(`/explorer?search=${encodeURIComponent(q)}`);
    }
  };

  const sidebarContent = (
    <div className="flex flex-col justify-between h-full">
      <div className="flex flex-col">
        {/* Brand Header */}
        <div className="h-14 px-5 flex items-center justify-between border-b border-outline-subtle">
          <Link href="/" className="flex items-center gap-2.5">
            <svg
              width="24"
              height="24"
              viewBox="0 0 24 24"
              fill="none"
              aria-hidden="true"
              className="shrink-0"
            >
              <rect x="2" y="2" width="20" height="20" rx="6" fill="#4257D6" />
              <path
                d="M7 12H10.5L12.5 8L14.5 16L16.5 12H18"
                stroke="#FFFFFF"
                strokeWidth="1.75"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <span className="text-[15px] font-semibold text-on-surface tracking-tight">
              TracePilot
            </span>
          </Link>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
            className="lg:hidden p-1 rounded-[10px] text-text-secondary hover:bg-surface-secondary"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Grouped Navigation */}
        <nav aria-label="Primary" className="p-3 flex flex-col gap-4">
          {NAV_GROUPS.map((group) => (
            <div key={group.label} className="flex flex-col gap-0.5">
              <span className="px-3 py-1 text-[11px] font-medium text-text-muted uppercase tracking-wider">
                {group.label}
              </span>
              {group.items.map((item) => {
                const Icon = item.icon;
                const isActive =
                  item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={isActive ? "page" : undefined}
                    className={`flex items-center justify-between gap-2.5 px-3 py-2 rounded-[10px] text-xs font-medium transition-colors duration-150 ${
                      isActive
                        ? "bg-primary-container text-on-primary-container"
                        : "text-text-secondary hover:bg-surface-secondary hover:text-on-surface"
                    }`}
                  >
                    <span className="flex items-center gap-2.5 min-w-0">
                      <Icon
                        className={`w-4 h-4 shrink-0 ${
                          isActive ? "text-primary" : "text-text-secondary"
                        }`}
                      />
                      <span className="truncate">{item.label}</span>
                    </span>
                    {item.badgeKey === "activeIncidents" &&
                      activeIncidents !== null &&
                      activeIncidents > 0 && (
                        <span className="inline-flex items-center justify-center min-w-[20px] h-5 px-1.5 rounded-full bg-critical-container text-on-critical-container text-[11px] font-medium tabular-nums">
                          {activeIncidents}
                        </span>
                      )}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
      </div>

      {/* Sidebar Footer */}
      <div className="p-3 border-t border-outline-subtle">
        {user ? (
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="w-8 h-8 rounded-full bg-primary-container text-on-primary-container flex items-center justify-center text-xs font-medium shrink-0">
                {getInitials(user.full_name)}
              </div>
              <div className="flex flex-col min-w-0">
                <span className="text-xs font-medium text-on-surface truncate">
                  {user.full_name}
                </span>
                <span className="text-[11px] text-text-muted truncate">
                  {user.roles.join(", ")}
                </span>
              </div>
            </div>
            <button
              type="button"
              onClick={logout}
              title="Sign out"
              aria-label="Sign out"
              className="inline-flex items-center justify-center w-8 h-8 rounded-[10px] text-text-secondary hover:bg-surface-secondary hover:text-critical transition-colors duration-150"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        ) : (
          <Link
            href="/login"
            className="block text-center px-3 py-2 rounded-[10px] bg-primary text-on-primary text-xs font-medium hover:bg-primary-hover transition-colors duration-150"
          >
            Sign in
          </Link>
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-canvas text-on-canvas">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:flex-col w-[245px] shrink-0 bg-surface border-r border-outline min-h-screen sticky top-0 h-screen overflow-y-auto">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-on-canvas/40"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative w-[260px] max-w-[85vw] bg-surface border-r border-outline h-full overflow-y-auto z-10">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Header */}
        <header className="h-14 bg-surface border-b border-outline px-4 sm:px-6 flex items-center justify-between gap-4 sticky top-0 z-30">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="lg:hidden inline-flex items-center justify-center w-9 h-9 rounded-[10px] border border-outline bg-surface text-on-surface hover:bg-surface-secondary transition-colors duration-150"
            >
              <Menu className="w-4 h-4" />
            </button>
            <nav
              aria-label="Breadcrumb"
              className="flex items-center gap-2 text-xs font-medium text-text-muted truncate"
            >
              <span className="hidden sm:inline">{crumbs.group}</span>
              <span className="hidden sm:inline" aria-hidden="true">
                /
              </span>
              <span className="text-on-surface truncate">{crumbs.page}</span>
            </nav>
          </div>

          <div className="flex items-center gap-2.5">
            <form onSubmit={handleSearchSubmit} className="hidden md:flex relative items-center w-64">
              <Search className="w-4 h-4 text-text-muted absolute left-3 pointer-events-none" />
              <input
                type="search"
                aria-label="Global search"
                value={globalQuery}
                onChange={(e) => setGlobalQuery(e.target.value)}
                placeholder="Search logs or trace ID..."
                className="w-full pl-9 pr-3 py-1.5 rounded-[10px] bg-canvas border border-outline text-[13px] text-on-surface placeholder:text-text-muted focus:border-primary focus:ring-1 focus:ring-primary focus:outline-none transition-colors duration-150"
              />
            </form>

            <Link
              href="/incidents"
              className="hidden sm:inline-flex items-center gap-1.5 py-1.5 px-3 rounded-[10px] bg-surface border border-outline text-xs font-medium text-on-surface hover:bg-surface-secondary transition-colors duration-150"
            >
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  activeIncidents && activeIncidents > 0 ? "bg-critical" : "bg-healthy"
                }`}
              />
              <span>
                {activeIncidents !== null ? `${activeIncidents} Active` : "Local Mode"}
              </span>
            </Link>
          </div>
        </header>

        {/* Workspace Content */}
        <main className="flex-1 p-4 sm:p-6 max-w-[1440px] w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}

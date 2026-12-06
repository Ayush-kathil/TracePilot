"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { ApiError } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const { login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register(email, fullName, password);
      }
      router.push("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-canvas">
      <div className="w-full max-w-md rounded-2xl border border-outline bg-surface p-6 shadow-[0_1px_2px_rgba(23,32,51,0.04)]">
        <div className="flex items-center gap-2.5 mb-4">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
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
        </div>

        <h1 className="text-xl font-semibold text-on-surface mb-1">
          {mode === "login" ? "Sign in to workspace" : "Create engineering account"}
        </h1>
        <p className="text-[13px] text-text-secondary mb-6">
          {mode === "login"
            ? "Access production observability, incident investigation, and remediation."
            : "New accounts are assigned the read-only viewer role by default."}
        </p>

        {error && (
          <div
            role="alert"
            className="mb-4 rounded-[10px] border border-critical/30 bg-critical-container px-3 py-2 text-[13px] text-on-critical-container"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "register" && (
            <div>
              <label className="block text-xs font-medium text-text-secondary mb-1">
                Full Name
              </label>
              <input
                type="text"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full rounded-[10px] border border-outline bg-canvas px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:ring-1 focus:ring-primary focus:outline-none"
                placeholder="Elena Vance"
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-text-secondary mb-1">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-[10px] border border-outline bg-canvas px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:ring-1 focus:ring-primary focus:outline-none"
              placeholder="engineer@company.com"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-text-secondary mb-1">Password</label>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-[10px] border border-outline bg-canvas px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:ring-1 focus:ring-primary focus:outline-none"
              placeholder="Minimum 8 characters"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-[10px] bg-primary px-4 py-2.5 text-xs font-medium text-on-primary hover:bg-primary-hover disabled:opacity-50 transition-colors duration-150"
          >
            {submitting
              ? "Please wait..."
              : mode === "login"
              ? "Sign In"
              : "Create Account"}
          </button>
        </form>

        <div className="mt-4 text-center text-xs text-text-secondary">
          {mode === "login" ? (
            <button
              type="button"
              onClick={() => setMode("register")}
              className="text-primary hover:text-primary-hover font-medium"
            >
              Need an account? Register
            </button>
          ) : (
            <button
              type="button"
              onClick={() => setMode("login")}
              className="text-primary hover:text-primary-hover font-medium"
            >
              Already have an account? Sign in
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

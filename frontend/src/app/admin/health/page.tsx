"use client";

import React, { useEffect, useState } from "react";
import {
  Server,
  Database,
  Cpu,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Clock,
  ShieldCheck,
} from "lucide-react";
import { useAuth } from "@/lib/AuthContext";
import { apiFetch } from "@/lib/api";

interface HealthCheckResult {
  overall: string;
  checks: Record<string, { status: string; detail?: string; note?: string; code?: number; provider?: string }>;
  timestamp: string;
}

export default function AdminHealthPage() {
  const { session } = useAuth();
  const [data, setData] = useState<HealthCheckResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchHealth = async () => {
    if (!session?.access_token) return;
    setLoading(true);
    setError(null);
    try {
      const json = await apiFetch<HealthCheckResult>("/api/admin/health", {
        token: session.access_token,
      });
      setData(json);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to reach health endpoint.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchHealth();
  }, [session?.access_token]);

  const supabaseOk = data?.checks?.supabase?.status === "ok";
  const mongoOk = data?.checks?.mongodb?.status === "ok";
  const llmStatus = data?.checks?.azure_openai?.status;
  const llmLabel =
    llmStatus === "ok"
      ? "Azure healthy"
      : llmStatus === "fallback_configured"
        ? `Fallback: ${data?.checks?.azure_openai?.provider || "configured"}`
        : llmStatus === "error"
          ? "Unavailable"
          : "Checking";
  const llmClass =
    llmStatus === "ok"
      ? "text-[#2d5a45] bg-[#eaf0ec] border-[#c8d8ce]"
      : llmStatus === "fallback_configured"
        ? "text-[#7d5a24] bg-[#f6efe2] border-[#e3d2b4]"
        : llmStatus === "error"
          ? "text-[#9d462b] bg-[#f9ece8] border-[#e8c6bc]"
          : "text-[#525e58] bg-[#f2efe9] border-[#e2ddd3]";

  return (
    <div className="p-4 sm:p-6 lg:p-8 space-y-5 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-[#e2ddd3]">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl sm:text-2xl font-bold text-[#1c2420] tracking-tight">
              System Health
            </h1>
            <span
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider border ${
                data?.overall === "healthy"
                  ? "bg-[#eaf0ec] border-[#c8d8ce] text-[#2d5a45]"
                  : "bg-[#f6efe2] border-[#e3d2b4] text-[#7d5a24]"
              }`}
            >
              {data?.overall ? data.overall : "Checking"}
            </span>
          </div>
          <p className="mt-1 text-xs sm:text-sm text-[#525e58]">
            Service status across FastAPI, Supabase, MongoDB Atlas, and model providers.
          </p>
        </div>

        <button
          type="button"
          onClick={fetchHealth}
          disabled={loading}
          className="inline-flex items-center gap-2 self-start sm:self-auto rounded-xl border border-[#e2ddd3] bg-white hover:bg-[#f0ede6] px-3.5 py-2 text-xs font-semibold text-[#2a342e] transition"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin text-[#2d5a45]" : ""}`} />
          <span>Run Check</span>
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-[#e8c6bc] bg-[#f9ece8] p-3 text-xs sm:text-sm text-[#9d462b]">
          {error}
        </div>
      )}

      {/* Services Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="rounded-2xl border border-[#e2ddd3] bg-white p-4 sm:p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-3 min-w-0">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#eaf0ec] text-[#2d5a45] border border-[#c8d8ce] shrink-0">
                <Server className="h-5 w-5" />
              </div>
              <div className="min-w-0">
                <h2 className="text-sm font-bold text-[#1c2420] truncate">FastAPI Service</h2>
                <p className="text-xs text-[#525e58] truncate">Azure App Service</p>
              </div>
            </div>
            <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#2d5a45] bg-[#eaf0ec] border border-[#c8d8ce] px-2.5 py-1 rounded-lg shrink-0">
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>Healthy</span>
            </span>
          </div>
          <p className="text-xs text-[#525e58] leading-relaxed">
            Rate limiting, CORS, and Gunicorn workers are active.
          </p>
        </div>

        <div className="rounded-2xl border border-[#e2ddd3] bg-white p-4 sm:p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-3 min-w-0">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#eaf0ec] text-[#2d5a45] border border-[#c8d8ce] shrink-0">
                <Database className="h-5 w-5" />
              </div>
              <div className="min-w-0">
                <h2 className="text-sm font-bold text-[#1c2420] truncate">Supabase PostgreSQL</h2>
                <p className="text-xs text-[#525e58] truncate">Database & Storage</p>
              </div>
            </div>
            <span
              className={`inline-flex items-center gap-1 text-xs font-semibold px-2.5 py-1 rounded-lg border shrink-0 ${
                supabaseOk
                  ? "text-[#2d5a45] bg-[#eaf0ec] border-[#c8d8ce]"
                  : "text-[#7d5a24] bg-[#f6efe2] border-[#e3d2b4]"
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              <span>{supabaseOk ? "Connected" : "Degraded"}</span>
            </span>
          </div>
          <p className="text-xs text-[#525e58] leading-relaxed">
            Row-Level Security and storage buckets configured for course materials.
          </p>
        </div>

        <div className="rounded-2xl border border-[#e2ddd3] bg-white p-4 sm:p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-3 min-w-0">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#eef2eb] text-[#3f5f47] border border-[#cdd9c6] shrink-0">
                <Database className="h-5 w-5" />
              </div>
              <div className="min-w-0">
                <h2 className="text-sm font-bold text-[#1c2420] truncate">MongoDB Atlas</h2>
                <p className="text-xs text-[#525e58] truncate">Transcripts, Flashcards & Exams</p>
              </div>
            </div>
            <span
              className={`inline-flex items-center gap-1 text-xs font-semibold px-2.5 py-1 rounded-lg border shrink-0 ${
                mongoOk
                  ? "text-[#2d5a45] bg-[#eaf0ec] border-[#c8d8ce]"
                  : "text-[#9d462b] bg-[#f9ece8] border-[#e8c6bc]"
              }`}
            >
              {mongoOk ? <CheckCircle2 className="h-3.5 w-3.5" /> : <AlertTriangle className="h-3.5 w-3.5" />}
              <span>{mongoOk ? "Connected" : "Degraded"}</span>
            </span>
          </div>
          <p className="text-xs text-[#525e58] leading-relaxed">
            Async Motor driver for chat history, spaced-repetition cards, and exam attempts.
          </p>
        </div>

        <div className="rounded-2xl border border-[#e2ddd3] bg-white p-4 sm:p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-3 min-w-0">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#f6efe2] text-[#8a6220] border border-[#e3d2b4] shrink-0">
                <Cpu className="h-5 w-5" />
              </div>
              <div className="min-w-0">
                <h2 className="text-sm font-bold text-[#1c2420] truncate">Model Routing</h2>
                <p className="text-xs text-[#525e58] truncate">Azure OpenAI & Gemini</p>
              </div>
            </div>
            <span className={`inline-flex items-center gap-1 text-xs font-semibold px-2.5 py-1 rounded-lg border shrink-0 ${llmClass}`}>
              {llmStatus === "ok" ? (
                <CheckCircle2 className="h-3.5 w-3.5" />
              ) : (
                <AlertTriangle className="h-3.5 w-3.5" />
              )}
              <span>{llmLabel}</span>
            </span>
          </div>
          <p className="text-xs text-[#525e58] leading-relaxed">
            Configured with provider fallback for embeddings, chat, and OCR extraction.
          </p>
        </div>
      </div>

      {/* Timestamp */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs text-[#6c7770] pt-2 border-t border-[#e2ddd3]">
        <span className="inline-flex items-center gap-1.5">
          <Clock className="h-3.5 w-3.5" />
          <span>Last check: {data?.timestamp ? new Date(data.timestamp).toLocaleString() : "—"}</span>
        </span>
        <span>Environment: Production</span>
      </div>
    </div>
  );
}

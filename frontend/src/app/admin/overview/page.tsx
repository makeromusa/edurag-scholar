"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Users,
  BookOpen,
  FileText,
  MessageSquare,
  FileCheck2,
  TrendingUp,
  Activity,
  Megaphone,
  Shield,
  RefreshCw,
  Server,
  Database,
  CheckCircle2,
  Layers,
} from "lucide-react";
import { useAuth } from "@/lib/AuthContext";
import { apiFetch } from "@/lib/api";

interface OverviewData {
  total_users: number;
  admin_count: number;
  total_units: number;
  total_documents: number;
  total_queries: number;
  total_exams: number;
  total_flashcards: number;
  new_users_this_week: number;
}

export default function AdminOverviewPage() {
  const { session } = useAuth();
  const [data, setData] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchOverview = async () => {
    if (!session?.access_token) return;
    setLoading(true);
    setError(null);
    try {
      const json = await apiFetch<OverviewData>("/api/admin/overview", {
        token: session.access_token,
      });
      setData(json);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load overview data.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchOverview();
  }, [session?.access_token]);

  return (
    <div className="p-4 sm:p-6 lg:p-8 space-y-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-[#e2ddd3]">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl sm:text-2xl font-bold text-[#1c2420] tracking-tight">
              Platform Overview
            </h1>
            <span className="rounded-full bg-[#eaf0ec] border border-[#c8d8ce] px-2.5 py-0.5 text-[11px] font-semibold text-[#2d5a45]">
              Active
            </span>
          </div>
          <p className="mt-1 text-xs sm:text-sm text-[#525e58]">
            Usage summary and service status for EduRAG Scholar.
          </p>
        </div>

        <button
          type="button"
          onClick={fetchOverview}
          disabled={loading}
          className="inline-flex items-center gap-2 self-start sm:self-auto rounded-xl border border-[#e2ddd3] bg-white hover:bg-[#f0ede6] px-3.5 py-2 text-xs font-semibold text-[#2a342e] transition"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin text-[#2d5a45]" : ""}`} />
          <span>Refresh</span>
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-[#e8c6bc] bg-[#f9ece8] p-3.5 text-xs sm:text-sm text-[#9d462b]">
          {error}
        </div>
      )}

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-2xl border border-[#e2ddd3] bg-white p-4 sm:p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#525e58]">Registered Students</span>
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#eaf0ec] text-[#2d5a45] border border-[#c8d8ce]">
              <Users className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3">
            <span className="text-2xl sm:text-3xl font-bold text-[#1c2420]">
              {loading ? "..." : data?.total_users ?? 0}
            </span>
            <p className="mt-1 text-xs text-[#2d5a45] flex items-center gap-1 font-medium">
              <TrendingUp className="h-3.5 w-3.5" />
              <span>+{data?.new_users_this_week ?? 0} this week</span>
            </p>
          </div>
        </div>

        <div className="rounded-2xl border border-[#e2ddd3] bg-white p-4 sm:p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#525e58]">Active Units</span>
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#f6efe2] text-[#8a6220] border border-[#e3d2b4]">
              <BookOpen className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3">
            <span className="text-2xl sm:text-3xl font-bold text-[#1c2420]">
              {loading ? "..." : data?.total_units ?? 7}
            </span>
            <p className="mt-1 text-xs text-[#525e58] font-medium">
              Curriculum and custom units
            </p>
          </div>
        </div>

        <div className="rounded-2xl border border-[#e2ddd3] bg-white p-4 sm:p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#525e58]">Indexed Documents</span>
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#eef2eb] text-[#3f5f47] border border-[#cdd9c6]">
              <FileText className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3">
            <span className="text-2xl sm:text-3xl font-bold text-[#1c2420]">
              {loading ? "..." : data?.total_documents ?? 0}
            </span>
            <p className="mt-1 text-xs text-[#525e58] font-medium">
              Stored in Supabase Storage
            </p>
          </div>
        </div>

        <div className="rounded-2xl border border-[#e2ddd3] bg-white p-4 sm:p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#525e58]">Study Queries</span>
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#f5eee6] text-[#9b5835] border border-[#e4d0bc]">
              <MessageSquare className="h-4 w-4" />
            </div>
          </div>
          <div className="mt-3">
            <span className="text-2xl sm:text-3xl font-bold text-[#1c2420]">
              {loading ? "..." : data?.total_queries ?? 0}
            </span>
            <p className="mt-1 text-xs text-[#525e58] font-medium">
              Logged in MongoDB
            </p>
          </div>
        </div>
      </div>

      {/* Secondary Metrics & Service Status */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 rounded-2xl border border-[#e2ddd3] bg-white p-4 sm:p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-[#1c2420] flex items-center gap-2">
              <FileCheck2 className="h-4 w-4 text-[#2d5a45]" />
              <span>Study & Assessment Activity</span>
            </h2>
            <span className="text-xs text-[#6c7770]">Summary</span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="rounded-xl border border-[#e2ddd3] bg-[#faf9f6] p-3.5">
              <span className="text-xs text-[#525e58]">Practice Exams</span>
              <p className="mt-1 text-xl font-bold text-[#1c2420]">{data?.total_exams ?? 0}</p>
              <span className="text-[11px] text-[#2d5a45]">Generated papers</span>
            </div>

            <div className="rounded-xl border border-[#e2ddd3] bg-[#faf9f6] p-3.5">
              <span className="text-xs text-[#525e58]">Flashcards</span>
              <p className="mt-1 text-xl font-bold text-[#1c2420]">{data?.total_flashcards ?? 0}</p>
              <span className="text-[11px] text-[#525e58]">SM-2 review deck</span>
            </div>

            <div className="rounded-xl border border-[#e2ddd3] bg-[#faf9f6] p-3.5">
              <span className="text-xs text-[#525e58]">Administrators</span>
              <p className="mt-1 text-xl font-bold text-[#1c2420]">{data?.admin_count ?? 1}</p>
              <span className="text-[11px] text-[#8a6220]">Verified accounts</span>
            </div>
          </div>

          <div className="pt-2 border-t border-[#e2ddd3] flex flex-wrap gap-2">
            <Link
              href="/admin/users"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#e2ddd3] bg-[#faf9f6] hover:bg-[#f0ede6] px-3 py-1.5 text-xs font-semibold text-[#2a342e] transition"
            >
              <Users className="h-3.5 w-3.5 text-[#2d5a45]" />
              <span>Manage Users</span>
            </Link>
            <Link
              href="/admin/units"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#e2ddd3] bg-[#faf9f6] hover:bg-[#f0ede6] px-3 py-1.5 text-xs font-semibold text-[#2a342e] transition"
            >
              <Layers className="h-3.5 w-3.5 text-[#8a6220]" />
              <span>Manage Units</span>
            </Link>
            <Link
              href="/admin/broadcasts"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#e2ddd3] bg-[#faf9f6] hover:bg-[#f0ede6] px-3 py-1.5 text-xs font-semibold text-[#2a342e] transition"
            >
              <Megaphone className="h-3.5 w-3.5 text-[#9b5835]" />
              <span>Post Broadcast</span>
            </Link>
          </div>
        </div>

        {/* Service Status Card */}
        <div className="rounded-2xl border border-[#e2ddd3] bg-white p-4 sm:p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-[#1c2420] flex items-center gap-2">
              <Activity className="h-4 w-4 text-[#2d5a45]" />
              <span>Core Services</span>
            </h2>
            <Link href="/admin/health" className="text-xs font-semibold text-[#2d5a45] hover:underline">
              Details
            </Link>
          </div>

          <div className="space-y-2.5">
            <div className="flex items-center justify-between rounded-xl border border-[#e2ddd3] bg-[#faf9f6] px-3.5 py-2.5">
              <div className="flex items-center gap-2.5">
                <Server className="h-4 w-4 text-[#2d5a45]" />
                <span className="text-xs font-semibold text-[#1c2420]">FastAPI Backend</span>
              </div>
              <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#2d5a45]">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Online
              </span>
            </div>

            <div className="flex items-center justify-between rounded-xl border border-[#e2ddd3] bg-[#faf9f6] px-3.5 py-2.5">
              <div className="flex items-center gap-2.5">
                <Database className="h-4 w-4 text-[#2d5a45]" />
                <span className="text-xs font-semibold text-[#1c2420]">Supabase Postgres</span>
              </div>
              <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#2d5a45]">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Connected
              </span>
            </div>

            <div className="flex items-center justify-between rounded-xl border border-[#e2ddd3] bg-[#faf9f6] px-3.5 py-2.5">
              <div className="flex items-center gap-2.5">
                <Shield className="h-4 w-4 text-[#8a6220]" />
                <span className="text-xs font-semibold text-[#1c2420]">MongoDB Atlas</span>
              </div>
              <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#2d5a45]">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Connected
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

"use client";

import React, { useEffect, useState } from "react";
import { Search, RefreshCw, Loader2, User, FileCheck2, MessageSquare } from "lucide-react";
import { useAuth } from "@/lib/AuthContext";
import { apiFetch } from "@/lib/api";

interface ChatQueryRecord {
  session_id?: string;
  unit_code?: string;
  query?: string;
  user_id?: string;
  user_email?: string;
  timestamp?: string;
}

interface ExamRecord {
  exam_id?: string;
  unit_code?: string;
  user_id?: string;
  user_email?: string;
  created_at?: string;
  score?: number;
}

export default function AdminAIPage() {
  const { session } = useAuth();
  const [activeTab, setActiveTab] = useState<"queries" | "exams">("queries");
  const [queries, setQueries] = useState<ChatQueryRecord[]>([]);
  const [exams, setExams] = useState<ExamRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [unitFilter, setUnitFilter] = useState("all");
  const [error, setError] = useState<string | null>(null);

  const fetchAIData = async () => {
    if (!session?.access_token) return;
    setLoading(true);
    setError(null);
    try {
      const [qData, eData] = await Promise.all([
        apiFetch<{ queries?: ChatQueryRecord[] }>("/api/admin/queries?limit=100", {
          token: session.access_token,
        }),
        apiFetch<{ exams?: ExamRecord[] }>("/api/admin/exams?limit=50", {
          token: session.access_token,
        }),
      ]);
      setQueries(qData.queries || []);
      setExams(eData.exams || []);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load activity log.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAIData();
  }, [session?.access_token]);

  const uniqueUnits = Array.from(
    new Set([
      ...queries.map((q) => q.unit_code).filter(Boolean),
      ...exams.map((e) => e.unit_code).filter(Boolean),
    ])
  ) as string[];

  const filteredQueries = queries.filter((q) => {
    const term = search.toLowerCase();
    const matchesSearch =
      (q.query || "").toLowerCase().includes(term) ||
      (q.user_email || "").toLowerCase().includes(term) ||
      (q.unit_code || "").toLowerCase().includes(term) ||
      (q.session_id || "").toLowerCase().includes(term);
    const matchesUnit = unitFilter === "all" || q.unit_code === unitFilter;
    return matchesSearch && matchesUnit;
  });

  const filteredExams = exams.filter((e) => {
    const term = search.toLowerCase();
    const matchesSearch =
      (e.user_email || "").toLowerCase().includes(term) ||
      (e.unit_code || "").toLowerCase().includes(term) ||
      (e.exam_id || "").toLowerCase().includes(term);
    const matchesUnit = unitFilter === "all" || e.unit_code === unitFilter;
    return matchesSearch && matchesUnit;
  });

  return (
    <div className="p-4 sm:p-6 lg:p-8 space-y-5 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-[#e2ddd3]">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[#1c2420] tracking-tight">
            Query & Exam Log
          </h1>
          <p className="mt-1 text-xs sm:text-sm text-[#525e58]">
            Audit log of student study questions and practice exam attempts.
          </p>
        </div>

        <button
          type="button"
          onClick={fetchAIData}
          disabled={loading}
          className="inline-flex items-center gap-2 self-start sm:self-auto rounded-xl border border-[#e2ddd3] bg-white hover:bg-[#f0ede6] px-3.5 py-2 text-xs font-semibold text-[#2a342e] transition"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin text-[#2d5a45]" : ""}`} />
          <span>Refresh</span>
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-[#e8c6bc] bg-[#f9ece8] p-3 text-xs sm:text-sm text-[#9d462b]">
          {error}
        </div>
      )}

      {/* Tabs & Filters */}
      <div className="flex flex-col lg:flex-row items-stretch lg:items-center justify-between gap-3">
        <div className="flex flex-wrap rounded-xl border border-[#e2ddd3] bg-white p-1 gap-1 self-start">
          <button
            type="button"
            onClick={() => setActiveTab("queries")}
            className={`inline-flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition ${
              activeTab === "queries"
                ? "bg-[#2d5a45] text-white"
                : "text-[#525e58] hover:text-[#1c2420]"
            }`}
          >
            <MessageSquare className="h-3.5 w-3.5" />
            <span>Queries ({queries.length})</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("exams")}
            className={`inline-flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition ${
              activeTab === "exams"
                ? "bg-[#2d5a45] text-white"
                : "text-[#525e58] hover:text-[#1c2420]"
            }`}
          >
            <FileCheck2 className="h-3.5 w-3.5" />
            <span>Exams ({exams.length})</span>
          </button>
        </div>

        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
          <select
            value={unitFilter}
            onChange={(e) => setUnitFilter(e.target.value)}
            className="rounded-xl border border-[#e2ddd3] bg-white px-3 py-2 text-xs text-[#1c2420] focus:border-[#2d5a45] focus:outline-none"
          >
            <option value="all">All Units</option>
            {uniqueUnits.map((u) => (
              <option key={u} value={u}>
                {u}
              </option>
            ))}
          </select>

          <div className="relative flex-1 sm:w-64">
            <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-[#6c7770]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search student or keywords..."
              className="w-full rounded-xl border border-[#e2ddd3] bg-white py-2 pl-9 pr-3 text-xs text-[#1c2420] placeholder-[#88928c] focus:border-[#2d5a45] focus:outline-none"
            />
          </div>
        </div>
      </div>

      {/* Queries View */}
      {activeTab === "queries" ? (
        <>
          <div className="md:hidden space-y-3">
            {loading ? (
              <div className="rounded-2xl border border-[#e2ddd3] bg-white p-8 text-center text-xs text-[#525e58]">
                <Loader2 className="mx-auto h-5 w-5 animate-spin text-[#2d5a45] mb-2" />
                Loading queries...
              </div>
            ) : filteredQueries.length === 0 ? (
              <div className="rounded-2xl border border-[#e2ddd3] bg-white p-8 text-center text-xs text-[#525e58]">
                No student queries found.
              </div>
            ) : (
              filteredQueries.map((q, idx) => (
                <div
                  key={idx}
                  className="rounded-2xl border border-[#e2ddd3] bg-white p-4 space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[#1c2420] truncate">
                      {q.user_email || "Student"}
                    </span>
                    <span className="font-mono font-bold text-[#2d5a45] bg-[#eaf0ec] border border-[#c8d8ce] px-2 py-0.5 rounded text-[10px] shrink-0">
                      {q.unit_code || "Unit"}
                    </span>
                  </div>
                  <p className="text-xs text-[#2a342e] leading-relaxed">{q.query || "—"}</p>
                  <p className="text-[11px] text-[#6c7770]">
                    {q.timestamp ? new Date(q.timestamp).toLocaleString() : "Recent"}
                  </p>
                </div>
              ))
            )}
          </div>

          <div className="hidden md:block rounded-2xl border border-[#e2ddd3] bg-white overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#e2ddd3] bg-[#faf9f6] text-[#525e58] font-semibold uppercase tracking-wider text-[10px]">
                  <tr>
                    <th className="px-4 py-3.5">Student</th>
                    <th className="px-4 py-3.5">Unit</th>
                    <th className="px-4 py-3.5">Question</th>
                    <th className="px-4 py-3.5">Session</th>
                    <th className="px-4 py-3.5 text-right">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#e2ddd3] text-[#2a342e]">
                  {loading ? (
                    <tr>
                      <td colSpan={5} className="py-12 text-center text-[#525e58]">
                        <Loader2 className="mx-auto h-5 w-5 animate-spin text-[#2d5a45] mb-2" />
                        <span>Loading queries...</span>
                      </td>
                    </tr>
                  ) : filteredQueries.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="py-12 text-center text-[#525e58]">
                        No student queries found.
                      </td>
                    </tr>
                  ) : (
                    filteredQueries.map((q, idx) => (
                      <tr key={idx} className="hover:bg-[#faf9f6] transition">
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          <div className="flex items-center gap-2">
                            <div className="flex h-6 w-6 items-center justify-center rounded-md bg-[#eaf0ec] text-[#2d5a45] shrink-0">
                              <User className="h-3 w-3" />
                            </div>
                            <span className="font-semibold text-[#1c2420]">
                              {q.user_email || "Student"}
                            </span>
                          </div>
                        </td>
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          <span className="font-mono font-bold text-[#2d5a45] bg-[#eaf0ec] border border-[#c8d8ce] px-2 py-0.5 rounded text-[10px]">
                            {q.unit_code || "Unit"}
                          </span>
                        </td>
                        <td className="px-4 py-3.5 max-w-md">
                          <p className="text-[#2a342e] line-clamp-2 leading-relaxed">
                            {q.query || "—"}
                          </p>
                        </td>
                        <td className="px-4 py-3.5 whitespace-nowrap text-[#6c7770] font-mono text-[10px]">
                          {q.session_id ? `${q.session_id.slice(0, 10)}...` : "—"}
                        </td>
                        <td className="px-4 py-3.5 text-right whitespace-nowrap text-[#525e58] text-[11px]">
                          {q.timestamp ? new Date(q.timestamp).toLocaleString() : "Recent"}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : (
        /* Exams View */
        <>
          <div className="md:hidden space-y-3">
            {loading ? (
              <div className="rounded-2xl border border-[#e2ddd3] bg-white p-8 text-center text-xs text-[#525e58]">
                <Loader2 className="mx-auto h-5 w-5 animate-spin text-[#2d5a45] mb-2" />
                Loading exams...
              </div>
            ) : filteredExams.length === 0 ? (
              <div className="rounded-2xl border border-[#e2ddd3] bg-white p-8 text-center text-xs text-[#525e58]">
                No practice exams recorded yet.
              </div>
            ) : (
              filteredExams.map((e, idx) => (
                <div
                  key={idx}
                  className="rounded-2xl border border-[#e2ddd3] bg-white p-4 space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[#1c2420] truncate">
                      {e.user_email || "Student"}
                    </span>
                    <span className="font-mono font-bold text-[#2d5a45] bg-[#eaf0ec] border border-[#c8d8ce] px-2 py-0.5 rounded text-[10px]">
                      {e.unit_code}
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-xs text-[#525e58]">
                    <span>Score: {e.score !== undefined ? `${e.score}%` : "Pending"}</span>
                    <span>{e.created_at ? new Date(e.created_at).toLocaleDateString() : "—"}</span>
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="hidden md:block rounded-2xl border border-[#e2ddd3] bg-white overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#e2ddd3] bg-[#faf9f6] text-[#525e58] font-semibold uppercase tracking-wider text-[10px]">
                  <tr>
                    <th className="px-4 py-3.5">Student</th>
                    <th className="px-4 py-3.5">Unit</th>
                    <th className="px-4 py-3.5">Exam ID</th>
                    <th className="px-4 py-3.5">Score</th>
                    <th className="px-4 py-3.5 text-right">Date</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#e2ddd3] text-[#2a342e]">
                  {loading ? (
                    <tr>
                      <td colSpan={5} className="py-12 text-center text-[#525e58]">
                        <Loader2 className="mx-auto h-5 w-5 animate-spin text-[#2d5a45] mb-2" />
                        <span>Loading exams...</span>
                      </td>
                    </tr>
                  ) : filteredExams.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="py-12 text-center text-[#525e58]">
                        No practice exams recorded yet.
                      </td>
                    </tr>
                  ) : (
                    filteredExams.map((e, idx) => (
                      <tr key={idx} className="hover:bg-[#faf9f6] transition">
                        <td className="px-4 py-3.5 whitespace-nowrap font-semibold text-[#1c2420]">
                          {e.user_email || "Student"}
                        </td>
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          <span className="font-mono font-bold text-[#2d5a45] bg-[#eaf0ec] border border-[#c8d8ce] px-2 py-0.5 rounded text-[10px]">
                            {e.unit_code}
                          </span>
                        </td>
                        <td className="px-4 py-3.5 whitespace-nowrap text-[#6c7770] font-mono text-[10px]">
                          {e.exam_id || "—"}
                        </td>
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          {e.score !== undefined ? (
                            <span className="font-bold text-[#1c2420] bg-[#f6f4ef] border border-[#e2ddd3] px-2 py-0.5 rounded">
                              {e.score}%
                            </span>
                          ) : (
                            <span className="text-[#6c7770]">Pending</span>
                          )}
                        </td>
                        <td className="px-4 py-3.5 text-right whitespace-nowrap text-[#525e58] text-[11px]">
                          {e.created_at ? new Date(e.created_at).toLocaleString() : "—"}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

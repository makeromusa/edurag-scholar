"use client";

import React, { useEffect, useState } from "react";
import {
  Plus,
  Search,
  FileText,
  Trash2,
  CheckCircle2,
  RefreshCw,
  Loader2,
  AlertCircle,
  Check,
  X,
  Clock,
  User,
} from "lucide-react";
import { useAuth } from "@/lib/AuthContext";
import { apiFetch } from "@/lib/api";

interface UnitItem {
  id: string;
  code: string;
  name: string;
  lecturer?: string;
  venue?: string;
  doc_count?: number;
  is_system_unit?: boolean;
  status?: string;
  creator_email?: string | null;
  created_by?: string | null;
}

export default function AdminUnitsPage() {
  const { session } = useAuth();
  const [units, setUnits] = useState<UnitItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [filter, setFilter] = useState<"all" | "pending" | "system" | "custom">("all");

  const [isAddOpen, setIsAddOpen] = useState(false);
  const [newCode, setNewCode] = useState("");
  const [newName, setNewName] = useState("");
  const [newLecturer, setNewLecturer] = useState("");
  const [newVenue, setNewVenue] = useState("Main Campus");
  const [creating, setCreating] = useState(false);

  const fetchUnits = async () => {
    if (!session?.access_token) return;
    setLoading(true);
    setMessage(null);
    try {
      const json = await apiFetch<{ units?: UnitItem[] }>("/api/admin/units", {
        token: session.access_token,
      });
      setUnits(json.units || []);
    } catch (e: unknown) {
      setMessage({
        type: "error",
        text: e instanceof Error ? e.message : "Failed to load units.",
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchUnits();
  }, [session?.access_token]);

  const handleCreateUnit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session?.access_token) return;
    setCreating(true);
    setMessage(null);
    const code = newCode.trim().toUpperCase();
    const name = newName.trim();
    const lecturer = newLecturer.trim() || "Faculty Lecturer";

    try {
      await apiFetch("/api/admin/units", {
        method: "POST",
        token: session.access_token,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code, name, lecturer, venue: newVenue, is_system_unit: true }),
      });
      setMessage({ type: "success", text: `Unit ${code} (${name}) added.` });
      setNewCode("");
      setNewName("");
      setNewLecturer("");
      setIsAddOpen(false);
      fetchUnits();
    } catch (e: unknown) {
      setMessage({
        type: "error",
        text: e instanceof Error ? e.message : "Failed to create unit.",
      });
    } finally {
      setCreating(false);
    }
  };

  const handleDeleteUnit = async (unit: UnitItem) => {
    if (!session?.access_token) return;
    if (!confirm(`Delete unit ${unit.code}? This cannot be undone.`)) return;

    setActionLoading(unit.code);
    try {
      await apiFetch(`/api/admin/units/${unit.code}`, {
        method: "DELETE",
        token: session.access_token,
      });
      setUnits((prev) => prev.filter((u) => u.code !== unit.code));
      setMessage({ type: "success", text: `Unit ${unit.code} deleted.` });
    } catch (e: unknown) {
      setMessage({
        type: "error",
        text: e instanceof Error ? e.message : "Deletion failed.",
      });
    } finally {
      setActionLoading(null);
    }
  };

  const handleApproveUnit = async (unit: UnitItem) => {
    if (!session?.access_token) return;
    setActionLoading(unit.code);
    try {
      await apiFetch(`/api/admin/units/${unit.code}/approve`, {
        method: "POST",
        token: session.access_token,
      });
      setMessage({ type: "success", text: `Unit ${unit.code} approved.` });
      fetchUnits();
    } catch (e: unknown) {
      setMessage({
        type: "error",
        text: e instanceof Error ? e.message : "Approval failed.",
      });
    } finally {
      setActionLoading(null);
    }
  };

  const handleRejectUnit = async (unit: UnitItem) => {
    if (!session?.access_token) return;
    if (!confirm(`Reject and remove ${unit.code}?`)) return;
    setActionLoading(unit.code);
    try {
      await apiFetch(`/api/admin/units/${unit.code}/reject`, {
        method: "POST",
        token: session.access_token,
      });
      setUnits((prev) => prev.filter((u) => u.code !== unit.code));
      setMessage({ type: "success", text: `Unit ${unit.code} rejected.` });
    } catch (e: unknown) {
      setMessage({
        type: "error",
        text: e instanceof Error ? e.message : "Rejection failed.",
      });
    } finally {
      setActionLoading(null);
    }
  };

  const pendingCount = units.filter((u) => u.status === "pending_approval").length;

  const filtered = units.filter((u) => {
    const q = search.toLowerCase();
    const matchQuery =
      (u.code || "").toLowerCase().includes(q) ||
      (u.name || "").toLowerCase().includes(q) ||
      (u.lecturer || "").toLowerCase().includes(q);
    if (!matchQuery) return false;
    if (filter === "pending") return u.status === "pending_approval";
    if (filter === "system") return u.is_system_unit;
    if (filter === "custom") return !u.is_system_unit;
    return true;
  });

  return (
    <div className="p-4 sm:p-6 lg:p-8 space-y-5 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-[#e2ddd3]">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl sm:text-2xl font-bold text-[#1c2420] tracking-tight">
              Units & Curriculum
            </h1>
            <span className="rounded-full bg-[#eaf0ec] border border-[#c8d8ce] px-2.5 py-0.5 text-[11px] font-semibold text-[#2d5a45]">
              {units.filter((u) => u.status === "active").length} Active
            </span>
            {pendingCount > 0 && (
              <span className="rounded-full bg-[#f6efe2] border border-[#e3d2b4] px-2.5 py-0.5 text-[11px] font-semibold text-[#7d5a24]">
                {pendingCount} Pending
              </span>
            )}
          </div>
          <p className="mt-1 text-xs sm:text-sm text-[#525e58]">
            Manage course units, approve student requests, and track indexed materials.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setIsAddOpen(!isAddOpen)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#2d5a45] hover:bg-[#214434] px-3.5 py-2 text-xs font-semibold text-white transition"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Add Unit</span>
          </button>
          <button
            type="button"
            onClick={fetchUnits}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-xl border border-[#e2ddd3] bg-white hover:bg-[#f0ede6] px-3.5 py-2 text-xs font-semibold text-[#2a342e] transition"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin text-[#2d5a45]" : ""}`} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {message && (
        <div
          className={`rounded-xl p-3 text-xs sm:text-sm flex items-center gap-2 border ${
            message.type === "success"
              ? "border-[#c8d8ce] bg-[#eaf0ec] text-[#1f4332]"
              : "border-[#e8c6bc] bg-[#f9ece8] text-[#9d462b]"
          }`}
        >
          {message.type === "success" ? (
            <CheckCircle2 className="h-4 w-4 shrink-0" />
          ) : (
            <AlertCircle className="h-4 w-4 shrink-0" />
          )}
          <span>{message.text}</span>
        </div>
      )}

      {isAddOpen && (
        <form
          onSubmit={handleCreateUnit}
          className="rounded-2xl border border-[#c8d8ce] bg-white p-4 sm:p-5 space-y-4"
        >
          <h2 className="text-sm font-bold text-[#1c2420]">New Curriculum Unit</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div>
              <label className="block text-[11px] font-semibold text-[#525e58] mb-1">
                Unit Code
              </label>
              <input
                type="text"
                required
                value={newCode}
                onChange={(e) => setNewCode(e.target.value)}
                placeholder="e.g. SCS 3207"
                className="w-full rounded-xl border border-[#e2ddd3] bg-[#faf9f6] px-3 py-2 text-xs text-[#1c2420] focus:border-[#2d5a45] focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-[#525e58] mb-1">
                Unit Title
              </label>
              <input
                type="text"
                required
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="e.g. Operating Systems"
                className="w-full rounded-xl border border-[#e2ddd3] bg-[#faf9f6] px-3 py-2 text-xs text-[#1c2420] focus:border-[#2d5a45] focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-[#525e58] mb-1">
                Lecturer
              </label>
              <input
                type="text"
                value={newLecturer}
                onChange={(e) => setNewLecturer(e.target.value)}
                placeholder="Dr. Miriti"
                className="w-full rounded-xl border border-[#e2ddd3] bg-[#faf9f6] px-3 py-2 text-xs text-[#1c2420] focus:border-[#2d5a45] focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-[#525e58] mb-1">
                Venue
              </label>
              <input
                type="text"
                value={newVenue}
                onChange={(e) => setNewVenue(e.target.value)}
                placeholder="Main Campus"
                className="w-full rounded-xl border border-[#e2ddd3] bg-[#faf9f6] px-3 py-2 text-xs text-[#1c2420] focus:border-[#2d5a45] focus:outline-none"
              />
            </div>
          </div>
          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => setIsAddOpen(false)}
              className="rounded-xl border border-[#e2ddd3] px-3.5 py-2 text-xs font-semibold text-[#525e58] hover:bg-[#f0ede6]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={creating}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#2d5a45] hover:bg-[#214434] px-4 py-2 text-xs font-semibold text-white disabled:opacity-60"
            >
              {creating && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              <span>Save Unit</span>
            </button>
          </div>
        </form>
      )}

      {/* Search & Filter */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-[#6c7770]" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by code, title, or lecturer..."
            className="w-full rounded-xl border border-[#e2ddd3] bg-white py-2 pl-9 pr-3 text-xs sm:text-sm text-[#1c2420] placeholder-[#88928c] focus:border-[#2d5a45] focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap rounded-xl border border-[#e2ddd3] bg-white p-1 gap-1 self-start sm:self-auto">
          {(
            [
              { key: "all", label: "All" },
              { key: "pending", label: `Pending (${pendingCount})` },
              { key: "system", label: "Curriculum" },
              { key: "custom", label: "Student" },
            ] as const
          ).map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setFilter(tab.key)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                filter === tab.key
                  ? "bg-[#2d5a45] text-white"
                  : "text-[#525e58] hover:text-[#1c2420]"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Units Grid */}
      {loading ? (
        <div className="rounded-2xl border border-[#e2ddd3] bg-white p-10 text-center text-xs text-[#525e58]">
          <Loader2 className="mx-auto h-5 w-5 animate-spin text-[#2d5a45] mb-2" />
          Loading units...
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-[#e2ddd3] bg-white p-10 text-center text-xs text-[#525e58]">
          No units match your filter.
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((unit) => {
            const isPending = unit.status === "pending_approval";
            return (
              <div
                key={unit.code}
                className={`rounded-2xl border bg-white p-4 sm:p-5 flex flex-col justify-between gap-4 ${
                  isPending ? "border-[#e3d2b4]" : "border-[#e2ddd3]"
                }`}
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-[#2d5a45] bg-[#eaf0ec] border border-[#c8d8ce] px-2 py-0.5 rounded-md">
                      {unit.code}
                    </span>
                    {isPending ? (
                      <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#7d5a24] bg-[#f6efe2] border border-[#e3d2b4] px-2 py-0.5 rounded-full">
                        <Clock className="h-3 w-3" />
                        Pending
                      </span>
                    ) : (
                      <span className="text-[11px] font-medium text-[#525e58]">
                        {unit.is_system_unit ? "Curriculum" : "Custom"}
                      </span>
                    )}
                  </div>

                  <h3 className="text-sm font-bold text-[#1c2420] leading-snug">{unit.name}</h3>

                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[#525e58]">
                    {unit.lecturer && (
                      <span className="inline-flex items-center gap-1">
                        <User className="h-3 w-3" />
                        {unit.lecturer}
                      </span>
                    )}
                    <span className="inline-flex items-center gap-1">
                      <FileText className="h-3 w-3" />
                      {unit.doc_count ?? 0} docs
                    </span>
                  </div>
                </div>

                <div className="flex items-center justify-end gap-2 pt-3 border-t border-[#e2ddd3]">
                  {isPending ? (
                    <>
                      <button
                        type="button"
                        onClick={() => handleApproveUnit(unit)}
                        disabled={actionLoading === unit.code}
                        className="inline-flex items-center gap-1 rounded-lg bg-[#2d5a45] hover:bg-[#214434] px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        <Check className="h-3.5 w-3.5" />
                        Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => handleRejectUnit(unit)}
                        disabled={actionLoading === unit.code}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#e8c6bc] bg-[#f9ece8] px-3 py-1.5 text-xs font-semibold text-[#b45b3e]"
                      >
                        <X className="h-3.5 w-3.5" />
                        Reject
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      onClick={() => handleDeleteUnit(unit)}
                      disabled={actionLoading === unit.code}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#e2ddd3] px-2.5 py-1.5 text-xs font-semibold text-[#525e58] hover:text-[#b45b3e] hover:border-[#e8c6bc] hover:bg-[#f9ece8] transition"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      <span>Delete</span>
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

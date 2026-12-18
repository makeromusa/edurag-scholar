"use client";

import React, { useEffect, useState } from "react";
import {
  Trash2,
  CheckCircle2,
  RefreshCw,
  Loader2,
  AlertCircle,
  Radio,
  Send,
} from "lucide-react";
import { useAuth } from "@/lib/AuthContext";
import { apiFetch } from "@/lib/api";

interface BroadcastItem {
  id: string;
  title: string;
  body: string;
  target?: string;
  created_by?: string;
  created_at?: string;
  is_active?: boolean;
}

const TARGET_OPTIONS = [
  { value: "all", label: "All Students" },
  { value: "SMA 2114", label: "SMA 2114 Only" },
  { value: "SCS 3201", label: "SCS 3201 Only" },
  { value: "SCS 3203", label: "SCS 3203 Only" },
  { value: "SCS 3205", label: "SCS 3205 Only" },
  { value: "SCS 3207", label: "SCS 3207 Only" },
  { value: "SCS 3209", label: "SCS 3209 Only" },
  { value: "CSC 3211", label: "CSC 3211 Only" },
];

export default function AdminBroadcastsPage() {
  const { session } = useAuth();
  const [broadcasts, setBroadcasts] = useState<BroadcastItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [target, setTarget] = useState("all");

  const fetchBroadcasts = async () => {
    if (!session?.access_token) return;
    setLoading(true);
    setMessage(null);
    try {
      const json = await apiFetch<{ broadcasts?: BroadcastItem[] }>("/api/admin/broadcasts", {
        token: session.access_token,
      });
      setBroadcasts(json.broadcasts || []);
    } catch (e: unknown) {
      setMessage({
        type: "error",
        text: e instanceof Error ? e.message : "Failed to load broadcasts.",
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchBroadcasts();
  }, [session?.access_token]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session?.access_token) return;
    setCreating(true);
    setMessage(null);

    try {
      await apiFetch("/api/admin/broadcasts", {
        method: "POST",
        token: session.access_token,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: title.trim(), body: body.trim(), target }),
      });
      setMessage({ type: "success", text: "Broadcast published to student portals." });
      setTitle("");
      setBody("");
      fetchBroadcasts();
    } catch (e: unknown) {
      setMessage({
        type: "error",
        text: e instanceof Error ? e.message : "Failed to publish broadcast.",
      });
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!session?.access_token) return;
    if (!confirm("Remove this broadcast?")) return;

    try {
      await apiFetch(`/api/admin/broadcasts/${id}`, {
        method: "DELETE",
        token: session.access_token,
      });
      setBroadcasts((prev) => prev.filter((b) => b.id !== id));
      setMessage({ type: "success", text: "Broadcast removed." });
    } catch (e: unknown) {
      setMessage({
        type: "error",
        text: e instanceof Error ? e.message : "Deletion failed.",
      });
    }
  };

  return (
    <div className="p-4 sm:p-6 lg:p-8 space-y-5 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-[#e2ddd3]">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[#1c2420] tracking-tight">
            Announcements & Broadcasts
          </h1>
          <p className="mt-1 text-xs sm:text-sm text-[#525e58]">
            Publish schedule updates, exam notices, and revision reminders to students.
          </p>
        </div>

        <button
          type="button"
          onClick={fetchBroadcasts}
          disabled={loading}
          className="inline-flex items-center gap-2 self-start sm:self-auto rounded-xl border border-[#e2ddd3] bg-white hover:bg-[#f0ede6] px-3.5 py-2 text-xs font-semibold text-[#2a342e] transition"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin text-[#2d5a45]" : ""}`} />
          <span>Refresh</span>
        </button>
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

      {/* Composer */}
      <form
        onSubmit={handleCreate}
        className="rounded-2xl border border-[#e2ddd3] bg-white p-4 sm:p-5 space-y-4"
      >
        <div className="flex items-center gap-2 pb-2 border-b border-[#e2ddd3]">
          <Radio className="h-4 w-4 text-[#2d5a45]" />
          <h2 className="text-xs font-bold text-[#1c2420] uppercase tracking-wider">
            New Announcement
          </h2>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="sm:col-span-2">
            <label className="text-xs font-semibold text-[#2a342e]">Title</label>
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. SCS 3207 CAT II moved to Thursday 10:00 AM"
              className="mt-1 w-full rounded-xl border border-[#e2ddd3] bg-[#faf9f6] px-3 py-2 text-xs sm:text-sm text-[#1c2420] placeholder-[#88928c] focus:border-[#2d5a45] focus:outline-none"
            />
          </div>

          <div>
            <label className="text-xs font-semibold text-[#2a342e]">Audience</label>
            <select
              value={target}
              onChange={(e) => setTarget(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#e2ddd3] bg-[#faf9f6] px-3 py-2 text-xs sm:text-sm text-[#1c2420] focus:border-[#2d5a45] focus:outline-none"
            >
              {TARGET_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label className="text-xs font-semibold text-[#2a342e]">Message</label>
          <textarea
            required
            rows={3}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Write the announcement details..."
            className="mt-1 w-full rounded-xl border border-[#e2ddd3] bg-[#faf9f6] px-3 py-2 text-xs sm:text-sm text-[#1c2420] placeholder-[#88928c] focus:border-[#2d5a45] focus:outline-none leading-relaxed"
          />
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={creating}
            className="inline-flex items-center gap-2 rounded-xl bg-[#2d5a45] hover:bg-[#214434] px-4 py-2 text-xs font-semibold text-white transition disabled:opacity-50"
          >
            {creating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            <span>Publish Broadcast</span>
          </button>
        </div>
      </form>

      {/* History */}
      <div className="space-y-3">
        <h2 className="text-xs font-bold text-[#525e58] uppercase tracking-wider">
          Published Announcements
        </h2>

        {loading ? (
          <div className="rounded-2xl border border-[#e2ddd3] bg-white py-10 text-center text-xs text-[#525e58]">
            <Loader2 className="mx-auto h-5 w-5 animate-spin text-[#2d5a45] mb-2" />
            <span>Loading broadcasts...</span>
          </div>
        ) : broadcasts.length === 0 ? (
          <div className="rounded-2xl border border-[#e2ddd3] bg-white p-8 text-center text-[#525e58] text-xs">
            No active broadcasts published.
          </div>
        ) : (
          broadcasts.map((b) => (
            <div
              key={b.id}
              className="rounded-2xl border border-[#e2ddd3] bg-white p-4 flex flex-col sm:flex-row sm:items-start justify-between gap-3"
            >
              <div className="space-y-1.5 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-bold text-[#1c2420] text-sm">{b.title}</span>
                  <span className="text-[11px] font-mono text-[#2d5a45] bg-[#eaf0ec] border border-[#c8d8ce] px-2 py-0.5 rounded">
                    {b.target === "all" ? "All Students" : b.target}
                  </span>
                </div>
                <p className="text-xs sm:text-sm text-[#2a342e] leading-relaxed whitespace-pre-wrap">
                  {b.body}
                </p>
                <p className="text-[11px] text-[#6c7770]">
                  Posted by {b.created_by || "Admin"} ·{" "}
                  {b.created_at ? new Date(b.created_at).toLocaleString() : "Recently"}
                </p>
              </div>

              <button
                type="button"
                onClick={() => handleDelete(b.id)}
                className="self-end sm:self-start p-1.5 text-[#6c7770] hover:text-[#b45b3e] hover:bg-[#f9ece8] rounded-lg transition"
                title="Remove broadcast"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

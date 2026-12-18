"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import {
  Key,
  Plus,
  Trash2,
  Copy,
  Check,
  Shield,
  Lock,
  Terminal,
  Loader2,
  AlertTriangle,
  ArrowLeft,
  RefreshCw,
} from "lucide-react";
import { useAuth } from "@/lib/AuthContext";
import { API_URL, apiFetch } from "@/lib/api";

interface ApiKeyItem {
  id: string;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at?: string | null;
  api_key?: string | null;
}

const SUPER_ADMIN_EMAIL = "makeromusa17@gmail.com";

export default function AdminApiKeysPage() {
  const { user, session } = useAuth();
  const [keys, setKeys] = useState<ApiKeyItem[]>([]);
  const [newKeyName, setNewKeyName] = useState("");
  const [createdKey, setCreatedKey] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [isCreating, setIsCreating] = useState(false);
  const [copiedKey, setCopiedKey] = useState(false);
  const [copiedCurl, setCopiedCurl] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isSuperAdmin = (user?.email || "").toLowerCase() === SUPER_ADMIN_EMAIL.toLowerCase();

  useEffect(() => {
    if (!session?.access_token || !isSuperAdmin) return;
    fetchKeys();
  }, [session?.access_token, isSuperAdmin]);

  const fetchKeys = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<ApiKeyItem[]>("/api/v1/auth/keys", {
        token: session?.access_token,
      });
      setKeys(data);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load API keys.");
    } finally {
      setLoading(false);
    }
  };

  const handleCreateKey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newKeyName.trim()) return;

    setIsCreating(true);
    setError(null);
    try {
      const data = await apiFetch<ApiKeyItem>("/api/v1/auth/keys", {
        method: "POST",
        token: session?.access_token,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: newKeyName.trim() }),
      });
      setCreatedKey(data.api_key || null);
      setKeys([data, ...keys]);
      setNewKeyName("");
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not generate key.");
    } finally {
      setIsCreating(false);
    }
  };

  const handleRevokeKey = async (keyId: string) => {
    if (!confirm("Revoke this API key permanently? Active integrations will stop working.")) {
      return;
    }
    try {
      await apiFetch(`/api/v1/auth/keys/${keyId}`, {
        method: "DELETE",
        token: session?.access_token,
      });
      setKeys(keys.filter((k) => k.id !== keyId));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not revoke key.");
    }
  };

  const copyToClipboard = async (text: string, isCurl = false) => {
    try {
      await navigator.clipboard.writeText(text);
      if (isCurl) {
        setCopiedCurl(true);
        setTimeout(() => setCopiedCurl(false), 2000);
      } else {
        setCopiedKey(true);
        setTimeout(() => setCopiedKey(false), 2000);
      }
    } catch {}
  };

  if (!isSuperAdmin) {
    return (
      <div className="flex min-h-[60vh] w-full items-center justify-center p-6">
        <div className="max-w-md w-full rounded-2xl border border-[#e2ddd3] bg-white p-6 sm:p-8 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[#f9ece8] border border-[#e8c6bc] text-[#b45b3e] mb-4">
            <Lock className="h-6 w-6" />
          </div>
          <h2 className="text-lg font-bold text-[#1c2420]">Owner Access Required</h2>
          <p className="mt-2 text-xs sm:text-sm text-[#525e58] leading-relaxed">
            API key management is restricted to the primary owner (
            <span className="text-[#2d5a45] font-mono text-xs">{SUPER_ADMIN_EMAIL}</span>).
          </p>
          <div className="mt-6">
            <Link
              href="/admin/overview"
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#2d5a45] hover:bg-[#214434] px-4 py-2 text-xs font-semibold text-white transition"
            >
              <ArrowLeft className="h-4 w-4" />
              <span>Back to Overview</span>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const sampleCurl = `curl -X POST "${API_URL}/api/v1/chat" \\
  -H "X-API-Key: ${createdKey || "edurag_live_YOUR_KEY"}" \\
  -H "Content-Type: application/json" \\
  -d '{
    "unit_code": "SCS 3201",
    "query": "Explain ACID properties and transaction isolation levels",
    "deep_search": true
  }'`;

  return (
    <div className="p-4 sm:p-6 lg:p-8 max-w-6xl mx-auto space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#e2ddd3] pb-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#eaf0ec] border border-[#c8d8ce] text-[#2d5a45] shrink-0">
            <Key className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl sm:text-2xl font-bold text-[#1c2420] tracking-tight">
              Developer API Keys
            </h1>
            <p className="text-xs sm:text-sm text-[#525e58]">
              Issue and revoke REST API keys for external integrations.
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={fetchKeys}
          className="inline-flex items-center gap-1.5 self-start sm:self-auto rounded-xl border border-[#e2ddd3] bg-white px-3.5 py-2 text-xs font-semibold text-[#2a342e] hover:bg-[#f0ede6] transition"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin text-[#2d5a45]" : ""}`} />
          <span>Refresh</span>
        </button>
      </div>

      {createdKey && (
        <div className="rounded-2xl border border-[#c8d8ce] bg-[#eaf0ec] p-4 space-y-2">
          <div className="flex items-center gap-2 text-[#1f4332] font-semibold text-xs">
            <Shield className="h-4 w-4" />
            <span>API key created. Copy it now—it will not be shown again:</span>
          </div>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl bg-white border border-[#c8d8ce] p-3 font-mono text-xs text-[#1c2420] break-all">
            <span>{createdKey}</span>
            <button
              type="button"
              onClick={() => copyToClipboard(createdKey)}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#2d5a45] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#214434] transition shrink-0"
            >
              {copiedKey ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
              <span>{copiedKey ? "Copied" : "Copy Key"}</span>
            </button>
          </div>
        </div>
      )}

      {/* Create Key */}
      <div className="rounded-2xl border border-[#e2ddd3] bg-white p-4 sm:p-5 space-y-3">
        <h2 className="text-xs font-bold uppercase tracking-wider text-[#525e58]">Issue New Key</h2>
        <form onSubmit={handleCreateKey} className="flex flex-col sm:flex-row gap-3">
          <input
            type="text"
            required
            value={newKeyName}
            onChange={(e) => setNewKeyName(e.target.value)}
            placeholder="Key label (e.g. Research Script, Course Bot)"
            className="flex-1 rounded-xl border border-[#e2ddd3] bg-[#faf9f6] px-3.5 py-2 text-xs sm:text-sm text-[#1c2420] placeholder-[#88928c] focus:border-[#2d5a45] focus:outline-none"
          />
          <button
            type="submit"
            disabled={isCreating || !newKeyName.trim()}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#2d5a45] hover:bg-[#214434] px-5 py-2 text-xs font-semibold text-white transition disabled:opacity-50 shrink-0"
          >
            {isCreating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
            <span>Issue Key</span>
          </button>
        </form>
      </div>

      {/* Keys List */}
      <div className="rounded-2xl border border-[#e2ddd3] bg-white p-4 sm:p-5 space-y-4">
        <h2 className="text-xs font-bold uppercase tracking-wider text-[#525e58]">
          Active Keys ({keys.length})
        </h2>

        {error && (
          <div className="flex items-center gap-2 rounded-xl border border-[#e8c6bc] bg-[#f9ece8] p-3 text-xs text-[#9d462b]">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {loading ? (
          <div className="p-6 text-center text-xs text-[#525e58]">Loading keys...</div>
        ) : keys.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#e2ddd3] p-6 text-center text-xs text-[#525e58]">
            No API keys issued yet.
          </div>
        ) : (
          <>
            <div className="md:hidden space-y-3">
              {keys.map((k) => (
                <div
                  key={k.id}
                  className="rounded-xl border border-[#e2ddd3] bg-[#faf9f6] p-3.5 flex items-center justify-between gap-3"
                >
                  <div className="min-w-0 space-y-1">
                    <p className="font-semibold text-xs text-[#1c2420] truncate">{k.name}</p>
                    <p className="font-mono text-[11px] text-[#2d5a45]">{k.prefix}</p>
                    <p className="text-[11px] text-[#6c7770]">
                      Created {k.created_at ? new Date(k.created_at).toLocaleDateString() : "—"}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleRevokeKey(k.id)}
                    className="rounded-lg p-2 text-[#6c7770] hover:text-[#b45b3e] hover:bg-[#f9ece8] transition"
                    title="Revoke Key"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>

            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#e2ddd3] text-[#525e58] text-[10px] uppercase tracking-wider">
                    <th className="pb-3 px-3">Label</th>
                    <th className="pb-3 px-3">Prefix</th>
                    <th className="pb-3 px-3">Created</th>
                    <th className="pb-3 px-3">Last Used</th>
                    <th className="pb-3 px-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#e2ddd3]">
                  {keys.map((k) => (
                    <tr key={k.id} className="hover:bg-[#faf9f6] transition">
                      <td className="py-3 px-3 font-semibold text-[#1c2420]">{k.name}</td>
                      <td className="py-3 px-3 font-mono text-[11px] text-[#2d5a45]">
                        <span className="rounded bg-[#eaf0ec] border border-[#c8d8ce] px-2 py-0.5">
                          {k.prefix}
                        </span>
                      </td>
                      <td className="py-3 px-3 text-[#525e58] text-[11px]">
                        {k.created_at ? new Date(k.created_at).toLocaleDateString() : "—"}
                      </td>
                      <td className="py-3 px-3 text-[#525e58] text-[11px]">
                        {k.last_used_at ? new Date(k.last_used_at).toLocaleDateString() : "Never"}
                      </td>
                      <td className="py-3 px-3 text-right">
                        <button
                          type="button"
                          onClick={() => handleRevokeKey(k.id)}
                          className="rounded-lg p-1.5 text-[#6c7770] hover:text-[#b45b3e] hover:bg-[#f9ece8] transition"
                          title="Revoke Key"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>

      {/* Quickstart */}
      <div className="rounded-2xl border border-[#e2ddd3] bg-white p-4 sm:p-5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-xs font-bold uppercase tracking-wider text-[#525e58] flex items-center gap-2">
            <Terminal className="h-4 w-4 text-[#2d5a45]" />
            <span>REST v1 Quickstart</span>
          </h2>
          <button
            type="button"
            onClick={() => copyToClipboard(sampleCurl, true)}
            className="inline-flex items-center gap-1.5 text-xs text-[#2d5a45] hover:underline font-semibold"
          >
            {copiedCurl ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            <span>{copiedCurl ? "Copied" : "Copy cURL"}</span>
          </button>
        </div>

        <pre className="overflow-x-auto rounded-xl bg-[#1c2420] p-4 text-[11px] font-mono text-[#e8ece9] leading-relaxed">
          {sampleCurl}
        </pre>
      </div>
    </div>
  );
}

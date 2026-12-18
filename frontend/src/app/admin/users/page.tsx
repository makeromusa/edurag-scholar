"use client";

import React, { useEffect, useState } from "react";
import {
  Search,
  Shield,
  Trash2,
  CheckCircle2,
  XCircle,
  RefreshCw,
  Loader2,
  UserCheck,
} from "lucide-react";
import { useAuth } from "@/lib/AuthContext";
import { apiFetch } from "@/lib/api";

interface UserProfile {
  id: string;
  email: string;
  full_name?: string;
  is_admin: boolean;
  enrolled_units?: string[];
  created_at?: string;
  last_sign_in_at?: string | null;
}

const SUPER_ADMIN_EMAIL = "makeromusa17@gmail.com";

export default function AdminUsersPage() {
  const { session } = useAuth();
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<"all" | "admin" | "student">("all");
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const fetchUsers = async () => {
    if (!session?.access_token) return;
    setLoading(true);
    setMessage(null);
    try {
      const json = await apiFetch<{ users?: UserProfile[] }>("/api/admin/users", {
        token: session.access_token,
      });
      setUsers(json.users || []);
    } catch (e: unknown) {
      setMessage({
        type: "error",
        text: e instanceof Error ? e.message : "Failed to load users.",
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchUsers();
  }, [session?.access_token]);

  const toggleAdmin = async (user: UserProfile) => {
    if (!session?.access_token) return;
    if (user.email === SUPER_ADMIN_EMAIL) {
      alert("Super Admin role cannot be modified.");
      return;
    }

    const nextRole = !user.is_admin;
    const confirmMsg = nextRole
      ? `Promote ${user.email} to Administrator?`
      : `Revoke administrator privileges for ${user.email}?`;

    if (!confirm(confirmMsg)) return;

    setActionLoading(user.id);
    try {
      await apiFetch(`/api/admin/users/${user.id}`, {
        method: "PATCH",
        token: session.access_token,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_admin: nextRole }),
      });
      setUsers((prev) =>
        prev.map((u) => (u.id === user.id ? { ...u, is_admin: nextRole } : u))
      );
      setMessage({ type: "success", text: `Updated privileges for ${user.email}.` });
    } catch (e: unknown) {
      setMessage({
        type: "error",
        text: e instanceof Error ? e.message : "Action failed.",
      });
    } finally {
      setActionLoading(null);
    }
  };

  const deleteUser = async (user: UserProfile) => {
    if (!session?.access_token) return;
    if (user.email === SUPER_ADMIN_EMAIL) {
      alert("Super Admin account cannot be deleted.");
      return;
    }

    if (!confirm(`Permanently delete account for ${user.email}? This action is irreversible.`)) {
      return;
    }

    setActionLoading(user.id);
    try {
      await apiFetch(`/api/admin/users/${user.id}`, {
        method: "DELETE",
        token: session.access_token,
      });
      setUsers((prev) => prev.filter((u) => u.id !== user.id));
      setMessage({ type: "success", text: `Account for ${user.email} deleted.` });
    } catch (e: unknown) {
      setMessage({
        type: "error",
        text: e instanceof Error ? e.message : "Deletion failed.",
      });
    } finally {
      setActionLoading(null);
    }
  };

  const filtered = users.filter((u) => {
    const q = search.toLowerCase();
    const matchQuery =
      (u.email || "").toLowerCase().includes(q) ||
      (u.full_name || "").toLowerCase().includes(q);
    if (!matchQuery) return false;
    if (roleFilter === "admin") return u.is_admin || u.email === SUPER_ADMIN_EMAIL;
    if (roleFilter === "student") return !u.is_admin && u.email !== SUPER_ADMIN_EMAIL;
    return true;
  });

  const renderRoleBadge = (u: UserProfile) => {
    const isSuperAdmin = u.email === SUPER_ADMIN_EMAIL;
    const isAdminRole = u.is_admin || isSuperAdmin;
    if (isSuperAdmin) {
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-[#f6efe2] border border-[#e3d2b4] px-2.5 py-0.5 text-[11px] font-semibold text-[#7d5a24]">
          <Shield className="h-3 w-3" />
          <span>Super Admin</span>
        </span>
      );
    }
    if (isAdminRole) {
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-[#eaf0ec] border border-[#c8d8ce] px-2.5 py-0.5 text-[11px] font-semibold text-[#2d5a45]">
          <Shield className="h-3 w-3" />
          <span>Admin</span>
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-[#f2efe9] border border-[#e2ddd3] px-2.5 py-0.5 text-[11px] font-medium text-[#4b554e]">
        <UserCheck className="h-3 w-3" />
        <span>Student</span>
      </span>
    );
  };

  return (
    <div className="p-4 sm:p-6 lg:p-8 space-y-5 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-[#e2ddd3]">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl sm:text-2xl font-bold text-[#1c2420] tracking-tight">
              Students & Users
            </h1>
            <span className="rounded-full bg-[#eaf0ec] border border-[#c8d8ce] px-2.5 py-0.5 text-[11px] font-semibold text-[#2d5a45]">
              {users.length} Registered
            </span>
          </div>
          <p className="mt-1 text-xs sm:text-sm text-[#525e58]">
            Manage student accounts, admin roles, and unit enrollments.
          </p>
        </div>

        <button
          type="button"
          onClick={fetchUsers}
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
            <XCircle className="h-4 w-4 shrink-0" />
          )}
          <span>{message.text}</span>
        </div>
      )}

      {/* Search & Filter */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-[#6c7770]" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by email or name..."
            className="w-full rounded-xl border border-[#e2ddd3] bg-white py-2 pl-9 pr-3 text-xs sm:text-sm text-[#1c2420] placeholder-[#88928c] focus:border-[#2d5a45] focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap rounded-xl border border-[#e2ddd3] bg-white p-1 gap-1 self-start sm:self-auto">
          {(["all", "student", "admin"] as const).map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setRoleFilter(tab)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition capitalize ${
                roleFilter === tab
                  ? "bg-[#2d5a45] text-white"
                  : "text-[#525e58] hover:text-[#1c2420]"
              }`}
            >
              {tab === "all" ? `All (${users.length})` : tab === "student" ? "Students" : "Admins"}
            </button>
          ))}
        </div>
      </div>

      {/* Mobile Card List (< md) */}
      <div className="md:hidden space-y-3">
        {loading ? (
          <div className="rounded-2xl border border-[#e2ddd3] bg-white p-8 text-center text-xs text-[#525e58]">
            <Loader2 className="mx-auto h-5 w-5 animate-spin text-[#2d5a45] mb-2" />
            Loading users...
          </div>
        ) : filtered.length === 0 ? (
          <div className="rounded-2xl border border-[#e2ddd3] bg-white p-8 text-center text-xs text-[#525e58]">
            No users match your filter.
          </div>
        ) : (
          filtered.map((u) => {
            const isSuperAdmin = u.email === SUPER_ADMIN_EMAIL;
            const isAdminRole = u.is_admin || isSuperAdmin;
            const units = u.enrolled_units || [];
            const lastSignIn = u.last_sign_in_at ? new Date(u.last_sign_in_at) : null;

            return (
              <div
                key={u.id}
                className="rounded-2xl border border-[#e2ddd3] bg-white p-4 space-y-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="font-semibold text-sm text-[#1c2420] truncate">
                      {u.full_name || "Student"}
                    </p>
                    <p className="text-xs text-[#525e58] truncate">{u.email}</p>
                  </div>
                  {renderRoleBadge(u)}
                </div>

                <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[#525e58]">
                  <span>
                    Last login: {lastSignIn ? lastSignIn.toLocaleDateString() : "Never"}
                  </span>
                  <span>
                    Joined: {u.created_at ? new Date(u.created_at).toLocaleDateString() : "—"}
                  </span>
                </div>

                {units.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {units.slice(0, 4).map((c) => (
                      <span
                        key={c}
                        className="rounded bg-[#f6f4ef] border border-[#e2ddd3] px-1.5 py-0.5 text-[10px] font-semibold text-[#2a342e]"
                      >
                        {c}
                      </span>
                    ))}
                    {units.length > 4 && (
                      <span className="text-[10px] text-[#525e58] self-center">
                        +{units.length - 4} more
                      </span>
                    )}
                  </div>
                )}

                {!isSuperAdmin && (
                  <div className="flex items-center justify-end gap-2 pt-2 border-t border-[#e2ddd3]">
                    <button
                      type="button"
                      onClick={() => toggleAdmin(u)}
                      disabled={actionLoading === u.id}
                      className="rounded-lg border border-[#e2ddd3] bg-[#faf9f6] px-3 py-1.5 text-xs font-semibold text-[#2a342e]"
                    >
                      {isAdminRole ? "Demote" : "Make Admin"}
                    </button>
                    <button
                      type="button"
                      onClick={() => deleteUser(u)}
                      disabled={actionLoading === u.id}
                      className="rounded-lg border border-[#e8c6bc] bg-[#f9ece8] px-2.5 py-1.5 text-xs font-semibold text-[#b45b3e]"
                      aria-label={`Delete ${u.email}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* Desktop Table (>= md) */}
      <div className="hidden md:block rounded-2xl border border-[#e2ddd3] bg-white overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#e2ddd3] bg-[#faf9f6] text-[#525e58] font-semibold uppercase tracking-wider text-[10px]">
              <tr>
                <th className="px-4 py-3.5">User</th>
                <th className="px-4 py-3.5">Role</th>
                <th className="px-4 py-3.5">Last Sign-In</th>
                <th className="px-4 py-3.5">Enrolled Units</th>
                <th className="px-4 py-3.5">Registered</th>
                <th className="px-4 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#e2ddd3] text-[#2a342e]">
              {loading ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-[#525e58]">
                    <Loader2 className="mx-auto h-5 w-5 animate-spin text-[#2d5a45] mb-2" />
                    <span>Loading users...</span>
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-[#525e58]">
                    No users matching criteria.
                  </td>
                </tr>
              ) : (
                filtered.map((u) => {
                  const isSuperAdmin = u.email === SUPER_ADMIN_EMAIL;
                  const isAdminRole = u.is_admin || isSuperAdmin;
                  const units = u.enrolled_units || [];
                  const lastSignIn = u.last_sign_in_at ? new Date(u.last_sign_in_at) : null;

                  return (
                    <tr key={u.id} className="hover:bg-[#faf9f6] transition">
                      <td className="px-4 py-3.5">
                        <div className="flex items-center gap-2.5">
                          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#eaf0ec] text-[#2d5a45] font-bold text-xs uppercase shrink-0">
                            {(u.full_name || u.email || "U").slice(0, 2)}
                          </div>
                          <div className="min-w-0">
                            <p className="font-semibold text-[#1c2420] truncate">
                              {u.full_name || "Student"}
                            </p>
                            <p className="text-[11px] text-[#525e58] truncate">{u.email}</p>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap">{renderRoleBadge(u)}</td>
                      <td className="px-4 py-3.5 whitespace-nowrap text-[#525e58]">
                        {lastSignIn ? lastSignIn.toLocaleString() : "—"}
                      </td>
                      <td className="px-4 py-3.5">
                        {units.length === 0 ? (
                          <span className="text-[11px] text-[#88928c] italic">None</span>
                        ) : (
                          <div className="flex flex-wrap gap-1 max-w-xs">
                            {units.slice(0, 4).map((c) => (
                              <span
                                key={c}
                                className="rounded bg-[#f6f4ef] border border-[#e2ddd3] px-1.5 py-0.5 text-[10px] font-semibold text-[#2a342e]"
                              >
                                {c}
                              </span>
                            ))}
                            {units.length > 4 && (
                              <span className="text-[10px] text-[#525e58] self-center">
                                +{units.length - 4}
                              </span>
                            )}
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap text-[#525e58] text-[11px]">
                        {u.created_at ? new Date(u.created_at).toLocaleDateString() : "—"}
                      </td>
                      <td className="px-4 py-3.5 text-right whitespace-nowrap">
                        {!isSuperAdmin && (
                          <div className="flex items-center justify-end gap-1.5">
                            <button
                              type="button"
                              onClick={() => toggleAdmin(u)}
                              disabled={actionLoading === u.id}
                              className="rounded-lg border border-[#e2ddd3] px-2.5 py-1 text-[11px] font-semibold text-[#2a342e] hover:bg-[#f0ede6] transition"
                            >
                              {isAdminRole ? "Demote" : "Make Admin"}
                            </button>
                            <button
                              type="button"
                              onClick={() => deleteUser(u)}
                              disabled={actionLoading === u.id}
                              className="rounded-lg p-1.5 text-[#6c7770] hover:text-[#b45b3e] hover:bg-[#f9ece8] transition"
                              title="Delete user account"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

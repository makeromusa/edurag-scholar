"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  Users,
  BookOpen,
  MessageSquare,
  Activity,
  Megaphone,
  Shield,
  ArrowLeft,
  LogOut,
  ChevronRight,
  Loader2,
  Lock,
  Key,
  Menu,
  X,
} from "lucide-react";
import { useAuth } from "@/lib/AuthContext";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: string;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/admin/overview", label: "Overview", icon: LayoutDashboard },
  { href: "/admin/users", label: "Students & Users", icon: Users },
  { href: "/admin/units", label: "Units & Content", icon: BookOpen },
  { href: "/admin/ai", label: "Query & Exam Log", icon: MessageSquare },
  { href: "/admin/health", label: "System Health", icon: Activity },
  { href: "/admin/broadcasts", label: "Broadcasts", icon: Megaphone },
];

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { user, isAdmin, isLoading, signOut } = useAuth();
  const [mounted, setMounted] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    setMobileMenuOpen(false);
  }, [pathname]);

  const isSuperAdminEmail = user?.email === "makeromusa17@gmail.com";
  const hasAdminAccess = isAdmin || isSuperAdminEmail;

  if (!mounted || isLoading) {
    return (
      <div className="flex min-h-dvh w-full items-center justify-center bg-[#f6f4ef] text-[#1c2420]">
        <div className="flex flex-col items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#eaf0ec] border border-[#c8d8ce] text-[#2d5a45]">
            <Shield className="h-6 w-6" />
          </div>
          <p className="text-sm font-medium text-[#4b554e]">Verifying admin session...</p>
          <Loader2 className="h-4 w-4 animate-spin text-[#2d5a45]" />
        </div>
      </div>
    );
  }

  if (!user || !hasAdminAccess) {
    return (
      <div className="flex min-h-dvh w-full items-center justify-center bg-[#f6f4ef] p-4 text-[#1c2420]">
        <div className="max-w-md w-full rounded-2xl border border-[#e2ddd3] bg-white p-6 sm:p-8 text-center shadow-sm">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[#f9ece8] border border-[#e8c6bc] text-[#b45b3e] mb-4">
            <Lock className="h-7 w-7" />
          </div>
          <h2 className="text-xl font-bold text-[#1c2420] tracking-tight">Access Restricted</h2>
          <p className="mt-2 text-sm text-[#4b554e] leading-relaxed">
            The EduRAG administration portal is restricted to verified administrators (
            <span className="text-[#2d5a45] font-mono text-xs">makeromusa17@gmail.com</span>). Your
            current session does not have admin privileges.
          </p>
          <div className="mt-6">
            <Link
              href="/"
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#2d5a45] hover:bg-[#214434] py-2.5 px-4 text-sm font-semibold text-white transition"
            >
              <ArrowLeft className="h-4 w-4" />
              <span>Return to Workspace</span>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const allNavItems: NavItem[] = [
    ...NAV_ITEMS,
    ...(isSuperAdminEmail
      ? [{ href: "/admin/api-keys", label: "Developer API Keys", icon: Key, badge: "Owner" }]
      : []),
  ];

  const renderSidebarContent = () => (
    <>
      <div className="h-16 px-5 border-b border-[#e2ddd3] flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#2d5a45] text-white">
            <Shield className="h-4 w-4" />
          </div>
          <div>
            <h1 className="text-xs font-bold tracking-wider text-[#1c2420] uppercase">
              EduRAG Admin
            </h1>
            <p className="text-[11px] text-[#525e58] font-medium">Administration</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setMobileMenuOpen(false)}
          className="lg:hidden rounded-lg p-1.5 text-[#525e58] hover:bg-[#f0ede6]"
          aria-label="Close navigation menu"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="px-4 py-3 border-b border-[#e2ddd3] bg-[#f9f7f2] shrink-0">
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-[#2d5a45]" />
          <span className="text-[11px] font-semibold text-[#2d5a45] truncate">
            {isSuperAdminEmail ? "Super Admin" : "Administrator"}
          </span>
        </div>
        <p className="text-[11px] text-[#525e58] truncate mt-0.5">{user.email}</p>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto" aria-label="Admin navigation">
        {allNavItems.map((item) => {
          const isActive =
            pathname === item.href ||
            (item.href !== "/admin/overview" && pathname.startsWith(item.href));
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center justify-between px-3 py-2.5 rounded-xl text-sm lg:text-xs font-semibold transition group ${
                isActive
                  ? "bg-[#eaf0ec] text-[#1f4332] border border-[#c8d8ce]"
                  : "text-[#4b554e] hover:text-[#1c2420] hover:bg-[#f0ede6]"
              }`}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <Icon
                  className={`h-4 w-4 shrink-0 transition ${
                    isActive ? "text-[#2d5a45]" : "text-[#6c7770] group-hover:text-[#1c2420]"
                  }`}
                />
                <span className="truncate">{item.label}</span>
              </div>
              {item.badge ? (
                <span className="text-[10px] font-semibold uppercase tracking-wider text-[#7d5a24] bg-[#f6efe2] border border-[#e3d2b4] px-1.5 py-0.5 rounded">
                  {item.badge}
                </span>
              ) : (
                <ChevronRight
                  className={`h-3.5 w-3.5 shrink-0 transition ${
                    isActive ? "opacity-100 text-[#2d5a45]" : "opacity-0 group-hover:opacity-100 text-[#88928c]"
                  }`}
                />
              )}
            </Link>
          );
        })}
      </nav>

      <div className="p-3 border-t border-[#e2ddd3] space-y-1.5 shrink-0">
        <Link
          href="/"
          className="flex w-full items-center gap-2 rounded-xl border border-[#e2ddd3] bg-[#faf9f6] hover:bg-[#f0ede6] px-3 py-2.5 text-xs font-semibold text-[#2a342e] transition"
        >
          <ArrowLeft className="h-3.5 w-3.5 text-[#2d5a45]" />
          <span>Back to Study Workspace</span>
        </Link>
        <button
          type="button"
          onClick={() => signOut()}
          className="flex w-full items-center gap-2 rounded-xl px-3 py-2.5 text-xs font-semibold text-[#525e58] hover:bg-[#f9ece8] hover:text-[#b45b3e] transition"
        >
          <LogOut className="h-3.5 w-3.5" />
          <span>Sign Out</span>
        </button>
      </div>
    </>
  );

  return (
    <div className="flex min-h-dvh w-full flex-col lg:flex-row bg-[#f6f4ef] text-[#1c2420] font-sans">
      {/* Mobile Top Header */}
      <header className="lg:hidden sticky top-0 z-30 flex h-14 items-center justify-between border-b border-[#e2ddd3] bg-white/95 px-4 backdrop-blur-sm">
        <div className="flex items-center gap-2.5 min-w-0">
          <button
            type="button"
            onClick={() => setMobileMenuOpen(true)}
            className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#e2ddd3] bg-[#faf9f6] text-[#1c2420] hover:bg-[#f0ede6]"
            aria-label="Open admin menu"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div className="flex items-center gap-2 min-w-0">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#2d5a45] text-white shrink-0">
              <Shield className="h-3.5 w-3.5" />
            </div>
            <span className="text-sm font-bold text-[#1c2420] truncate">EduRAG Admin</span>
          </div>
        </div>
        <Link
          href="/"
          className="inline-flex items-center gap-1 rounded-lg border border-[#e2ddd3] bg-[#faf9f6] px-2.5 py-1.5 text-xs font-semibold text-[#2a342e]"
        >
          <ArrowLeft className="h-3.5 w-3.5 text-[#2d5a45]" />
          <span>App</span>
        </Link>
      </header>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-[#1c2420]/40 backdrop-blur-xs"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="relative z-10 flex w-72 max-w-[82vw] flex-col bg-white border-r border-[#e2ddd3] shadow-xl">
            {renderSidebarContent()}
          </aside>
        </div>
      )}

      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex w-64 border-r border-[#e2ddd3] bg-white flex-col shrink-0 sticky top-0 h-dvh">
        {renderSidebarContent()}
      </aside>

      {/* Main Content */}
      <main className="flex-1 min-w-0 bg-[#f6f4ef]">
        <div className="w-full">{children}</div>
      </main>
    </div>
  );
}

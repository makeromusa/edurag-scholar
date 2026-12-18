"use client";

import React, { useState, useEffect, Suspense } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Lock, ArrowLeft } from "lucide-react";
import { AcademicVaultModal } from "@/components/AcademicVaultModal";
import { DEFAULT_UNITS } from "@/lib/constants";
import { Unit } from "@/components/Sidebar";
import { useAuth } from "@/lib/AuthContext";
import { AuthGuard } from "@/components/AuthGuard";

const SUPER_ADMIN_EMAIL = "makeromusa17@gmail.com";

function VaultContent() {
  const searchParams = useSearchParams();
  const { user, session, profile, isAdmin, isLoading } = useAuth();
  const [units, setUnits] = useState<Unit[]>(DEFAULT_UNITS);

  const initialUnit = searchParams.get("unit") || "SCS 3207";
  const [selectedUnit, setSelectedUnit] = useState<string>(initialUnit);

  const isSuperAdmin = (user?.email || "").toLowerCase() === SUPER_ADMIN_EMAIL;
  const hasAdminAccess = isAdmin || isSuperAdmin;

  useEffect(() => {
    const urlUnit = searchParams.get("unit");
    if (urlUnit) {
      setSelectedUnit(urlUnit);
    } else {
      const saved = localStorage.getItem("edurag_last_unit");
      if (saved) setSelectedUnit(saved);
    }
  }, [searchParams]);

  useEffect(() => {
    if (!hasAdminAccess) return;
    const fetchUnits = async () => {
      try {
        const apiUrl =
          process.env.NEXT_PUBLIC_API_URL ||
          "https://edurag-openai-musa-cpewa9epdmagg8b4.uaenorth-01.azurewebsites.net";
        const headers: Record<string, string> = {};
        if (session?.access_token) headers["Authorization"] = `Bearer ${session.access_token}`;
        const res = await fetch(`${apiUrl}/api/units`, { headers });
        if (res.ok) {
          const data = await res.json();
          if (data.units && data.units.length > 0) setUnits(data.units);
        }
      } catch (e) {
        console.error("Backend offline, using defaults", e);
      }
    };
    fetchUnits();
  }, [session?.access_token, hasAdminAccess]);

  if (!isLoading && !hasAdminAccess) {
    return (
      <div className="flex min-h-dvh w-full items-center justify-center bg-[#f6f4ef] p-4 text-[#1c2420]">
        <div className="max-w-md w-full rounded-2xl border border-[#e2ddd3] bg-white p-6 sm:p-8 text-center shadow-sm">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[#f9ece8] border border-[#e8c6bc] text-[#b45b3e] mb-4">
            <Lock className="h-6 w-6" />
          </div>
          <h1 className="text-lg font-bold text-[#1c2420]">Admin Access Required</h1>
          <p className="mt-2 text-xs sm:text-sm text-[#525e58] leading-relaxed">
            The Curriculum Knowledge Vault is restricted to administrators. Use the study chat or
            studios to work with your unit materials.
          </p>
          <div className="mt-6">
            <Link
              href="/"
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#2d5a45] hover:bg-[#214434] py-2.5 px-4 text-xs sm:text-sm font-semibold text-white transition"
            >
              <ArrowLeft className="h-4 w-4" />
              <span>Return to Dashboard</span>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const enrolledUnitCodes = (profile?.enrolled_units || []).map((c: string) => c.toUpperCase());
  const unitMap = new Map<string, Unit>();
  units.forEach((u) => unitMap.set(u.code.toUpperCase(), u));
  enrolledUnitCodes.forEach((code: string) => {
    if (!unitMap.has(code)) {
      unitMap.set(code, {
        code,
        name: "Custom Enrolled Course",
        lecturer: "Faculty Lecturer",
        venue: "Main Campus",
      });
    }
  });
  const allAvailableUnits = Array.from(unitMap.values());

  const handleSelectUnit = (code: string) => {
    setSelectedUnit(code);
    try {
      localStorage.setItem("edurag_last_unit", code);
    } catch {}
  };

  return (
    <AcademicVaultModal
      key={selectedUnit}
      isPage={true}
      isOpen={true}
      units={allAvailableUnits}
      currentUnitCode={selectedUnit}
      onSelectUnit={handleSelectUnit}
    />
  );
}

export default function VaultPage() {
  return (
    <AuthGuard
      featureName="Curriculum Knowledge Vault"
      description="Administrator credentials are required to inspect the curriculum knowledge vault."
    >
      <Suspense
        fallback={
          <div className="min-h-screen bg-[#f6f4ef] flex items-center justify-center text-[#1c2420] text-xs">
            Loading Knowledge Vault...
          </div>
        }
      >
        <VaultContent />
      </Suspense>
    </AuthGuard>
  );
}

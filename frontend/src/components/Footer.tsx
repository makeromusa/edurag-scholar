"use client";

import React from "react";
import Link from "next/link";
import {
  BookOpen,
  FileText,
  GraduationCap,
  HelpCircle,
  Mail,
  ShieldCheck,
} from "lucide-react";

interface FooterProps {
  onSelectUnit?: (code: string) => void;
  onOpenVault?: () => void;
  onOpenOnboarding?: () => void;
}

const units = [
  { code: "SCS 3201", name: "Systems Analysis & Design" },
  { code: "SCS 3209", name: "Software Engineering" },
  { code: "SCS 3207", name: "Operating Systems" },
  { code: "SCS 3203", name: "Computer Architecture" },
  { code: "SCS 3205", name: "Knowledge-Based Systems" },
  { code: "SMA 2114", name: "Calculus II" },
  { code: "CSC 3211", name: "Computer Networks" },
];

const linkClass =
  "text-sm text-slate-400 transition-colors hover:text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-blue-400";
const headingClass = "mb-4 text-xs font-semibold uppercase tracking-[0.14em] text-white";

export const Footer: React.FC<FooterProps> = ({
  onSelectUnit,
  onOpenVault,
  onOpenOnboarding,
}) => (
  <footer className="w-full border-t border-slate-800 bg-[#070b14] text-slate-300">
    <div className="mx-auto max-w-7xl px-4 py-12 sm:px-8 lg:py-14">
      <div className="grid grid-cols-1 gap-10 sm:grid-cols-2 lg:grid-cols-5">
        <section aria-label="About EduRAG Scholar">
          <Link href="/" className="mb-4 inline-flex items-center gap-3 text-white no-underline">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-600/15 text-blue-300">
              <GraduationCap className="h-5 w-5" aria-hidden="true" />
            </span>
            <span className="text-base font-semibold tracking-tight">EduRAG Scholar</span>
          </Link>
          <p className="max-w-xs text-sm leading-6 text-slate-400">
            An academic study platform for exploring course materials, practicing questions, and
            preparing with confidence.
          </p>
          <p className="mt-4 inline-flex items-center gap-2 text-xs text-slate-500">
            <ShieldCheck className="h-4 w-4 text-emerald-400" aria-hidden="true" />
            Privacy-conscious academic tools
          </p>
        </section>

        <nav aria-label="Course units">
          <h2 className={headingClass}>Course units</h2>
          <ul className="space-y-2.5">
            {units.map((unit) => (
              <li key={unit.code}>
                {onSelectUnit ? (
                  <button
                    type="button"
                    onClick={() => onSelectUnit(unit.code)}
                    className={`${linkClass} text-left`}
                  >
                    <span className="font-medium text-slate-300">{unit.code}</span>
                    <span className="text-slate-500"> · {unit.name}</span>
                  </button>
                ) : (
                  <Link
                    href={`/vault?unit=${encodeURIComponent(unit.code)}`}
                    className={`${linkClass} no-underline`}
                  >
                    <span className="font-medium text-slate-300">{unit.code}</span>
                    <span className="text-slate-500"> · {unit.name}</span>
                  </Link>
                )}
              </li>
            ))}
          </ul>
        </nav>

        <nav aria-label="Explore EduRAG">
          <h2 className={headingClass}>Explore</h2>
          <ul className="space-y-3">
            <li>
              {onOpenVault ? (
                <button type="button" onClick={onOpenVault} className={linkClass}>
                  <span className="inline-flex items-center gap-2">
                    <BookOpen className="h-4 w-4" aria-hidden="true" />
                    Knowledge vault
                  </span>
                </button>
              ) : (
                <Link href="/vault" className={`${linkClass} inline-flex items-center gap-2 no-underline`}>
                  <BookOpen className="h-4 w-4" aria-hidden="true" />
                  Knowledge vault
                </Link>
              )}
            </li>
            <li>
              <Link href="/flashcards" className={`${linkClass} no-underline`}>
                Flashcards
              </Link>
            </li>
            <li>
              <Link href="/studios/revision-qa" className={`${linkClass} no-underline`}>
                Revision Q&amp;A
              </Link>
            </li>
            {onOpenOnboarding && (
              <li>
                <button
                  type="button"
                  onClick={onOpenOnboarding}
                  className={`${linkClass} inline-flex items-center gap-2`}
                >
                  <HelpCircle className="h-4 w-4" aria-hidden="true" />
                  Take the product tour
                </button>
              </li>
            )}
          </ul>
        </nav>

        <nav aria-label="Policies">
          <h2 className={headingClass}>Policies</h2>
          <ul className="space-y-3">
            <li>
              <Link href="/privacy" className={`${linkClass} inline-flex items-center gap-2 no-underline`}>
                <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                Privacy policy
              </Link>
            </li>
            <li>
              <Link href="/terms" className={`${linkClass} inline-flex items-center gap-2 no-underline`}>
                <FileText className="h-4 w-4" aria-hidden="true" />
                Terms of service
              </Link>
            </li>
          </ul>
        </nav>

        <address className="not-italic">
          <h2 className={headingClass}>Contact</h2>
          <p className="mb-4 text-sm leading-6 text-slate-400">
            Get in touch for product support or privacy questions.
          </p>
          <ul className="space-y-4">
            <li>
              <a
                href="mailto:support@edurag.tech"
                className="group inline-flex items-start gap-3 no-underline"
              >
                <Mail className="mt-0.5 h-4 w-4 shrink-0 text-blue-400" aria-hidden="true" />
                <span>
                  <span className="block text-xs text-slate-500">Support</span>
                  <span className={`${linkClass} break-all`}>support@edurag.tech</span>
                </span>
              </a>
            </li>
            <li>
              <a
                href="mailto:privacy@edurag.tech"
                className="group inline-flex items-start gap-3 no-underline"
              >
                <Mail className="mt-0.5 h-4 w-4 shrink-0 text-blue-400" aria-hidden="true" />
                <span>
                  <span className="block text-xs text-slate-500">Privacy</span>
                  <span className={`${linkClass} break-all`}>privacy@edurag.tech</span>
                </span>
              </a>
            </li>
          </ul>
        </address>
      </div>

      <div className="mt-10 flex flex-col gap-3 border-t border-slate-800 pt-5 text-xs text-slate-500 sm:flex-row sm:items-center sm:justify-between">
        <p>© {new Date().getFullYear()} EduRAG Scholar. All rights reserved.</p>
        <p>Built to support independent learning.</p>
      </div>
    </div>
  </footer>
);

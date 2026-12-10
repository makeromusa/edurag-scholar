import type { Metadata, Viewport } from "next";
import "bootstrap/dist/css/bootstrap.min.css";
import "katex/dist/katex.min.css";
import "./globals.css";
import { AuthProvider } from "@/lib/AuthContext";
import { GlobalAuthModal } from "@/components/GlobalAuthModal";
import { Analytics } from "@vercel/analytics/react";

export const viewport: Viewport = {
  themeColor: "#F8FAFC",
  width: "device-width",
  initialScale: 1,
  maximumScale: 5,
};

export const metadata: Metadata = {
  metadataBase: new URL("https://edurag.tech"),
  title: {
    default: "EduRAG Scholar | Course-Based Study Platform",
    template: "%s | EduRAG Scholar",
  },
  description:
    "Organize course materials, practise assessment questions, explore concepts, and review with flashcards. AI-assisted explanations are study aids and should be checked against course sources.",
  keywords: [
    "EduRAG Scholar",
    "course materials",
    "university study tools",
    "past exam practice",
    "lecture notes",
    "study flashcards",
    "revision questions",
  ],
  authors: [{ name: "EduRAG Scholar", url: "https://edurag.tech" }],
  creator: "EduRAG Scholar",
  publisher: "EduRAG Scholar",
  alternates: {
    canonical: "/",
  },
  openGraph: {
    type: "website",
    locale: "en_US",
    url: "https://edurag.tech",
    title: "EduRAG Scholar | Course-Based Study Platform",
    description:
      "A course-based workspace for notes, assessment practice, explanations, and revision.",
    siteName: "EduRAG Scholar",
    images: [
      {
        url: "/og-image.png",
        width: 1200,
        height: 630,
        alt: "EduRAG Scholar course-based study platform",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: "EduRAG Scholar | Course-Based Study Platform",
    description:
      "Course materials, practice questions, explanations, and revision tools in one workspace.",
    images: ["/og-image.png"],
  },
  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
      "max-video-preview": -1,
      "max-image-preview": "large",
      "max-snippet": -1,
    },
  },
  icons: {
    icon: "/favicon.ico",
    apple: "/apple-touch-icon.png",
  },
  verification: {
    google: "oOCH1otiKVadb30wQs9X_tEe32YHT-2xQTrEWw-F7Qk",
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <head>
        <meta name="google-site-verification" content="0x612K42qmMrLyXRgQUb-ZMbZ3q1OgUY4MjvGrNBFWg" />
        <meta name="application-name" content="EduRAG Scholar" />
        <meta name="apple-mobile-web-app-capable" content="yes" />
        <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
        <meta name="apple-mobile-web-app-title" content="EduRAG Scholar" />
        <meta name="format-detection" content="telephone=no" />
        <meta name="mobile-web-app-capable" content="yes" />
      </head>
      <body className="min-h-screen bg-[var(--background)] text-[var(--foreground)] antialiased">
        <AuthProvider>
          {children}
          <GlobalAuthModal />
        </AuthProvider>
        <Analytics />
      </body>
    </html>
  );
}

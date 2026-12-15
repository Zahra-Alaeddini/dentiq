"use client";

import { Suspense, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { useI18n } from "@/lib/i18n";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { AuthForm } from "@/components/AuthForm";

function AuthInner() {
  const { locale } = useI18n();
  const isFa = locale === "fa";
  const router = useRouter();
  const params = useSearchParams();
  const mode = params.get("mode") === "register" ? "register" : "login";

  // Only leave auth if already logged in
  useEffect(() => {
    if (typeof window !== "undefined" && localStorage.getItem("access_token")) {
      router.replace("/app");
    }
  }, [router]);

  return (
    <div className="relative min-h-screen overflow-hidden bg-void">
      <div className="pointer-events-none absolute inset-0 bg-radial" />
      <div className="pointer-events-none absolute inset-0 bg-grid opacity-40" />

      <header className="relative z-50 mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <Link href="/" className="flex items-center gap-3 transition hover:opacity-80">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-violet-400 to-fuchsia-500 shadow-neon">
            <span className="text-[11px] font-bold text-white">Dq</span>
          </div>
          <span className="text-sm font-semibold text-snow">{isFa ? "دنتیک" : "Dentiq"}</span>
        </Link>
        <LanguageSwitcher />
      </header>

      <main className="relative z-10 mx-auto flex max-w-md flex-col px-6 pb-16 pt-4">
        <div className="mb-4 text-center">
          <Link
            href="/"
            className="inline-block text-xs text-violet-300 hover:underline"
          >
            {isFa ? "خانه · صفحه معرفی" : "Home · Introduction"}
          </Link>
        </div>

        <div className="rounded-2xl border border-line bg-surface/80 p-5 shadow-card backdrop-blur">
          <AuthForm initialMode={mode} />
        </div>
      </main>
    </div>
  );
}

export default function AuthPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-void text-mist">…</div>
      }
    >
      <AuthInner />
    </Suspense>
  );
}

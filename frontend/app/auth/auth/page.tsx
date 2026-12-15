"use client";

import { FloatingDecor } from "@/components/FloatingDecor";
import { Suspense, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { useI18n } from "@/lib/i18n";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { AuthForm } from "@/components/AuthForm";

function AuthInner() {
  const { t } = useI18n();
  const router = useRouter();
  const params = useSearchParams();
  const mode = params.get("mode") === "register" ? "register" : "login";

  useEffect(() => {
    if (typeof window !== "undefined" && localStorage.getItem("access_token")) {
      router.replace("/app");
    }
  }, [router]);

  return (
    <div className="relative min-h-screen overflow-hidden bg-void">
      <FloatingDecor />
      <div className="pointer-events-none absolute inset-0 bg-radial" />
      <div className="pointer-events-none absolute inset-0 bg-grid" />
      <div className="pointer-events-none absolute inset-0 bg-mesh" />
      <div className="pointer-events-none absolute inset-0 bg-dental opacity-50" />

      <header className="relative z-50 mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <Link href="/" className="flex items-center gap-3 transition hover:opacity-80">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-violet-400 to-fuchsia-500 shadow-neon">
            <span className="text-[11px] font-bold tracking-tighter text-white">Dq</span>
          </div>
          <span className="text-sm font-medium tracking-tight text-snow">
            {t("app_name")}
          </span>
        </Link>
        <LanguageSwitcher />
      </header>

      <main className="relative z-20 flex min-h-[calc(100vh-88px)] items-center justify-center px-6 pb-16">
        <div className="page-enter w-full max-w-md rounded-2xl border border-line bg-surface/80 p-8 shadow-card backdrop-blur">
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
        <div className="flex min-h-screen items-center justify-center bg-void text-mist">
          Loading…
        </div>
      }
    >
      <AuthInner />
    </Suspense>
  );
}

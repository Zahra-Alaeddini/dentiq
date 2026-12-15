"use client";

/**
 * Introduction at "/" — NEVER redirects to /auth.
 * Only user clicks open /auth. After login → /app.
 */

import { useEffect, useState } from "react";
import Link from "next/link";
import { useI18n } from "@/lib/i18n";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";

export default function IntroductionPage() {
  const { locale } = useI18n();
  const isFa = locale === "fa";
  const [session, setSession] = useState(false);

  useEffect(() => {
    try {
      setSession(!!localStorage.getItem("access_token"));
    } catch {
      setSession(false);
    }
  }, []);

  // HARD RULE: do not navigate away from /
  // (no router.replace / no router.push here)

  return (
    <div className="relative min-h-screen overflow-hidden bg-black text-violet-50">
      <div className="relative z-50 border-b border-fuchsia-500/40 bg-violet-950 px-3 py-2 text-center text-[11px] font-medium tracking-wide text-fuchsia-100">
        {isFa
          ? "صفحه معرفی · مسیر / · این لاگین نیست"
          : "Introduction page · route / · this is NOT login"}
      </div>

      <header className="relative z-20 mx-auto flex max-w-4xl items-center justify-between px-6 py-5">
        <div className="flex items-center gap-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-violet-400 to-fuchsia-500 shadow-[0_0_20px_rgba(168,85,247,0.5)]">
            <span className="text-xs font-bold text-white">Dq</span>
          </div>
          <span className="text-base font-semibold">Dentiq</span>
        </div>
        <LanguageSwitcher />
      </header>

      <main className="relative z-10 mx-auto flex max-w-2xl flex-col items-center px-6 pb-28 pt-8 text-center">
        <p className="mb-3 text-[11px] uppercase tracking-[0.2em] text-violet-300/80">
          {isFa ? "دستیار هوشمند دهان و دندان" : "Intelligent oral care"}
        </p>
        <h1 className="text-3xl font-semibold leading-tight sm:text-4xl">
          {isFa
            ? "اولین قدم قبل از مراجعه به دندان‌پزشک"
            : "Clear guidance before you see a dentist"}
        </h1>
        <p className="mt-4 text-sm leading-relaxed text-violet-100/85 sm:text-base">
          {isFa
            ? "علائم و عکس را بگویید؛ فوریت و اقدام پیشنهادی را می‌بینید. جایگزین معاینه حضوری نیست."
            : "Share symptoms and photos to see urgency guidance. Not a substitute for an in-person exam."}
        </p>

        <ul className="mt-8 grid w-full gap-2 text-left text-sm sm:grid-cols-2">
          {(isFa
            ? ["ارزیابی علائم و عکس", "تخمین فوریت", "ارجاع به کلینیک", "چندزبانه"]
            : ["Symptom & photo triage", "Urgency guidance", "Clinic referral", "Multilingual"]
          ).map((x) => (
            <li key={x} className="rounded-xl border border-violet-400/30 bg-violet-950/50 px-3 py-2">
              {x}
            </li>
          ))}
        </ul>

        <div className="mt-10 flex flex-wrap justify-center gap-3">
          {session && (
            <Link
              href="/app"
              className="rounded-full bg-snow px-6 py-2.5 text-sm font-semibold text-void"
            >
              {isFa ? "ورود به اپ" : "Open app"}
            </Link>
          )}
          <Link
            href="/auth?mode=register"
            className="rounded-full bg-gradient-to-r from-violet-500 to-fuchsia-500 px-7 py-2.5 text-sm font-semibold text-white shadow-[0_0_20px_rgba(168,85,247,0.45)]"
          >
            {isFa ? "شروع کنید" : "Get started"}
          </Link>
          <Link
            href="/auth?mode=login"
            className="rounded-full border border-violet-300/40 px-6 py-2.5 text-sm text-violet-100"
          >
            {isFa ? "ورود" : "Sign in"}
          </Link>
        </div>

        {/* Animated teeth */}
        <div className="mt-14 flex items-end justify-center gap-10">
          <div className="relative" style={{ animation: "bob 2.2s ease-in-out infinite" }}>
            <span
              className="absolute left-1/2 top-0 z-10 -translate-x-1/2 rounded-full border border-fuchsia-300/50 bg-fuchsia-950/90 px-2 py-0.5 text-[10px] font-bold text-fuchsia-100"
              style={{ animation: "helpPop 2.4s ease-out infinite" }}
            >
              {isFa ? "کمک!" : "HELP!"}
            </span>
            <Tooth cracked />
          </div>
          <div className="relative" style={{ animation: "sob 1.5s ease-in-out infinite" }}>
            <Tooth bandage />
            {[0, 1, 2].map((i) => (
              <span
                key={i}
                className="absolute top-[36%] h-2 w-1.5 rounded-full bg-sky-300"
                style={{
                  left: `${40 + i * 8}%`,
                  animation: `tear 1.8s ease-in ${i * 0.4}s infinite`,
                  boxShadow: "0 0 6px #38bdf8",
                }}
              />
            ))}
          </div>
        </div>
      </main>

      <style dangerouslySetInnerHTML={{ __html: `
        @keyframes bob { 0%,100%{transform:translateY(0) rotate(-3deg)} 50%{transform:translateY(-12px) rotate(4deg)} }
        @keyframes sob { 0%,100%{transform:rotate(0)} 30%{transform:rotate(-6deg)} 60%{transform:rotate(5deg)} }
        @keyframes helpPop {
          0%{opacity:0;transform:translate(-50%,10px) scale(.6)}
          25%{opacity:1;transform:translate(-50%,-8px) scale(1)}
          100%{opacity:0;transform:translate(-50%,-30px)}
        }
        @keyframes tear {
          0%{opacity:0;transform:translateY(0)} 20%{opacity:1} 100%{opacity:0;transform:translateY(28px)}
        }
      `}} />
    </div>
  );
}

function Tooth({ cracked, bandage }: { cracked?: boolean; bandage?: boolean }) {
  return (
    <svg viewBox="0 0 80 100" className="h-24 w-20" style={{ filter: "drop-shadow(0 0 8px #a855f7)" }}>
      <path d="M20 28 C18 12 30 4 40 4 C50 4 62 12 60 28 L58 72 C57 88 48 96 40 96 C32 96 23 88 22 72 Z"
        fill="none" stroke={cracked ? "#e879f9" : "#c4b5fd"} strokeWidth="2.2" />
      {cracked && (
        <>
          <path d="M40 18 L36 55 L42 70" fill="none" stroke="#f0abfc" strokeWidth="1.5" />
          <ellipse cx="42" cy="52" rx="6" ry="8" fill="#4c1d95" stroke="#c084fc" />
          <ellipse cx="40" cy="62" rx="5" ry="3" fill="#2e1065" stroke="#f0abfc" />
        </>
      )}
      {bandage && (
        <>
          <rect x="28" y="36" width="24" height="12" rx="2" fill="#a78bfa" transform="rotate(-10 40 42)" />
          <path d="M28 30 Q32 34 36 30" fill="none" stroke="#e9d5ff" strokeWidth="1.6" />
          <path d="M44 30 Q48 34 52 30" fill="none" stroke="#e9d5ff" strokeWidth="1.6" />
        </>
      )}
    </svg>
  );
}

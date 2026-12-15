"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useI18n } from "@/lib/i18n";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { GuidedIntake } from "@/components/GuidedIntake";
import { ConsentGate } from "@/components/ConsentGate";
import { ProfileForm } from "@/components/ProfileForm";
import { OnboardingChecklist } from "@/components/OnboardingChecklist";
import { AccountSidebar } from "@/components/AccountSidebar";
import { CaseResultCard } from "@/components/CaseResultCard";
import { CaseHistory } from "@/components/CaseHistory";
import { GalaxyBackground } from "@/components/GalaxyBackground";
import { FloatingDecor } from "@/components/FloatingDecor";
import { ChatWidget } from "@/components/ChatWidget";
import {
  ApiError,
  CaseListItem,
  clearAuth,
  createDentalCase,
  getConsentStatus,
  grantConsent,
  getProfile,
  PatientProfile,
  DentalResult,
  listDentalCases,
  StructuredIntake,
} from "@/lib/api";

export default function AppPage() {
  const { t, locale } = useI18n();
  const fa = locale === "fa";
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<DentalResult | null>(null);
  const [caseId, setCaseId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<CaseListItem[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [tab, setTab] = useState<"new" | "profile" | "history">("new");
  const [hasConsent, setHasConsent] = useState(false);
  const [hasProfile, setHasProfile] = useState(false);
  const [sidebarKey, setSidebarKey] = useState(0);
  const [sidebarProfile, setSidebarProfile] = useState<PatientProfile | null>(null);

  const loadHistory = useCallback(async () => {
    setHistoryLoading(true);
    try {
      setHistory(await listDentalCases());
    } catch {
      /* optional */
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (!localStorage.getItem("access_token")) {
      router.replace("/auth?mode=login");
      return;
    }
    setReady(true);
    loadHistory();
    try {
      setHasConsent(localStorage.getItem("dentiq_clinical_consent_v1") === "1");
      setHasProfile(localStorage.getItem("dentiq_profile_complete") === "1");
    } catch {
      /* */
    }
    getConsentStatus()
      .then((s) => {
        if (s.granted) setHasConsent(true);
      })
      .catch(() => {});
    getProfile()
      .then((p) => {
        if (p) setSidebarProfile(p);
        if (
          p &&
          (p.birth_year ||
            p.gender ||
            p.diabetes ||
            p.pregnancy ||
            p.smoker ||
            (p.history_flags && Object.values(p.history_flags).some(Boolean)))
        ) {
          setHasProfile(true);
          try {
            localStorage.setItem("dentiq_profile_complete", "1");
          } catch {
            /* */
          }
        }
      })
      .catch(() => {});
    const onProfile = () => {
      setHasProfile(true);
      setSidebarKey((k) => k + 1);
    };
    const onConsent = () => setHasConsent(true);
    window.addEventListener("dentiq-profile-saved", onProfile);
    window.addEventListener("dentiq-consent", onConsent);
    return () => {
      window.removeEventListener("dentiq-profile-saved", onProfile);
      window.removeEventListener("dentiq-consent", onConsent);
    };
  }, [router, loadHistory]);

  function handleLogout() {
    clearAuth();
    router.push("/");
  }

  async function handleSubmit(
    text: string,
    structured: StructuredIntake,
    photoDataUrl?: string | null,
    photosList?: string[]
  ) {
    setSubmitting(true);
    setError(null);
    try {
      const res = await createDentalCase(text, locale, {
        structured,
        photo_data_url: photoDataUrl,
        photos_data_url: photosList,
      });
      setResult(res.result);
      setSidebarKey((k) => k + 1);
      setCaseId(res.case_id || null);
      try {
        const imgs = (
          photosList && photosList.length
            ? photosList
            : photoDataUrl
              ? [photoDataUrl]
              : []
        ).filter(Boolean) as string[];
        if (res.case_id && imgs.length) {
          sessionStorage.setItem(
            `dentiq_case_photos_${res.case_id}`,
            JSON.stringify(imgs.slice(0, 4))
          );
        }
      } catch {
        /* */
      }
      loadHistory();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearAuth();
        router.push("/auth?mode=login");
        setError(t("errors.session_expired"));
      } else {
        setError(t("errors.generic"));
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (!ready) {
    return (
      <div className="relative flex min-h-screen items-center justify-center bg-[#03010a] text-mist">
        <GalaxyBackground mode="app" />
        <span className="relative z-10 text-sm">…</span>
      </div>
    );
  }

  return (
    <ConsentGate
      onAccepted={async () => {
        setHasConsent(true);
        try {
          await grantConsent();
        } catch {
          /* local consent is enough to continue */
        }
      }}
    >
      <div className="dentiq-app relative min-h-screen overflow-x-hidden bg-[#03010a] text-snow">
        {/* Galaxy + neon teeth — always behind content */}
        <GalaxyBackground mode="app" />
        <FloatingDecor />
        <ChatWidget />

        <div className="relative z-10">
          <header className="app-header border-b border-white/10 bg-black/30 backdrop-blur-md">
            <div className="mx-auto flex max-w-[1440px] items-center justify-between px-6 py-4">
              <Link href="/" className="flex items-center gap-2">
                <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-violet-400 to-fuchsia-500 text-[10px] font-bold">
                  Dq
                </div>
                <span className="text-sm font-semibold tracking-wide">
                  {fa ? "دنتیک" : "Dentiq"}
                </span>
              </Link>
              <div className="flex items-center gap-3">
                <LanguageSwitcher />
                <button
                  type="button"
                  onClick={handleLogout}
                  className="rounded-full border border-white/20 px-3 py-1 text-xs text-mist hover:text-snow"
                >
                  {fa ? "خروج" : t("nav.logout")}
                </button>
              </div>
            </div>
          </header>

          <main className="app-main mx-auto max-w-[1440px] px-6 py-10">
            <div className="mb-6 grid gap-5 lg:grid-cols-[280px_minmax(0,1fr)]">
              <AccountSidebar
                historyRefreshKey={sidebarKey}
                profileData={sidebarProfile}
                onOpenHistory={() => {
                  setTab("history");
                  loadHistory();
                }}
                onOpenProfile={() => setTab("profile")}
              />
              <div>
                <OnboardingChecklist
                  hasConsent={hasConsent}
                  hasProfile={hasProfile}
                  hasCase={history.length > 0 || !!caseId}
                />

                <p className="mb-6 rounded-xl border border-white/10 bg-black/30 px-4 py-3 text-xs leading-relaxed text-mist backdrop-blur print:hidden">
                  {fa
                    ? "پشتیبان تصمیم‌گیری است و جایگزین معاینه حضوری نیست."
                    : t("app.disclaimer_banner")}
                </p>

                <div className="mb-6 flex gap-2 print:hidden">
                  {(
                    [
                      ["new", fa ? "ارزیابی جدید" : "New assessment"],
                      ["profile", fa ? "پروفایل سلامت" : "Health profile"],
                    ] as const
                  ).map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setTab(key)}
                      className={`rounded-full px-4 py-2 text-xs font-medium transition ${
                        tab === key
                          ? "bg-snow text-void"
                          : "border border-white/20 text-mist hover:text-snow"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                <div className="page-enter space-y-8">
                  {tab === "profile" ? (
                    <div className="rounded-2xl border border-white/10 bg-black/40 p-6 shadow-card backdrop-blur">
                      <h2 className="mb-4 text-sm font-medium text-snow">
                        {fa ? "پروفایل سلامت" : t("profile.title")}
                      </h2>
                      <ProfileForm
                        onSaved={(p) => {
                          setHasProfile(true);
                          if (p && typeof p === "object") {
                            setSidebarProfile(p as PatientProfile);
                          }
                          setSidebarKey((k) => k + 1);
                        }}
                      />
                    </div>
                  ) : tab === "new" ? (
                    <>
                      <div className="rounded-2xl border border-white/10 bg-black/40 p-6 shadow-card backdrop-blur print:hidden">
                        <GuidedIntake onSubmit={handleSubmit} submitting={submitting} />
                      </div>
                      {error && (
                        <p className="text-sm text-urgency-emergency print:hidden">{error}</p>
                      )}
                      {result && <CaseResultCard result={result} caseId={caseId} />}
                    </>
                  ) : (
                    <div className="rounded-2xl border border-white/10 bg-black/40 p-6 shadow-card backdrop-blur">
                      <h2 className="mb-4 text-sm font-medium text-snow">
                        {fa ? "سابقه" : t("history.title")}
                      </h2>
                      <CaseHistory
                        items={history}
                        loading={historyLoading}
                        onDeleted={() => {
                          loadHistory();
                          setSidebarKey((k) => k + 1);
                        }}
                      />
                    </div>
                  )}
                </div>
              </div>
            </div>
          </main>
        </div>
      </div>
    </ConsentGate>
  );
}

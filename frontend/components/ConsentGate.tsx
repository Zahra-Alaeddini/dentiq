"use client";

import { useEffect, useState, ReactNode } from "react";
import { useI18n } from "@/lib/i18n";

type Props = {
  children: ReactNode;
  onAccepted?: () => void | Promise<void>;
};

/**
 * Shows clinical consent on every visit to the app (session gate).
 * User must tick all three boxes and confirm before using the app.
 */
export function ConsentGate({ children, onAccepted }: Props) {
  const { t, locale } = useI18n();
  const fa = locale === "fa";
  const [ready, setReady] = useState(false);
  const [accepted, setAccepted] = useState(false);
  const [c1, setC1] = useState(false);
  const [c2, setC2] = useState(false);
  const [c3, setC3] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    // Always require consent again when entering the app page this session
    setAccepted(false);
    setC1(false);
    setC2(false);
    setC3(false);
    setReady(true);
  }, []);

  async function accept() {
    if (!(c1 && c2 && c3)) return;
    setBusy(true);
    try {
      setAccepted(true);
      try {
        window.dispatchEvent(new Event("dentiq-consent"));
      } catch {
        /* */
      }
      if (onAccepted) await onAccepted();
    } finally {
      setBusy(false);
    }
  }

  if (!ready) {
    return (
      <div className="relative min-h-screen bg-[#03010a] text-mist">
        <div className="flex min-h-screen items-center justify-center text-sm">…</div>
      </div>
    );
  }

  if (!accepted) {
    const copy = fa
      ? {
          kicker: "قبل از ادامه",
          title: "رضایت‌نامه آگاهانه",
          p1: "این برنامه فقط پشتیبان تصمیم‌گیری است و جایگزین معاینه و تشخیص دندان‌پزشک نیست.",
          p2: "متن، عکس و در صورت استفاده صدا ممکن است برای تولید خلاصهٔ ساختاریافته پردازش شوند.",
          p3: "در اورژانس پزشکی (سختی تنفس، تورم سریع صورت، خونریزی شدید) فوراً به مراکز درمانی مراجعه کنید.",
          b1: "می‌دانم نتایج قطعی و تشخیص پزشکی نیستند.",
          b2: "در صورت توصیه یا بدتر شدن علائم، معاینه حضوری می‌گیرم.",
          b3: "با پردازش دادهٔ این مورد برای این سرویس موافقم.",
          accept: "متوجه شدم و موافقم",
          need: "هر سه مورد را علامت بزنید تا ادامه دهید.",
        }
      : {
          kicker: t("consent.kicker") || "Before you continue",
          title: t("consent.title") || "Informed consent",
          p1: t("consent.p1") || "This app is decision support only and does not replace a licensed dentist.",
          p2: t("consent.p2") || "Text, photos, and optional audio may be processed to produce a structured summary.",
          p3: t("consent.p3") || "For medical emergencies seek urgent care immediately.",
          b1: t("consent.b1") || "I understand results are not a diagnosis.",
          b2: t("consent.b2") || "I will seek in-person care if advised or if symptoms worsen.",
          b3: t("consent.b3") || "I agree to processing of this case data for this service.",
          accept: t("consent.accept") || "I understand and agree",
          need: "Check all three items to continue.",
        };

    return (
      <div className="relative min-h-screen overflow-hidden bg-[#03010a] text-snow">
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-md">
          <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl border border-violet-500/30 bg-[#0c0618] p-6 shadow-2xl">
            <p className="text-[10px] uppercase tracking-[0.2em] text-violet-300/80">{copy.kicker}</p>
            <h2 className="mt-2 text-xl font-semibold text-snow">{copy.title}</h2>
            <div className="mt-4 space-y-3 text-sm leading-relaxed text-mist">
              <p>{copy.p1}</p>
              <p>{copy.p2}</p>
              <p>{copy.p3}</p>
            </div>
            <div className="mt-5 space-y-3 text-sm text-mist">
              <label className="flex cursor-pointer items-start gap-2">
                <input type="checkbox" className="mt-1" checked={c1} onChange={(e) => setC1(e.target.checked)} />
                <span>{copy.b1}</span>
              </label>
              <label className="flex cursor-pointer items-start gap-2">
                <input type="checkbox" className="mt-1" checked={c2} onChange={(e) => setC2(e.target.checked)} />
                <span>{copy.b2}</span>
              </label>
              <label className="flex cursor-pointer items-start gap-2">
                <input type="checkbox" className="mt-1" checked={c3} onChange={(e) => setC3(e.target.checked)} />
                <span>{copy.b3}</span>
              </label>
            </div>
            {!(c1 && c2 && c3) && (
              <p className="mt-3 text-[11px] text-violet-300/70">{copy.need}</p>
            )}
            <button
              type="button"
              disabled={!(c1 && c2 && c3) || busy}
              onClick={accept}
              className="mt-5 w-full rounded-xl bg-gradient-to-r from-violet-500 to-fuchsia-500 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-40"
            >
              {busy ? "…" : copy.accept}
            </button>
          </div>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}

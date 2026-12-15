"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ApiError, DentalResult, fetchSharedCase } from "@/lib/api";
import { UrgencyBadge } from "@/components/UrgencyBadge";

function toFaDigits(v: string | number | null | undefined): string {
  if (v == null) return "";
  return String(v).replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)]);
}

/** Force Latin digits (English share view). */
function toEnDigits(v: string | number | null | undefined): string {
  if (v == null) return "";
  return String(v).replace(/[۰-۹]/g, (d) => {
    const i = "۰۱۲۳۴۵۶۷۸۹".indexOf(d);
    return i >= 0 ? String(i) : d;
  });
}

function displayText(s: string | null | undefined, fa: boolean): string {
  if (!s) return "";
  return fa ? toFaDigits(s) : toEnDigits(s);
}

function localizePreview(preview: string, fa: boolean): string {
  if (!preview) return "";
  if (!fa) {
    return toEnDigits(preview);
  }
  let s = preview;
  const pairs: [string, string][] = [
    ["Patient description (excerpt):", "شرح بیمار (خلاصه):"],
    ["Pain region:", "ناحیه درد:"],
    ["Pain severity (0-10):", "شدت درد (۰–۱۰):"],
    ["Duration (days):", "مدت (روز):"],
    ["Associated signs:", "علائم همراه:"],
    ["Triggers:", "محرک‌ها:"],
    ["Patient attached", "بیمار پیوست کرده"],
    ["clinical photo(s) for visual triage", "عکس بالینی برای ارزیابی تصویری"],
    ["Patient background:", "سوابق بیمار:"],
    ["birth_year:", "سال تولد:"],
    ["medical history:", "سوابق پزشکی:"],
    ["gender:", "جنسیت:"],
    ["upper-right", "بالا راست"],
    ["upper-left", "بالا چپ"],
    ["lower-right", "پایین راست"],
    ["lower-left", "پایین چپ"],
    ["front", "جلو"],
    ["bleeding", "خونریزی"],
    ["swelling", "تورم"],
    ["fever", "تب"],
    ["cold", "سرما"],
    ["sweet", "شیرینی"],
    ["hot", "گرما"],
    ["chewing", "جویدن"],
    ["recent trauma", "ضربه اخیر"],
    ["spontaneous", "خودبه‌خودی"],
    ["pressure", "فشار"],
  ];
  for (const [en, faWord] of pairs) s = s.split(en).join(faWord);
  return toFaDigits(s);
}

type ShareData = {
  case_id: string;
  created_at?: string | null;
  result: DentalResult | null;
  input_preview?: string | null;
  disclaimer: string;
  photos?: string[] | null;
};

export default function SharePage() {
  const params = useParams();
  const token = String(params?.token || "");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<ShareData | null>(null);

  useEffect(() => {
    if (!token) {
      setError("Missing token");
      setLoading(false);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const res = await fetchSharedCase(token);
        if (cancelled) return;
        setData({
          case_id: res.case_id,
          created_at: res.created_at,
          result: res.result,
          input_preview: res.input_preview || null,
          disclaimer: res.disclaimer || "",
          photos: (res as { photos?: string[] }).photos || [],
        });
      } catch (e) {
        if (cancelled) return;
        if (e instanceof ApiError) {
          setError(
            e.status === 410
              ? "This link has expired (valid for 7 days)."
              : "Invalid or expired link."
          );
        } else {
          setError("Invalid or expired link.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-void text-mist" dir="ltr">
        …
      </div>
    );
  }

  if (error || !data?.result) {
    return (
      <div
        className="flex min-h-screen items-center justify-center bg-void px-6 text-center text-mist"
        dir="ltr"
      >
        <p className="text-sm">{error || "Not found"}</p>
      </div>
    );
  }

  const result = data.result;
  const lang = String(result.response_language || "en").toLowerCase().startsWith("fa")
    ? "fa"
    : "en";
  const fa = lang === "fa";
  const dir = fa ? "rtl" : "ltr";
  const align = fa ? "text-right" : "text-left";

  const labels = fa
    ? {
        badge: "اشتراک برای دندان‌پزشک · فقط خواندنی",
        title: "خلاصهٔ تریاژ دندان‌پزشکی",
        caseId: "شناسه پرونده",
        preview: "شرح بیمار",
        urgency: "فوریت",
        condition: "شرایط محتمل",
        stage: "مرحله / مسیر",
        action: "اقدام پیشنهادی",
        differential: "تشخیص افتراقی",
        note: "یادداشت بالینی",
        confidence: "اطمینان",
        print: "چاپ",
        expires: "این لینک تا ۷ روز معتبر است. تشخیص پزشکی نیست.",
        photos: "عکس‌های ارسالی بیمار",
        defaultDisclaimer:
          "این خلاصه فقط برای مرور دندان‌پزشک است و جایگزین معاینه و تشخیص حضوری نیست.",
      }
    : {
        badge: "Clinician share · read only",
        title: "Dental triage summary",
        caseId: "Case ID",
        preview: "Patient description",
        urgency: "Urgency",
        condition: "Probable condition",
        stage: "Stage / pathway",
        action: "Recommended action",
        differential: "Differential",
        note: "Clinical note",
        confidence: "Confidence",
        print: "Print / PDF",
        expires: "This link expires in 7 days. Not a medical diagnosis.",
        photos: "Patient photos",
        defaultDisclaimer:
          "Shared triage summary for licensed clinician review only. Not a diagnosis.",
      };

  let disclaimer =
    (result.disclaimer && result.disclaimer.trim()) ||
    data.disclaimer ||
    labels.defaultDisclaimer;
  const hasPersian = /[\u0600-\u06FF]/.test(disclaimer);
  if (!fa && hasPersian) {
    disclaimer = labels.defaultDisclaimer;
  }
  if (fa && !hasPersian) {
    disclaimer = labels.defaultDisclaimer;
  }
  disclaimer = displayText(disclaimer, fa);

  let confPct: number | null = null;
  try {
    if (result.confidence != null) confPct = Math.round(Number(result.confidence) * 100);
  } catch {
    confPct = null;
  }

  return (
    <div
      className={`min-h-screen bg-void px-6 py-12 text-snow ${align}`}
      dir={dir}
      lang={lang}
      style={{ direction: dir, textAlign: fa ? "right" : "left" }}
    >
      <div
        className={`mx-auto max-w-2xl rounded-2xl border border-line bg-surface/60 p-6 print:border-gray-300 print:bg-white print:text-black ${align}`}
        style={{ direction: dir, textAlign: fa ? "right" : "left" }}
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className={align}>
            <p className="text-2xs uppercase tracking-[0.15em] text-accent-dim print:text-gray-500">
              {labels.badge}
            </p>
            <h1 className="mt-2 text-xl font-semibold print:text-black">{labels.title}</h1>
          </div>
          <button
            type="button"
            onClick={() => window.print()}
            className="rounded-full border border-line px-4 py-1.5 text-xs text-mist hover:text-snow print:hidden"
          >
            {labels.print}
          </button>
        </div>
        <p className={`mt-1 text-xs text-mist print:text-gray-600 ${align}`}>
          {labels.caseId}: {fa ? toFaDigits(data.case_id) : toEnDigits(data.case_id)}
        </p>

        {data.input_preview ? (
          <div
            className={`mt-4 rounded-xl border border-line bg-ink/40 p-3 text-xs leading-relaxed text-mist whitespace-pre-wrap print:border-gray-300 print:bg-gray-50 print:text-gray-800 ${align}`}
            style={{ direction: dir, textAlign: fa ? "right" : "left" }}
          >
            <p className="mb-1 font-medium text-snow/80 print:text-gray-900">{labels.preview}</p>
            {localizePreview(data.input_preview, fa)}
          </div>
        ) : null}

        {data.photos && data.photos.length > 0 ? (
          <div className={`mt-4 ${align}`}>
            <p className="mb-2 text-xs font-medium text-mist print:text-gray-700">{labels.photos}</p>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {data.photos.map((src, i) => (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  key={i}
                  src={src}
                  alt={fa ? `عکس ${toFaDigits(i + 1)}` : `Photo ${i + 1}`}
                  className="h-28 w-full rounded-xl border border-line object-cover print:border-gray-300"
                />
              ))}
            </div>
          </div>
        ) : null}

        <dl className={`mt-6 space-y-4 text-sm ${align}`} style={{ direction: dir }}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <dt className="text-mist print:text-gray-600">{labels.urgency}</dt>
            <dd>
              <UrgencyBadge urgency={result.urgency} forceLocale={fa ? "fa" : "en"} />
            </dd>
          </div>
          <div>
            <dt className="text-mist print:text-gray-600">{labels.condition}</dt>
            <dd className="mt-1 font-medium text-snow print:text-black">
              {displayText(result.condition_probable, fa)}
            </dd>
          </div>
          {result.icdas_stage_estimate ? (
            <div>
              <dt className="text-mist print:text-gray-600">{labels.stage}</dt>
              <dd className="mt-1 text-snow print:text-black">
                {displayText(result.icdas_stage_estimate, fa)}
              </dd>
            </div>
          ) : null}
          <div>
            <dt className="text-mist print:text-gray-600">{labels.action}</dt>
            <dd className="mt-1 leading-relaxed text-snow print:text-black">
              {displayText(result.recommended_action, fa)}
            </dd>
          </div>
          {confPct != null ? (
            <div>
              <dt className="text-mist print:text-gray-600">{labels.confidence}</dt>
              <dd className="mt-1 text-snow print:text-black">
                {fa ? toFaDigits(confPct) + "٪" : confPct + "%"}
              </dd>
            </div>
          ) : null}
          {result.differential?.length ? (
            <div>
              <dt className="text-mist print:text-gray-600">{labels.differential}</dt>
              <dd className="mt-1">
                <ul
                  className={`list-inside list-disc text-snow print:text-black ${fa ? "pr-1" : "pl-1"}`}
                >
                  {result.differential.map((x) => (
                    <li key={x}>{displayText(x, fa)}</li>
                  ))}
                </ul>
              </dd>
            </div>
          ) : null}
          {result.explanation ? (
            <div>
              <dt className="mb-1 text-mist print:text-gray-600">{labels.note}</dt>
              <dd
                className={`whitespace-pre-wrap rounded-xl border border-violet-500/20 bg-violet-950/20 p-3 text-[13px] leading-7 text-mist print:border-gray-300 print:bg-gray-50 print:text-gray-800 ${align}`}
                style={{ direction: dir, textAlign: fa ? "right" : "left" }}
              >
                {displayText(result.explanation, fa)}
              </dd>
            </div>
          ) : null}
        </dl>

        <p className={`mt-8 text-xs leading-relaxed text-mist/80 print:text-gray-600 ${align}`}>
          {disclaimer}
        </p>
        <p className={`mt-2 text-[10px] text-mist/50 print:text-gray-500 ${align}`}>
          {labels.expires}
        </p>
      </div>
    </div>
  );
}

"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ApiError, DentalResult, fetchSharedCase } from "@/lib/api";
import { UrgencyBadge } from "@/components/UrgencyBadge";
import { useI18n } from "@/lib/i18n";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";

/** Map structured English intake snippets to readable Persian when locale is fa. */
function localizePreview(preview: string, fa: boolean): string {
  if (!preview) return preview;
  if (!fa) return preview;
  let s = preview;
  const pairs: [string, string][] = [
    ["Patient description (excerpt):", "شرح بیمار (خلاصه):"],
    ["Pain region:", "ناحیه درد:"],
    ["Pain severity (0-10):", "شدت درد (۰–۱۰):"],
    ["Duration (days):", "مدت (روز):"],
    ["Associated signs:", "علائم همراه:"],
    ["Triggers:", "محرک‌ها:"],
    ["Patient attached", "بیمار پیوست کرده:"],
    ["clinical photo(s) for visual triage", "عکس بالینی برای ارزیابی تصویری"],
    ["Patient background:", "سوابق بیمار:"],
    ["birth_year:", "سال تولد:"],
    ["upper-right", "بالا راست"],
    ["upper-left", "بالا چپ"],
    ["lower-right", "پایین راست"],
    ["lower-left", "پایین چپ"],
    ["bleeding", "خونریزی"],
    ["swelling", "تورم"],
    ["fever", "تب"],
    ["cold", "سرد"],
    ["sweet", "شیرین"],
    ["hot", "گرم"],
    ["chewing", "جویدن"],
    ["spontaneous", "خودبه‌خودی"],
    ["pressure", "فشار"],
  ];
  for (const [en, faWord] of pairs) {
    s = s.replace(new RegExp(en.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi"), faWord);
  }
  return s;
}

export default function SharePage() {
  const params = useParams();
  const token = String(params?.token || "");
  const { locale } = useI18n();
  const fa = locale === "fa";

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DentalResult | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [disclaimer, setDisclaimer] = useState("");
  const [caseId, setCaseId] = useState("");

  useEffect(() => {
    if (!token) return;
    fetchSharedCase(token)
      .then((data) => {
        setResult(data.result);
        setPreview(data.input_preview || null);
        setDisclaimer(data.disclaimer);
        setCaseId(data.case_id);
      })
      .catch((e) => {
        setError(
          e instanceof ApiError
            ? fa
              ? `خطا ${e.status}`
              : `Error ${e.status}`
            : fa
              ? "لینک نامعتبر یا منقضی شده است"
              : "Link invalid or expired"
        );
      })
      .finally(() => setLoading(false));
  }, [token, fa]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-void text-mist">
        {fa ? "در حال بارگذاری گزارش…" : "Loading shared report…"}
      </div>
    );
  }

  if (error || !result) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-void px-6 text-center text-mist">
        {error || (fa ? "یافت نشد" : "Not found")}
      </div>
    );
  }

  const urgencyKey = result.urgency || "soon";

  return (
    <div className="min-h-screen bg-void px-6 py-12 text-snow">
      <div className="mx-auto mb-4 flex max-w-2xl justify-end">
        <LanguageSwitcher />
      </div>
      <div className="mx-auto max-w-2xl rounded-2xl border border-line bg-surface/60 p-6">
        <p className="text-2xs uppercase tracking-[0.2em] text-accent-dim">
          {fa ? "اشتراک برای دندان‌پزشک · فقط خواندنی" : "Clinician share · read only"}
        </p>
        <h1 className="mt-2 text-xl font-semibold">
          {fa ? "خلاصه ارزیابی دندان‌پزشکی" : "Dental triage summary"}
        </h1>
        <p className="mt-1 text-xs text-mist">
          {fa ? `پرونده ${caseId}` : `Case ${caseId}`}
        </p>

        {preview && (
          <p className="mt-4 rounded-xl border border-line bg-ink/40 p-3 text-xs leading-relaxed text-mist">
            {localizePreview(preview, fa)}
          </p>
        )}

        <dl className="mt-6 space-y-4 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <dt className="text-mist">{fa ? "فوریت" : "Urgency"}</dt>
            <dd>
              {/* UrgencyBadge expects `level` in this codebase */}
              <UrgencyBadge level={urgencyKey as any} />
            </dd>
          </div>

          <div>
            <dt className="text-mist">{fa ? "تشخیص محتمل" : "Probable condition"}</dt>
            <dd className="mt-1 text-snow">{result.condition_probable}</dd>
          </div>

          {!!(result.icdas_stage_estimate || "").trim() &&
            !/^n\/?a/i.test(result.icdas_stage_estimate || "") &&
            (result.icdas_stage_estimate || "").toLowerCase() !== "unknown" && (
              <div>
                <dt className="text-mist">{fa ? "مرحله تخمینی" : "Stage"}</dt>
                <dd className="mt-1 text-snow">{result.icdas_stage_estimate}</dd>
              </div>
            )}

          <div>
            <dt className="text-mist">{fa ? "اقدام پیشنهادی" : "Recommended action"}</dt>
            <dd className="mt-1 leading-relaxed text-snow">{result.recommended_action}</dd>
          </div>

          {result.differential?.length > 0 && (
            <div>
              <dt className="text-mist">{fa ? "تشخیص‌های افتراقی" : "Differential"}</dt>
              <dd className="mt-1">
                <ul className="list-disc pl-5 text-snow">
                  {result.differential.map((d, i) => (
                    <li key={i}>{d}</li>
                  ))}
                </ul>
              </dd>
            </div>
          )}
        </dl>

        <p className="mt-6 text-xs leading-relaxed text-mist">
          {disclaimer ||
            (fa
              ? "خلاصه ارزیابی برای بررسی دندان‌پزشک مجاز. تشخیص قطعی نیست."
              : "Shared triage summary for licensed clinician review only. Not a diagnosis.")}
        </p>
        <p className="mt-2 text-xs text-accent-dim">
          {fa
            ? "این لینک تا ۷ روز معتبر است. جایگزین تشخیص پزشکی نیست."
            : "This link expires in 7 days. Not a medical diagnosis."}
        </p>
      </div>
    </div>
  );
}

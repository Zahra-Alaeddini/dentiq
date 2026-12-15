"use client";

import { useEffect, useState } from "react";
import { useI18n } from "@/lib/i18n";
import {
  ApiError,
  DentalResult,
  searchLiterature,
  LiteraturePaper,
  fetchProfile,
  PatientProfile,
} from "@/lib/api";
import { UrgencyBadge } from "./UrgencyBadge";
import { isTtsSupported, speakText, stopSpeaking } from "@/lib/speech";
import type { Locale } from "@/lib/i18n";
import { ClinicReferral } from "@/components/ClinicReferral";
import { ShareCaseButton } from "@/components/ShareCaseButton";
import { ExplanationBlock } from "@/components/ExplanationBlock";

function sanitizeDisplay(text: string): string {
  return (text || "").replace(/\s*\/\s*/g, " — ").replace(/\//g, " — ");
}

function toFaDigits(v: string | number | null | undefined): string {
  if (v == null) return "";
  return String(v).replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)]);
}

function faText(s: string | null | undefined, fa: boolean): string {
  if (!s) return "";
  return fa ? toFaDigits(s) : s;
}



export function CaseResultCard({
  result,
  caseId,
}: {
  result: DentalResult;
  caseId?: string | null;
}) {
  const { t, locale } = useI18n();
  const fa = locale === "fa";
  const stageText = (result.icdas_stage_estimate || "").trim();
  const showStage =
    !!stageText &&
    !/^n\/?a/i.test(stageText) &&
    !/infection triage/i.test(stageText) &&
    stageText.toLowerCase() !== "unknown";
  const confidencePct = Math.round((result.confidence || 0) * 100);
  const isUrgent =
    result.urgency === "urgent_24h" || result.urgency === "emergency";

  const [litBusy, setLitBusy] = useState(false);
  const [papers, setPapers] = useState<LiteraturePaper[]>([]);
  const [treatmentHint, setTreatmentHint] = useState<string | null>(null);
  const [evidenceNote, setEvidenceNote] = useState<string | null>(null);
  const [litErr, setLitErr] = useState<string | null>(null);
  const [profile, setProfile] = useState<PatientProfile | null>(null);
  const [casePhotos, setCasePhotos] = useState<string[]>([]);

  useEffect(() => {
    if (!caseId) return;
    try {
      const pending = sessionStorage.getItem("dentiq_pending_photos");
      if (pending) {
        sessionStorage.setItem(`dentiq_case_photos_${caseId}`, pending);
        try {
          sessionStorage.removeItem("dentiq_pending_photos");
        } catch { /* */ }
      }
      const raw = sessionStorage.getItem(`dentiq_case_photos_${caseId}`);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) {
          setCasePhotos(
            parsed
              .filter((x: unknown) => typeof x === "string" && (x as string).startsWith("data:"))
              .slice(0, 4) as string[]
          );
        }
      }
    } catch {
      setCasePhotos([]);
    }
  }, [caseId]);

  useEffect(() => {
    fetchProfile()
      .then(setProfile)
      .catch(() => setProfile(null));
  }, []);

  function handlePrint() {
    // Allow print stylesheet + images to paint before dialog
    const run = () => window.print();
    if (casePhotos.length === 0) {
      run();
      return;
    }
    const imgs = casePhotos.map((src) => {
      const im = new Image();
      im.src = src;
      return im.decode ? im.decode().catch(() => undefined) : Promise.resolve();
    });
    Promise.all(imgs).then(() => setTimeout(run, 50)).catch(run);
  }

  function sanitizeForSpeech(text: string): string {
    let s = (text || "")
      .replace(/[•●]/g, fa ? "، " : ", ")
      .replace(/\n+/g, ". ")
      .replace(/\s*[\/|]+\s*/g, fa ? " یا " : " or ")
      .replace(/N\/?A/gi, "")
      .replace(/—|–/g, fa ? "، " : ", ")
      .replace(/\s{2,}/g, " ")
      .trim();
    if (fa) {
      s = s.replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)]!);
    }
    return s;
  }

  function handleListenWhy() {
    if (fa || !isTtsSupported()) return;
    stopSpeaking();
    const raw =
      (result as { explanation?: string }).explanation ||
      ((result as { raw?: { explanation?: string } }).raw || {}).explanation ||
      "";
    const text = sanitizeForSpeech(raw);
    if (!text) return;
    // speech.ts accepts "en" | "fa" (and Locale); keep literal to satisfy TS
    speakText(text, fa ? "fa" : "en");
  }

  function handleListenTreatment() {
    if (fa || !isTtsSupported()) return;
    stopSpeaking();
    const parts = [
      sanitizeForSpeech(treatmentHint || ""),
      sanitizeForSpeech(evidenceNote || ""),
      ...papers.slice(0, 2).map((p) => sanitizeForSpeech(p.title || "")),
    ].filter(Boolean);
    const script = parts.join(". ");
    if (!script) return;
    speakText(script, fa ? "fa" : "en");
  }

  function handleStopListen() {
    stopSpeaking();
  }

  useEffect(() => {
    if (!result?.condition_probable) return;
    let cancelled = false;
    (async () => {
      setLitBusy(true);
      try {
        // Prefer clinical labels over long action prose for PMC
        const q = [
          result.condition_probable,
          ...(result.differential || []).slice(0, 2),
          result.urgency,
        ]
          .filter(Boolean)
          .join(" ");
        const data = await searchLiterature(q, locale as string);
        if (!cancelled) {
          setPapers(data.papers || []);
          setTreatmentHint(
            (data as { care_pathway?: string }).care_pathway ||
              data.treatment_hint ||
              null
          );
          setEvidenceNote((data as { evidence_note?: string }).evidence_note || null);
        }
      } catch {
        /* optional */
      } finally {
        if (!cancelled) setLitBusy(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [result?.condition_probable, result?.recommended_action, result?.urgency, locale]);

  async function runLiteratureSearch() {
    setLitBusy(true);
    setLitErr(null);
    try {
      const q =
        [
          result.condition_probable,
          ...(result.differential || []).slice(0, 2),
          result.urgency,
        ]
          .filter(Boolean)
          .join(" ") || "odontogenic infection dental management";
      const data = await searchLiterature(q, locale as string);
      setPapers(data.papers || []);
      setTreatmentHint(
        (data as { care_pathway?: string }).care_pathway || data.treatment_hint || null
      );
      setEvidenceNote((data as { evidence_note?: string }).evidence_note || null);
    } catch (e) {
      setLitErr(e instanceof ApiError ? e.detail : t("errors.generic"));
    } finally {
      setLitBusy(false);
    }
  }

  function currentShamsiYear(): number {
    const g = new Date().getFullYear();
    const m = new Date().getMonth();
    return m >= 2 ? g - 621 : g - 622;
  }

  /** API stores Gregorian; FA print shows Shamsi like the health profile. */
  function displayBirthYear(p: PatientProfile | null): number | null {
    if (!p?.birth_year) return null;
    const y = Number(p.birth_year);
    if (Number.isNaN(y)) return null;
    if (fa) {
      if (y >= 1300 && y <= 1500) return y;
      if (y >= 1920 && y <= new Date().getFullYear() + 1) {
        return currentShamsiYear() - (new Date().getFullYear() - y) > 0
          ? y - 621 // approximate fixed offset used across the app
          : y - 621;
      }
      // standard app conversion
      if (y >= 1900) return y - 621;
      return y;
    }
    // EN: Gregorian only
    if (y >= 1300 && y <= 1500) return y + 621;
    return y;
  }

  function ageFromProfile(p: PatientProfile | null): string | null {
    const by = displayBirthYear(p);
    if (by == null) return null;
    if (fa) {
      return String(Math.max(0, currentShamsiYear() - by));
    }
    return String(Math.max(0, new Date().getFullYear() - by));
  }

  function genderLabel(g: string | null | undefined): string | null {
    if (!g) return null;
    const s = String(g).toLowerCase().trim();
    if (fa) {
      if (s === "female" || s === "f" || s === "زن") return "زن";
      if (s === "male" || s === "m" || s === "مرد") return "مرد";
      if (s === "other" || s === "prefer_not" || s === "سایر") return "سایر";
      return g;
    }
    if (s === "زن" || s === "female" || s === "f") return "Female";
    if (s === "مرد" || s === "male" || s === "m") return "Male";
    if (s === "سایر" || s === "other") return "Other";
    return g;
  }

  const historyLabels: Record<string, { fa: string; en: string }> = {
    diabetes: { fa: "دیابت", en: "Diabetes" },
    pregnancy: { fa: "بارداری", en: "Pregnancy" },
    smoker: { fa: "دخانیات", en: "Tobacco" },
    hypertension: { fa: "فشار خون", en: "Hypertension" },
    heart_disease: { fa: "بیماری قلبی", en: "Heart disease" },
    bleeding_disorder: { fa: "اختلال خونریزی", en: "Bleeding disorder" },
    anticoagulant: { fa: "رقیق‌کننده خون", en: "Anticoagulant" },
    bisphosphonate: { fa: "بیس‌فسفونات", en: "Bisphosphonate" },
    osteoporosis: { fa: "پوکی استخوان", en: "Osteoporosis" },
    asthma: { fa: "آسم", en: "Asthma" },
    kidney_disease: { fa: "کلیه", en: "Kidney disease" },
    liver_disease: { fa: "کبد", en: "Liver disease" },
    immunosuppression: { fa: "ضعف ایمنی", en: "Immunosuppression" },
    chemotherapy_radiation: { fa: "شیمی/پرتو", en: "Chemo/radiation" },
    epilepsy: { fa: "صرع", en: "Epilepsy" },
    thyroid: { fa: "تیروئید", en: "Thyroid" },
    prosthetic_joint: { fa: "مفصل مصنوعی", en: "Prosthetic joint" },
    hepatitis: { fa: "هپاتیت", en: "Hepatitis" },
  };

  const activeHistory = (() => {
    if (!profile) return [] as string[];
    const flags = { ...(profile.history_flags || {}) } as Record<string, boolean>;
    if (profile.diabetes) flags.diabetes = true;
    if (profile.pregnancy) flags.pregnancy = true;
    if (profile.smoker) flags.smoker = true;
    return Object.entries(flags)
      .filter(([, v]) => v)
      .map(([k]) => (fa ? historyLabels[k]?.fa : historyLabels[k]?.en) || k);
  })();

    return (
    <div
      id="assessment-report"
      className="rounded-2xl border border-line bg-surface p-6 shadow-card print:border-0 print:shadow-none print:bg-white print:text-black"
    >
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h3 className="text-lg font-medium tracking-tight text-snow print:text-black">
          {t("result.title")}
        </h3>
        <UrgencyBadge level={result.urgency} />
      </div>

      {/* Patient profile block — visible on print / PDF */}
      <div className="mb-5 hidden rounded-xl border border-gray-300 p-3 text-xs print:block">
        <p className="font-semibold">
          {fa ? "خلاصه برای دندان‌پزشک · پرونده بیمار" : "Clinician summary · patient profile"}
        </p>
        {profile && (
          <ul className="mt-2 space-y-1 text-gray-800">
            {ageFromProfile(profile) && (
              <li>
                {fa ? "سن تقریبی:" : "Approx. age:"}{" "}
                {fa ? toFaDigits(ageFromProfile(profile)!) : ageFromProfile(profile)}
              </li>
            )}
            {displayBirthYear(profile) != null && (
              <li>
                {fa ? "سال تولد (هجری شمسی):" : "Birth year (Gregorian):"}{" "}
                {fa ? toFaDigits(displayBirthYear(profile)!) : displayBirthYear(profile)}
              </li>
            )}
            {genderLabel(profile.gender) && (
              <li>
                {fa ? "جنسیت:" : "Gender:"} {genderLabel(profile.gender)}
              </li>
            )}
            {activeHistory.length > 0 && (
              <li>
                {fa ? "سوابق:" : "History:"} {activeHistory.join(fa ? "، " : ", ")}
              </li>
            )}
            {profile.allergies_note && (
              <li>
                {fa ? "حساسیت:" : "Allergies:"} {profile.allergies_note}
              </li>
            )}
            {profile.meds_note && (
              <li>
                {fa ? "داروها:" : "Medications:"} {profile.meds_note}
              </li>
            )}
          </ul>
        )}
        {casePhotos.length > 0 ? (
          <div className="mt-3">
            <p className="mb-2 font-medium text-gray-800">
              {fa
                ? `عکس‌های بالینی پیوست‌شده (${casePhotos.length})`
                : `Attached clinical photos (${casePhotos.length})`}
            </p>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {casePhotos.map((src, i) => (
                <figure key={i} className="overflow-hidden rounded-lg border border-gray-300 bg-white">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={src}
                    alt={fa ? `عکس بالینی ${toFaDigits(i + 1)}` : `Clinical photo ${i + 1}`}
                    className="h-28 w-full object-cover print:h-32"
                  />
                  <figcaption className="px-1 py-0.5 text-center text-[9px] text-gray-600">
                    {fa ? `نما ${toFaDigits(i + 1)}` : `View ${i + 1}`}
                  </figcaption>
                </figure>
              ))}
            </div>
          </div>
        ) : (
          <p className="mt-2 text-[10px] text-gray-600">
            {fa ? "عکس بالینی برای این ارزیابی پیوست نشده است." : "No clinical photos attached to this assessment."}
          </p>
        )}
      </div>

      <dl className="space-y-5 text-sm">
        <div>
          <dt className="text-2xs font-medium uppercase tracking-wider text-mist print:text-gray-600">
            {t("result.condition")}
          </dt>
          <dd className="mt-1.5 text-snow print:text-black">{faText(sanitizeDisplay(result.condition_probable), fa)}</dd>
        </div>
        {showStage && (
          <div>
            <dt className="text-2xs font-medium uppercase tracking-wider text-mist print:text-gray-600">
              {t("result.stage")}
            </dt>
            <dd className="mt-1.5 text-snow print:text-black">{faText(stageText, fa)}</dd>
          </div>
        )}
        <div>
          <dt className="text-2xs font-medium uppercase tracking-wider text-mist print:text-gray-600">
            {t("result.confidence")}
          </dt>
          <dd className="mt-2">
            <div className="h-1 w-full overflow-hidden rounded-full bg-white/10 print:bg-gray-200">
              <div
                className="h-full rounded-full bg-snow print:bg-black"
                style={{ width: `${confidencePct}%` }}
              />
            </div>
            <span className="mt-1.5 inline-block text-xs text-mist print:text-gray-700">
              {fa ? toFaDigits(confidencePct) + "٪" : confidencePct + "%"}
            </span>
          </dd>
        </div>
        <div>
          <dt className="text-2xs font-medium uppercase tracking-wider text-mist print:text-gray-600">
            {t("result.recommended_action")}
          </dt>
          <dd className="mt-1.5 leading-relaxed text-snow print:text-black">
            {faText(sanitizeDisplay(result.recommended_action), fa)}
          </dd>
        </div>
        {result.differential?.length > 0 && (
          <div>
            <dt className="text-2xs font-medium uppercase tracking-wider text-mist print:text-gray-600">
              {t("result.differential")}
            </dt>
            <dd className="mt-1.5">
              <ul className="list-inside list-disc text-snow print:text-black">
                {result.differential.map((d) => (
                  <li key={d}>{faText(d, fa)}</li>
                ))}
              </ul>
            </dd>
          </div>
        )}
        {result.explanation && (
          <div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <dt className="text-2xs font-medium uppercase tracking-wider text-mist print:text-gray-600">
                {fa ? "چرا این نتیجه؟" : t("result.why") || "Why this result"}
              </dt>
              {/* TTS only in English — Windows often has no fa-IR voice */}
              {!fa && isTtsSupported() && (
                <div className="flex gap-1.5 print:hidden">
                  <button
                    type="button"
                    onClick={handleListenWhy}
                    className="rounded-full border border-line px-3 py-1 text-[10px] text-mist hover:text-snow"
                  >
                    Play
                  </button>
                  <button
                    type="button"
                    onClick={handleStopListen}
                    className="rounded-full border border-line px-3 py-1 text-[10px] text-mist hover:text-snow"
                  >
                    Stop
                  </button>
                </div>
              )}
            </div>
            <dd className="mt-1.5 leading-relaxed text-mist print:text-gray-800">
              <ExplanationBlock text={faText((result as any).explanation ?? (result as any).raw?.explanation, fa)} fa={fa} />
            </dd>
          </div>
        )}
      </dl>

      {/* Literature: care pathway + published evidence */}
      <div className="mt-5 rounded-xl border border-line bg-ink/40 p-3 print:border-gray-300 print:bg-white">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs font-medium text-snow print:text-black">
            {fa ? "مسیر مراقبت و شواهد علمی" : "Care pathway & scientific evidence"}
          </p>
          <div className="flex flex-wrap items-center gap-1.5 print:hidden">
            {!fa && isTtsSupported() && (treatmentHint || papers.length > 0) && (
              <>
                <button
                  type="button"
                  onClick={handleListenTreatment}
                  className="rounded-full border border-line px-3 py-1 text-[10px] text-mist hover:text-snow"
                >
                  Play treatment
                </button>
                <button
                  type="button"
                  onClick={handleStopListen}
                  className="rounded-full border border-line px-3 py-1 text-[10px] text-mist hover:text-snow"
                >
                  Stop
                </button>
              </>
            )}
            <button
              type="button"
              disabled={litBusy}
              onClick={runLiteratureSearch}
              className="rounded-full border border-line px-3 py-1 text-[11px] text-mist hover:text-snow disabled:opacity-50"
            >
              {litBusy ? (fa ? "در حال جستجو…" : "Searching…") : fa ? "جستجوی مجدد مقالات" : "Search papers again"}
            </button>
          </div>
        </div>
        {litErr && <p className="mt-2 text-xs text-urgency-emergency">{litErr}</p>}
        {litBusy && !treatmentHint && (
          <p className="mt-2 text-[11px] text-mist">
            {fa ? "در حال بازیابی مسیر مراقبت و مقالات از Europe PMC…" : "Retrieving care pathway and Europe PMC articles…"}
          </p>
        )}
        {treatmentHint && (
          <div className="mt-2">
            {/*<p className="text-[10px] font-semibold uppercase tracking-wide text-violet-300/90 print:text-gray-700">*/}
            {/*  {fa ? "مسیر مراقبت" : "Care pathway"}*/}
            {/*</p>*/}
            <p className="mt-1 text-xs leading-relaxed text-mist print:text-gray-800">
              {faText(treatmentHint, fa)}
            </p>
          </div>
        )}
        {evidenceNote && (
          <p className="mt-2 text-[11px] leading-relaxed text-mist/90 print:text-gray-700">
            {faText(evidenceNote, fa)}
          </p>
        )}
        {papers.length > 0 && (
          <ul className="mt-3 space-y-3">
            {papers.map((p, i) => (
              <li key={i} className="border-t border-line/60 pt-2 text-[11px] text-mist print:border-gray-200 print:text-gray-800 first:border-0 first:pt-0">
                <p className="font-medium text-snow/95 print:text-black">
                  {fa ? toFaDigits(i + 1) : i + 1}. {p.title}
                  {p.year ? ` (${fa ? toFaDigits(p.year) : p.year})` : ""}
                </p>
                {(p as { journal?: string }).journal && (
                  <p className="mt-0.5 text-[10px] text-mist/80 print:text-gray-600">
                    {(p as { journal?: string }).journal}
                  </p>
                )}
                {(p as { abstract_snippet?: string }).abstract_snippet && (
                  <p className="mt-1 text-[10px] leading-relaxed text-mist/85 print:text-gray-700">
                    {fa ? "چکیده: " : "Abstract: "}
                    {faText((p as { abstract_snippet?: string }).abstract_snippet || "", fa)}
                  </p>
                )}
                {p.source_url && (
                  <p className="mt-1">
                    <a href={p.source_url} target="_blank" rel="noreferrer" className="underline">
                      {fa ? "مشاهده منبع" : "Open source"}
                    </a>
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
        {!litBusy && !papers.length && treatmentHint && (
          <p className="mt-2 text-[10px] text-mist/80 print:text-gray-600">
            {fa
              ? "اگر فهرستی خالی است، سرویس مقالات موقتاً در دسترس نبوده یا نتیجهٔ نزدیکی پیدا نشده است."
              : "If no papers are listed, the literature service was unavailable or no close match was found."}
          </p>
        )}
      </div>

      <p className="mt-4 text-[11px] text-accent-dim print:text-gray-600">
        {(() => {
          const d = (result.disclaimer || "").trim();
          const hasFa = /[\u0600-\u06FF]/.test(d);
          if (fa) {
            return hasFa && d
              ? d
              : "فقط پشتیبانی تصمیم‌گیری است و جایگزین معاینه حضوری دندان‌پزشک نیست.";
          }
          // English UI: never show Persian disclaimer
          if (!d || hasFa) {
            return "Decision-support only. Not a substitute for an in-person dental examination.";
          }
          return d;
        })()}
      </p>

      {/* Print + Share side by side — stable layout */}
      <div className="mt-5 flex flex-wrap items-start gap-2 print:hidden">
        <button
          type="button"
          onClick={handlePrint}
          className="rounded-full border border-line px-4 py-2 text-xs text-mist hover:text-snow"
        >
          {t("result.print") || (fa ? "چاپ / PDF" : "Print / PDF")}
        </button>
        {caseId && (
          <ShareCaseButton caseId={caseId} />
        )}
      </div>
      <ClinicReferral
        caseId={caseId}
        urgent={isUrgent}
        condition={result.condition_probable}
        urgencyLabel={
          result.urgency === "emergency"
            ? fa
              ? "اورژانس"
              : "Emergency"
            : result.urgency === "urgent_24h"
              ? fa
                ? "فوری — ظرف ۲۴ ساعت"
                : "Within 24 hours"
              : result.urgency === "soon"
                ? fa
                  ? "به‌زودی"
                  : "Soon"
                : fa
                  ? "معمولی"
                  : "Routine"
        }
        recommendedAction={result.recommended_action}
      />
    </div>
  );
}
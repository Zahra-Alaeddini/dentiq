"use client";

import { useCallback, useEffect, useState } from "react";
import { useI18n } from "@/lib/i18n";
import { CaseListItem, getProfile, listDentalCases, PatientProfile } from "@/lib/api";

type Props = {
  onOpenHistory?: () => void;
  onOpenProfile?: () => void;
  historyRefreshKey?: number;
  profileData?: PatientProfile | null;
};

const FLAG_LABELS: Record<string, { fa: string; en: string }> = {
  diabetes: { fa: "دیابت", en: "Diabetes" },
  pregnancy: { fa: "بارداری", en: "Pregnancy" },
  smoker: { fa: "مصرف دخانیات", en: "Tobacco use" },
  hypertension: { fa: "فشار خون بالا", en: "High blood pressure" },
  heart_disease: { fa: "بیماری قلبی / دریچه‌ای", en: "Heart / valve disease" },
  bleeding_disorder: { fa: "اختلال انعقاد / خونریزی", en: "Bleeding disorder" },
  anticoagulant: { fa: "مصرف رقیق‌کننده خون", en: "Blood thinners" },
  bisphosphonate: { fa: "بیس‌فسفونات (پوکی استخوان)", en: "Bisphosphonates" },
  osteoporosis: { fa: "پوکی استخوان", en: "Osteoporosis" },
  asthma: { fa: "آسم / بیماری تنفسی", en: "Asthma / respiratory" },
  kidney_disease: { fa: "بیماری کلیه", en: "Kidney disease" },
  liver_disease: { fa: "بیماری کبد", en: "Liver disease" },
  immunosuppression: { fa: "ضعف ایمنی / پیوند", en: "Immunosuppression" },
  chemotherapy_radiation: {
    fa: "شیمی‌درمانی یا پرتودرمانی (سر و گردن)",
    en: "Chemo or head/neck radiation",
  },
  epilepsy: { fa: "صرع", en: "Epilepsy" },
  thyroid: { fa: "بیماری تیروئید", en: "Thyroid disease" },
  prosthetic_joint: { fa: "مفصل مصنوعی / پروتز", en: "Prosthetic joint" },
  hepatitis: { fa: "هپاتیت (B یا C)", en: "Hepatitis B or C" },
  none: { fa: "بدون مورد خاص", en: "None" },
};

function toFaDigits(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return "";
  const s = String(value);
  const map: Record<string, string> = {
    "0": "۰",
    "1": "۱",
    "2": "۲",
    "3": "۳",
    "4": "۴",
    "5": "۵",
    "6": "۶",
    "7": "۷",
    "8": "۸",
    "9": "۹",
  };
  return s.replace(/[0-9]/g, (d) => map[d] || d);
}

function collectFlagLabels(p: PatientProfile | null, fa: boolean): string[] {
  if (!p) return [];
  const labels: string[] = [];
  const seen = new Set<string>();
  const push = (key: string) => {
    if (!key || seen.has(key)) return;
    seen.add(key);
    const lab = FLAG_LABELS[key];
    labels.push(lab ? (fa ? lab.fa : lab.en) : key);
  };
  if (p.diabetes) push("diabetes");
  if (p.pregnancy) push("pregnancy");
  if (p.smoker) push("smoker");
  const flags = p.history_flags || {};
  Object.entries(flags).forEach(([k, v]) => {
    if (v) push(k);
  });
  return labels;
}

export function AccountSidebar({
  onOpenHistory,
  onOpenProfile,
  historyRefreshKey,
  profileData,
}: Props) {
  const { locale } = useI18n();
  const fa = locale === "fa";
  const [profile, setProfile] = useState<PatientProfile | null>(profileData ?? null);
  const [history, setHistory] = useState<CaseListItem[]>([]);

  useEffect(() => {
    if (profileData !== undefined && profileData !== null) {
      setProfile(profileData);
    }
  }, [profileData]);

  const load = useCallback(() => {
    getProfile()
      .then((p) => {
        let display: PatientProfile | null = p;
        try {
          const raw = localStorage.getItem("dentiq_profile_display");
          if (raw) {
            const cached = JSON.parse(raw);
            display = {
              ...(p || {}),
              // Prefer cached display year (may be Shamsi as typed by user)
              birth_year:
                cached.birth_year != null ? cached.birth_year : p?.birth_year ?? null,
              gender: cached.gender ?? p?.gender ?? null,
              history_flags: {
                ...(p?.history_flags || {}),
                ...(cached.history_flags || {}),
              },
              allergies_note: cached.allergies_note ?? p?.allergies_note,
              meds_note: cached.meds_note ?? p?.meds_note,
              diabetes: !!(
                p?.diabetes ||
                cached.history_flags?.diabetes ||
                cached.diabetes
              ),
              pregnancy: !!(
                p?.pregnancy ||
                cached.history_flags?.pregnancy ||
                cached.pregnancy
              ),
              smoker: !!(p?.smoker || cached.history_flags?.smoker || cached.smoker),
            };
          }
        } catch {
          /* */
        }
        if (profileData) {
          setProfile(profileData);
        } else {
          setProfile(display);
        }
      })
      .catch(() => {
        /* keep */
      });
    listDentalCases()
      .then(setHistory)
      .catch(() => setHistory([]));
  }, [profileData]);

  useEffect(() => {
    load();
  }, [load, historyRefreshKey]);

  useEffect(() => {
    const onProfile = (ev: Event) => {
      const detail = (ev as CustomEvent<PatientProfile>).detail;
      if (detail && typeof detail === "object") {
        setProfile({ ...detail });
      } else {
        load();
      }
    };
    window.addEventListener("dentiq-profile-saved", onProfile as EventListener);
    return () => window.removeEventListener("dentiq-profile-saved", onProfile as EventListener);
  }, [load]);

  const rawBy = profile?.birth_year != null ? Number(profile.birth_year) : null;
  // Normalize for display: FA → Shamsi, EN → Gregorian (API may store Gregorian)
  const by = (() => {
    if (rawBy == null || Number.isNaN(rawBy)) return null;
    const g = new Date().getFullYear();
    const m = new Date().getMonth();
    const shamsiNow = m >= 2 ? g - 621 : g - 622;
    if (fa) {
      // Gregorian from API → Shamsi for display
      if (rawBy >= 1920 && rawBy <= g + 1) return m >= 2 ? rawBy - 621 : rawBy - 622;
      if (rawBy >= 1300 && rawBy <= shamsiNow) return rawBy;
      return rawBy;
    }
    // EN: Shamsi typed in cache → Gregorian
    if (rawBy >= 1300 && rawBy <= 1500) return rawBy + 621;
    return rawBy;
  })();
  const age = (() => {
    if (by == null) return null;
    const g = new Date().getFullYear();
    const m = new Date().getMonth();
    const shamsiNow = m >= 2 ? g - 621 : g - 622;
    if (fa) {
      if (by >= 1300 && by <= shamsiNow) return Math.max(0, shamsiNow - by);
      return null;
    }
    if (by >= 1920 && by <= g) return Math.max(0, g - by);
    return null;
  })();

  const flagLabels = collectFlagLabels(profile, fa);
  const genderLabel = (() => {
    if (!profile?.gender) return null;
    const g = String(profile.gender).toLowerCase();
    if (fa) {
      if (g === "male" || g === "m") return "مرد";
      if (g === "female" || g === "f") return "زن";
      return profile.gender;
    }
    return profile.gender;
  })();

  const n = (v: string | number | null | undefined) => (fa ? toFaDigits(v) : String(v ?? ""));

  return (
    <aside className="mb-6 space-y-3 print:hidden lg:mb-0">
      <div className="rounded-2xl border border-violet-500/25 bg-violet-950/30 p-4">
        <div className="flex items-center justify-between gap-2">
          <p className="text-[10px] uppercase tracking-[0.16em] text-violet-300/80">
            {fa ? "پروفایل سلامت" : "Health profile"}
          </p>
          <button
            type="button"
            onClick={onOpenProfile}
            className="text-[10px] text-violet-300 hover:underline"
          >
            {fa ? "ویرایش" : "Edit"}
          </button>
        </div>
        {profile ? (
          <div className="mt-2 space-y-1 text-xs text-mist">
            {age != null && !Number.isNaN(age) && (
              <p>
                {fa ? "سن تقریبی:" : "Approx. age:"}{" "}
                <span className="text-snow">{n(age)}</span>
              </p>
            )}
            {by != null && (
              <p>
                {fa ? "سال تولد (هجری شمسی):" : "Birth year (Gregorian):"}{" "}
                <span className="text-snow">{n(by)}</span>
              </p>
            )}
            {genderLabel && (
              <p>
                {fa ? "جنسیت:" : "Gender:"}{" "}
                <span className="text-snow">{genderLabel}</span>
              </p>
            )}
            {flagLabels.length > 0 ? (
              <p>
                {fa ? "سوابق:" : "History:"}{" "}
                <span className="text-snow">{flagLabels.join(fa ? "، " : ", ")}</span>
              </p>
            ) : (
              <p className="text-mist/70">
                {fa ? "هنوز سابقهٔ خاصی ثبت نشده." : "No special history saved yet."}
              </p>
            )}
            {profile.allergies_note ? (
              <p className="truncate">
                {fa ? "آلرژی:" : "Allergies:"}{" "}
                <span className="text-snow">{profile.allergies_note}</span>
              </p>
            ) : null}
            {profile.meds_note ? (
              <p className="truncate">
                {fa ? "داروها:" : "Medications:"}{" "}
                <span className="text-snow">{profile.meds_note}</span>
              </p>
            ) : null}
          </div>
        ) : (
          <p className="mt-2 text-xs text-mist/70">
            {fa ? "پروفایل را تکمیل کنید." : "Complete your profile."}
          </p>
        )}
      </div>

      <div className="rounded-2xl border border-line bg-surface/50 p-4">
        <div className="flex items-center justify-between gap-2">
          <p className="text-[10px] uppercase tracking-[0.16em] text-accent-dim">
            {fa ? "تاریخچه ارزیابی" : "Assessment history"}
          </p>
          <button
            type="button"
            onClick={onOpenHistory}
            className="text-[10px] text-mist hover:underline"
          >
            {fa ? "همه" : "All"}
          </button>
        </div>
        <ul className="mt-2 max-h-40 space-y-1.5 overflow-y-auto text-xs">
          {history.length === 0 ? (
            <li className="text-mist/60">{fa ? "موردی نیست" : "No cases yet"}</li>
          ) : (
            history.slice(0, 8).map((h) => (
              <li
                key={h.case_id}
                className="truncate rounded-lg border border-line/60 bg-ink/30 px-2 py-1.5 text-mist"
                title={h.condition_probable || h.case_id}
              >
                <span className="text-snow/90">
                  {h.condition_probable || (fa ? "ارزیابی" : "Case")}
                </span>
                {h.created_at ? (
                  <span className="mt-0.5 block text-[10px] text-mist/50">
                    {fa ? toFaDigits(String(h.created_at).slice(0, 10)) : String(h.created_at).slice(0, 10)}
                  </span>
                ) : null}
              </li>
            ))
          )}
        </ul>
      </div>
    </aside>
  );
}

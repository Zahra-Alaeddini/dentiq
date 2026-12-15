"use client";

import { useEffect, useMemo, useState } from "react";
import { useI18n } from "@/lib/i18n";
import { ApiError, fetchProfile, PatientProfile, updateProfile } from "@/lib/api";

/** Approximate current Persian (Shamsi) year from Gregorian. */
function currentShamsiYear(): number {
  const g = new Date().getFullYear();
  const m = new Date().getMonth();
  // Rough Nowruz boundary (Mar ≈ month index 2)
  return m >= 2 ? g - 621 : g - 622;
}

function currentGregorianYear(): number {
  return new Date().getFullYear();
}

/** API stores Gregorian; FA UI uses Shamsi. */
function gregorianToShamsiYear(g: number): number {
  if (g >= 1300 && g <= 1500) return g; // already Shamsi
  if (g < 1900 || g > currentGregorianYear() + 1) return g;
  const m = new Date().getMonth();
  return m >= 2 ? g - 621 : g - 622;
}

function shamsiToGregorianYear(s: number): number {
  if (s >= 1900) return s; // already Gregorian
  return s + 621;
}

function isShamsiYear(y: number): boolean {
  const maxS = currentShamsiYear();
  return y >= 1300 && y <= maxS;
}

function isGregorianYear(y: number): boolean {
  const maxG = currentGregorianYear();
  return y >= 1920 && y <= maxG;
}

function calcAge(birthYear: number | null | undefined, fa: boolean): number | null {
  if (birthYear == null || Number.isNaN(birthYear)) return null;
  if (fa) {
    if (!isShamsiYear(birthYear)) return null;
    return Math.max(0, currentShamsiYear() - birthYear);
  }
  if (!isGregorianYear(birthYear)) return null;
  return Math.max(0, currentGregorianYear() - birthYear);
}

/** Dentist-relevant history flags (stable API keys). */
export const HISTORY_FLAG_KEYS = [
  "diabetes",
  "pregnancy",
  "smoker",
  "hypertension",
  "heart_disease",
  "bleeding_disorder",
  "anticoagulant",
  "bisphosphonate",
  "osteoporosis",
  "asthma",
  "kidney_disease",
  "liver_disease",
  "immunosuppression",
  "chemotherapy_radiation",
  "epilepsy",
  "thyroid",
  "prosthetic_joint",
  "hepatitis",
] as const;

export type HistoryFlagKey = (typeof HISTORY_FLAG_KEYS)[number];

const LABELS: Record<HistoryFlagKey, { fa: string; en: string }> = {
  diabetes: { fa: "دیابت", en: "Diabetes" },
  pregnancy: { fa: "بارداری", en: "Pregnancy" },
  smoker: { fa: "مصرف دخانیات", en: "Tobacco use" },
  hypertension: { fa: "فشار خون بالا", en: "High blood pressure" },
  heart_disease: { fa: "بیماری قلبی / دریچه‌ای", en: "Heart / valve disease" },
  bleeding_disorder: { fa: "اختلال انعقاد / خونریزی", en: "Bleeding disorder" },
  anticoagulant: { fa: "مصرف رقیق‌کننده خون", en: "Blood thinners (anticoagulants)" },
  bisphosphonate: { fa: "بیس‌فسفونات (پوکی استخوان)", en: "Bisphosphonates (bone drugs)" },
  osteoporosis: { fa: "پوکی استخوان", en: "Osteoporosis" },
  asthma: { fa: "آسم / بیماری تنفسی", en: "Asthma / respiratory disease" },
  kidney_disease: { fa: "بیماری کلیه", en: "Kidney disease" },
  liver_disease: { fa: "بیماری کبد", en: "Liver disease" },
  immunosuppression: { fa: "ضعف ایمنی / پیوند", en: "Immunosuppression / transplant" },
  chemotherapy_radiation: {
    fa: "شیمی‌درمانی یا پرتودرمانی (سر و گردن)",
    en: "Chemo or head/neck radiation",
  },
  epilepsy: { fa: "صرع", en: "Epilepsy" },
  thyroid: { fa: "بیماری تیروئید", en: "Thyroid disease" },
  prosthetic_joint: { fa: "مفصل مصنوعی / پروتز", en: "Prosthetic joint" },
  hepatitis: { fa: "هپاتیت (B یا C)", en: "Hepatitis B or C" },
};

function emptyFlags(): Record<HistoryFlagKey, boolean> {
  return Object.fromEntries(HISTORY_FLAG_KEYS.map((k) => [k, false])) as Record<
    HistoryFlagKey,
    boolean
  >;
}

export function ProfileForm({ onSaved }: { onSaved?: (p?: unknown) => void } = {}) {
  const { t, locale } = useI18n();
  const fa = locale === "fa";

  const [form, setForm] = useState<PatientProfile>({
    country: "IR",
    diabetes: false,
    pregnancy: false,
    smoker: false,
    history_flags: {},
  });
  const [flags, setFlags] = useState<Record<HistoryFlagKey, boolean>>(emptyFlags());
  const [noneHx, setNoneHx] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetchProfile()
      .then((p) => {
        let by = p.birth_year ?? null;
        // API stores Gregorian — show Shamsi in FA UI, Gregorian in EN UI
        if (by != null) {
          if (fa && isGregorianYear(by)) by = gregorianToShamsiYear(by);
          if (!fa && isShamsiYear(by)) by = shamsiToGregorianYear(by);
        }
        setForm({ ...p, birth_year: by });
        const next = emptyFlags();
        const src = (p.history_flags || {}) as Record<string, boolean>;
        for (const k of HISTORY_FLAG_KEYS) {
          next[k] = !!(src[k] ?? (p as any)[k]);
        }
        if (p.diabetes) next.diabetes = true;
        if (p.pregnancy) next.pregnancy = true;
        if (p.smoker) next.smoker = true;
        setFlags(next);
        const anyOn = HISTORY_FLAG_KEYS.some((k) => next[k]);
        setNoneHx(!anyOn && p.birth_year != null);
      })
      .catch(() => setErr(t("profile.load_error")));
  }, [t, fa]);

  const age = useMemo(() => calcAge(form.birth_year ?? null, fa), [form.birth_year, fa]);

  function toggleNone(checked: boolean) {
    setNoneHx(checked);
    if (checked) {
      setFlags(emptyFlags());
      setForm((f) => ({
        ...f,
        diabetes: false,
        pregnancy: false,
        smoker: false,
        history_flags: {},
      }));
    }
  }

  function toggleFlag(key: HistoryFlagKey, checked: boolean) {
    if (checked) setNoneHx(false);
    setFlags((prev) => {
      const next = { ...prev, [key]: checked };
      setForm((f) => ({
        ...f,
        diabetes: next.diabetes,
        pregnancy: next.pregnancy,
        smoker: next.smoker,
        history_flags: { ...next },
      }));
      return next;
    });
  }

  async function save() {
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      let birth = form.birth_year ?? null;
      if (birth != null) {
        if (fa && !isShamsiYear(birth)) {
          setErr(
            `سال تولد را به هجری شمسی وارد کنید (مثلاً ${currentShamsiYear() - 30} تا ${currentShamsiYear()}).`
          );
          setBusy(false);
          return;
        }
        if (!fa && !isGregorianYear(birth)) {
          setErr(
            `Enter birth year in Gregorian calendar only (e.g. 1970–${currentGregorianYear()}).`
          );
          setBusy(false);
          return;
        }
      }
      const payload: PatientProfile = {
        ...form,
        diabetes: noneHx ? false : flags.diabetes,
        pregnancy: noneHx ? false : flags.pregnancy,
        smoker: noneHx ? false : flags.smoker,
        history_flags: noneHx ? {} : { ...flags },
      };
      // Persist Gregorian on server always
      if (birth != null) {
        payload.birth_year = fa ? shamsiToGregorianYear(birth) : birth;
      }
      const saved = await updateProfile(payload);
      // Keep UI year in the calendar of current language
      if (birth != null) {
        setForm({ ...saved, birth_year: birth });
      } else {
        setForm(saved);
      }
      if (saved.history_flags) {
        const next = emptyFlags();
        for (const k of HISTORY_FLAG_KEYS) {
          next[k] = !!(saved.history_flags as any)[k];
        }
        setFlags(next);
      }
      setMsg(t("profile.saved"));
      try {
        localStorage.setItem("dentiq_profile_complete", "1");
        // Pass full saved profile so sidebar updates immediately (no stale fetch race)
        // Keep the year the user typed (Shamsi stays Shamsi for sidebar display)
        const displayBirth = birth != null ? birth : saved.birth_year ?? null;
        const mergedFlags: Record<string, boolean> = noneHx
          ? {}
          : { ...(saved.history_flags || {}), ...flags };
        if (!noneHx) {
          mergedFlags.diabetes = !!(flags.diabetes || saved.diabetes);
          mergedFlags.pregnancy = !!(flags.pregnancy || saved.pregnancy);
          mergedFlags.smoker = !!(flags.smoker || saved.smoker);
        }
        const forSidebar: PatientProfile = {
          ...saved,
          birth_year: displayBirth,
          diabetes: noneHx ? false : !!mergedFlags.diabetes,
          pregnancy: noneHx ? false : !!mergedFlags.pregnancy,
          smoker: noneHx ? false : !!mergedFlags.smoker,
          history_flags: mergedFlags,
        };
        try {
          localStorage.setItem(
            "dentiq_profile_display",
            JSON.stringify({
              birth_year: displayBirth,
              gender: forSidebar.gender,
              history_flags: mergedFlags,
              allergies_note: forSidebar.allergies_note,
              meds_note: forSidebar.meds_note,
            })
          );
        } catch {
          /* */
        }
        window.dispatchEvent(
          new CustomEvent("dentiq-profile-saved", { detail: forSidebar })
        );
        onSaved?.(forSidebar);
      } catch { /* */ }
    } catch (e) {
      setErr(e instanceof ApiError ? e.detail : t("profile.save_error"));
    } finally {
      setBusy(false);
    }
  }

  const genderOptions = fa
    ? [
        { v: "", l: "—" },
        { v: "female", l: "زن" },
        { v: "male", l: "مرد" },
        { v: "other", l: "سایر" },
        { v: "unspecified", l: "ترجیح می‌دهم نگویم" },
      ]
    : [
        { v: "", l: "—" },
        { v: "female", l: "Female" },
        { v: "male", l: "Male" },
        { v: "other", l: "Other" },
        { v: "unspecified", l: "Prefer not to say" },
      ];

  return (
    <div className="space-y-4">
      <p className="text-xs text-mist">
        {fa
          ? "این اطلاعات به دندان‌پزشک کمک می‌کند ایمنی درمان را بهتر بسنجد."
          : "This helps a dentist assess treatment safety."}
      </p>

      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-xs text-mist">
          {fa ? "سال تولد (هجری شمسی)" : "Birth year (Gregorian)"}
          <input
            type="number"
            min={fa ? 1300 : 1920}
            max={fa ? currentShamsiYear() : currentGregorianYear()}
            placeholder={fa ? `مثلاً ${currentShamsiYear() - 30}` : `e.g. ${currentGregorianYear() - 30}`}
            className="mt-1 w-full rounded-xl border border-line bg-ink px-3 py-2 text-sm text-snow"
            value={form.birth_year ?? ""}
            onChange={(e) => {
              const v = e.target.value ? Number(e.target.value) : null;
              setForm({ ...form, birth_year: v });
              setErr(null);
            }}
          />
          {/*<span className="mt-1 block text-[10px] text-accent-dim">*/}
          {/*  {fa*/}
          {/*    ? `فقط تقویم شمسی — بین ۱۳۰۰ تا ${currentShamsiYear()}`*/}
          {/*    : `Gregorian only — ${1920} to ${currentGregorianYear()}`}*/}
          {/*</span>*/}
          {age != null && (
            <span className="mt-0.5 block text-[11px] text-accent-dim">
              {fa ? `سن تقریبی: ${age} سال` : `Approx. age: ${age}`}
            </span>
          )}
        </label>

        <label className="text-xs text-mist">
          {t("profile.gender")}
          <select
            className="mt-1 w-full rounded-xl border border-line bg-ink px-3 py-2 text-sm text-snow"
            value={form.gender || ""}
            onChange={(e) => setForm({ ...form, gender: e.target.value || null })}
          >
            {genderOptions.map((o) => (
              <option key={o.v || "empty"} value={o.v}>
                {o.l}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div>
        <p className="mb-2 text-xs font-medium text-mist">
          {fa ? "سوابق پزشکی مرتبط با دندان‌پزشکی" : "Medical history relevant to dental care"}
        </p>
        <p className="mb-3 text-[11px] text-accent-dim">
          {fa
            ? "مواردی که معمولاً روی بی‌حسی، جراحی، خونریزی یا عفونت اثر می‌گذارند."
            : "Conditions that often affect anesthesia, surgery, bleeding, or infection risk."}
        </p>
        <div className="grid gap-2 sm:grid-cols-2">
          {HISTORY_FLAG_KEYS.map((k) => (
            <label
              key={k}
              className={`flex items-start gap-2 rounded-xl border border-line/60 bg-ink/40 px-3 py-2 text-xs text-mist ${
                noneHx ? "opacity-40" : ""
              }`}
            >
              <input
                type="checkbox"
                className="mt-0.5"
                disabled={noneHx}
                checked={!!flags[k]}
                onChange={(e) => toggleFlag(k, e.target.checked)}
              />
              <span>{fa ? LABELS[k].fa : LABELS[k].en}</span>
            </label>
          ))}
          {/* None — always LAST */}
          <label className="flex items-start gap-2 rounded-xl border border-violet-400/30 bg-violet-950/20 px-3 py-2 text-xs text-mist sm:col-span-2">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={noneHx}
              onChange={(e) => toggleNone(e.target.checked)}
            />
            <span className="font-medium">
              {fa ? "هیچکدام از موارد بالا" : "None of the above"}
            </span>
          </label>
        </div>
      </div>

      <label className="block text-xs text-mist">
        {fa ? "حساسیت‌ها (دارویی یا دیگر)" : "Allergies (drug or other)"}
        <input
          className="mt-1 w-full rounded-xl border border-line bg-ink px-3 py-2 text-sm text-snow"
          placeholder={fa ? "مثلاً پنی‌سیلین، لاتکس…" : "e.g. penicillin, latex…"}
          value={form.allergies_note || ""}
          onChange={(e) => setForm({ ...form, allergies_note: e.target.value })}
        />
      </label>
      <label className="block text-xs text-mist">
        {fa ? "داروهای مهم (نام دارو)" : "Key medications (names)"}
        <input
          className="mt-1 w-full rounded-xl border border-line bg-ink px-3 py-2 text-sm text-snow"
          placeholder={
            fa
              ? "مثلاً وارفارین، آسپرین، متفورمین…"
              : "e.g. warfarin, aspirin, metformin…"
          }
          value={form.meds_note || ""}
          onChange={(e) => setForm({ ...form, meds_note: e.target.value })}
        />
      </label>

      <button
        type="button"
        disabled={busy}
        onClick={save}
        className="rounded-full bg-snow px-5 py-2 text-xs font-medium text-void disabled:opacity-50"
      >
        {busy ? t("profile.saving") : t("profile.save")}
      </button>
      {msg && <p className="text-xs text-urgency-routine">{msg}</p>}
      {err && <p className="text-xs text-urgency-emergency">{err}</p>}
    </div>
  );
}

"use client";

import { useEffect, useMemo, useState } from "react";
import { useI18n } from "@/lib/i18n";
import { ApiError, Clinic, createReferral, fetchClinics } from "@/lib/api";

type Props = {
  caseId?: string | null;
  urgent?: boolean;
  /** Optional triage summary for WhatsApp body */
  condition?: string | null;
  urgencyLabel?: string | null;
  recommendedAction?: string | null;
  shareLink?: string | null;
};

const CITIES = ["Tehran", "Isfahan"] as const;
type City = (typeof CITIES)[number];

function toFaDigits(s: string): string {
  const map: Record<string, string> = {
    "0": "۰", "1": "۱", "2": "۲", "3": "۳", "4": "۴",
    "5": "۵", "6": "۶", "7": "۷", "8": "۸", "9": "۹",
  };
  // Also normalize already-Persian digits stay as-is
  return s.replace(/[0-9]/g, (d) => map[d] || d);
}

/**
 * Format any clinic contact string for FA UI:
 * - convert Latin digits → Persian digits
 * - force phone-like runs to display LTR (fix for "خط دیگر: ۰۲۱-…")
 */
function formatPhone(phone: string | undefined | null, locale: string): string {
  if (!phone) return "";
  const LRM = "\u200e";
  const LRI = "\u2066"; // left-to-right isolate
  const PDI = "\u2069"; // pop directional isolate
  let s = String(phone).replace(/[\u200e\u2066\u2069]/g, "").trim();

  if (locale === "fa") {
    s = toFaDigits(s);
    // Wrap sequences of Persian/Latin digits, spaces, +, -, () for stable LTR order
    s = s.replace(
      /([+0-9\u0660-\u0669\u06F0-\u06F9][0-9\u0660-\u0669\u06F0-\u06F9\s\-\(\)]{2,})/g,
      (m) => LRI + m.trim() + PDI
    );
    // If whole string is mostly a number, prefix LRM
    if (/^[0-9\u0660-\u0669\u06F0-\u06F9+\s\-\(\)]+$/.test(s.replace(/[\u2066\u2069]/g, ""))) {
      s = LRM + s;
    }
  } else {
    s = LRM + s;
  }
  return s;
}


function normalizeHoursFa(hours: string): string {
  let s = String(hours || "").trim();
  if (!s) return s;
  s = s.replace(/خط دیگر\s*:/g, "خطوط دیگر:");
  s = s.replace(/خط دیگر/g, "خطوط دیگر");
  // If string is only digits/separators without label, prefix
  const bare = s.replace(/[\u200e\u2066\u2069]/g, "").trim();
  if (/^[0-9\u0660-\u0669\u06F0-\u06F9+\s\-(),،]+$/.test(bare)) {
    s = "خطوط دیگر: " + bare;
  }
  return s;
}



/** Digits-only international number for wa.me (Iran default +98). */
function toWhatsAppNumber(phone: string | undefined | null): string | null {
  if (!phone) return null;
  let d = String(phone).replace(/[^\d+]/g, "");
  // keep leading + then digits only
  d = d.replace(/\+/g, "");
  d = d.replace(/\D/g, "");
  if (!d) return null;
  // 09xxxxxxxxx → 98 9...
  if (d.startsWith("0") && d.length >= 10) {
    d = "98" + d.slice(1);
  }
  // 21... Tehran landline without country → 9821...
  if (!d.startsWith("98") && d.length >= 8 && d.length <= 11) {
    d = "98" + d;
  }
  if (d.length < 10) return null;
  return d;
}

function buildReferralWhatsAppText(opts: {
  fa: boolean;
  clinicName: string;
  caseId?: string | null;
  condition?: string | null;
  urgencyLabel?: string | null;
  recommendedAction?: string | null;
  note?: string;
  shareLink?: string | null;
}): string {
  const { fa, clinicName, caseId, condition, urgencyLabel, recommendedAction, note, shareLink } = opts;
  if (fa) {
    const lines = [
      "درخواست ارجاع از اپلیکیشن دنتیک",
      `کلینیک: ${clinicName}`,
    ];
    if (caseId) lines.push(`شناسه پرونده: ${caseId}`);
    if (urgencyLabel) lines.push(`فوریت: ${urgencyLabel}`);
    if (condition) lines.push(`شرایط محتمل: ${condition}`);
    if (recommendedAction) lines.push(`اقدام پیشنهادی: ${recommendedAction}`);
    if (note && note.trim()) lines.push(`یادداشت بیمار: ${note.trim()}`);
    if (shareLink) lines.push(`لینک امن خلاصه برای دندان‌پزشک: ${shareLink}`);
    lines.push("این پیام توسط بیمار از مسیر ارجاع اپ ارسال شده است.");
    return lines.join("\n");
  }
  const lines = [
    "Referral request from Dentiq app",
    `Clinic: ${clinicName}`,
  ];
  if (caseId) lines.push(`Case ID: ${caseId}`);
  if (urgencyLabel) lines.push(`Urgency: ${urgencyLabel}`);
  if (condition) lines.push(`Probable condition: ${condition}`);
  if (recommendedAction) lines.push(`Recommended action: ${recommendedAction}`);
  if (note && note.trim()) lines.push(`Patient note: ${note.trim()}`);
  if (shareLink) lines.push(`Secure clinician summary: ${shareLink}`);
  lines.push("Sent by the patient via in-app clinic referral.");
  return lines.join("\n");
}


export function ClinicReferral({ caseId, urgent, condition, urgencyLabel, recommendedAction, shareLink }: Props) {
  const { t, locale } = useI18n();
  const [allClinics, setAllClinics] = useState<Clinic[]>([]);
  const [loading, setLoading] = useState(true);
  const [city, setCity] = useState<City | "">("");
  const [selected, setSelected] = useState<string>("");
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  useEffect(() => {
    fetchClinics()
      .then((list) => setAllClinics(list))
      .catch(() => setErr(t("referral.load_error")))
      .finally(() => setLoading(false));
  }, [t]);

  const clinics = useMemo(() => {
    if (!city) return [];
    let list = allClinics.filter(
      (c) => (c.city || "").toLowerCase() === city.toLowerCase()
    );
    if (urgent) {
      list = [...list].sort(
        (a, b) => Number(b.accepts_urgent) - Number(a.accepts_urgent)
      );
    }
    return list;
  }, [allClinics, city, urgent]);

  useEffect(() => {
    if (clinics[0]) setSelected(clinics[0].id);
    else setSelected("");
  }, [clinics]);

function clinicName(c: Clinic) {
    if (locale === "ar" && c.name_ar) return c.name_ar;
    if (locale === "fa" && c.name_fa) return c.name_fa;
    return c.name_en;
  }


  function formatHours(hours: string | undefined | null): string {
    if (!hours) return "";
    if (locale !== "fa") return hours;
    let s = hours;
    const pairs: [string, string][] = [
      ["Sun–Thu", "یکشنبه تا پنج‌شنبه"],
      ["Sun-Thu", "یکشنبه تا پنج‌شنبه"],
      ["Sat–Thu", "شنبه تا پنج‌شنبه"],
      ["Sat-Thu", "شنبه تا پنج‌شنبه"],
      ["Mon–Fri", "دوشنبه تا جمعه"],
      ["Mon-Fri", "دوشنبه تا جمعه"],
      ["Sat–Wed", "شنبه تا چهارشنبه"],
      ["Sun", "یکشنبه"],
      ["Mon", "دوشنبه"],
      ["Tue", "سه‌شنبه"],
      ["Wed", "چهارشنبه"],
      ["Thu", "پنج‌شنبه"],
      ["Fri", "جمعه"],
      ["Sat", "شنبه"],
    ];
    for (const [enw, faw] of pairs) s = s.split(enw).join(faw);
    return s;
  }

  function mapsLink(c: Clinic): string {
    if (c.maps_url) return c.maps_url;
    const q = encodeURIComponent(
      c.maps_query || `${c.name_en} ${c.area} ${c.city}`
    );
    return `https://www.google.com/maps/search/?api=1&query=${q}`;
  }

  async function submit() {
    if (!selected) return;
    const clinic = allClinics.find((c) => c.id === selected);
    if (!clinic) {
      setErr(locale === "fa" ? "کلینیک انتخاب نشده است." : "No clinic selected.");
      return;
    }
    setSending(true);
    setErr(null);
    setMsg(null);
    try {
      // Log referral on backend when available
      try {
        await createReferral({
          clinic_id: selected,
          case_id: caseId || null,
          patient_note: note || undefined,
          preferred_contact: "whatsapp",
        });
      } catch {
        // still open WhatsApp even if logging fails
      }

      const waRaw = clinic.whatsapp || clinic.phone;
      const waNum = toWhatsAppNumber(waRaw);
      if (!waNum) {
        setErr(
          locale === "fa"
            ? "شماره واتساپ/تلفن معتبر برای این کلینیک ثبت نشده است."
            : "No valid WhatsApp/phone number for this clinic."
        );
        return;
      }

      let link = shareLink || null;
      // Prefer secure share link if case exists and parent did not pass one
      if (!link && caseId) {
        try {
          const { createShareLink } = await import("@/lib/api");
          const res = await createShareLink(caseId);
          const path = res.url_path?.startsWith("/") ? res.url_path : `/share/${res.token}`;
          link = `${window.location.origin}${path}`;
        } catch {
          /* optional */
        }
      }

      const clinicName =
        locale === "fa" && clinic.name_fa ? clinic.name_fa : clinic.name_en;
      const text = buildReferralWhatsAppText({
        fa: locale === "fa",
        clinicName,
        caseId,
        condition,
        urgencyLabel,
        recommendedAction,
        note,
        shareLink: link,
      });
      const url = `https://wa.me/${waNum}?text=${encodeURIComponent(text)}`;
      window.open(url, "_blank", "noopener,noreferrer");
      setMsg(
        locale === "fa"
          ? "واتساپ باز شد — پیام ارجاع برای کلینیک آماده است. ارسال را تأیید کنید."
          : "WhatsApp opened — confirm send to complete the clinic referral."
      );
    } catch (e) {
      setErr(e instanceof ApiError ? e.detail : t("referral.failed"));
    } finally {
      setSending(false);
    }
  }

  const cityLabel = (c: City) => {
    if (locale === "fa") {
      if (c === "Tehran") return "تهران";
      if (c === "Isfahan") return "اصفهان";
    }
    return c;
  };

  return (
    <div className="mt-6 rounded-xl border border-line bg-ink/40 p-4 print:hidden">
      <h3 className="text-sm font-medium text-snow">{t("referral.title")}</h3>
      <p className="mt-1 text-xs text-mist">{t("referral.subtitle")}</p>

      {loading ? (
        <p className="mt-3 text-xs text-accent-dim">{t("referral.loading")}</p>
      ) : (
        <div className="mt-3 space-y-3">
          {/* City first */}
          <div>
            <label className="mb-1 block text-2xs uppercase tracking-wider text-mist">
              {locale === "fa"
                ? "ساکن کدام شهر هستید؟"
                : locale === "ar"
                  ? "في أي مدينة تقيم؟"
                  : "Where do you live?"}
            </label>
            <div className="flex flex-wrap gap-2">
              {CITIES.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setCity(c)}
                  className={`rounded-full border px-4 py-1.5 text-sm transition ${
                    city === c
                      ? "border-snow bg-snow text-ink"
                      : "border-line text-mist hover:border-snow/40 hover:text-snow"
                  }`}
                >
                  {cityLabel(c)}
                </button>
              ))}
            </div>
          </div>

          {!city ? (
            <p className="text-xs text-accent-dim">
              {locale === "fa"
                ? "ابتدا شهر را انتخاب کنید تا کلینیک‌های همان شهر نمایش داده شوند."
                : locale === "ar"
                  ? "اختر المدينة أولاً لعرض العيادات المحلية."
                  : "Select a city first to see local clinics."}
            </p>
          ) : clinics.length === 0 ? (
            <p className="text-xs text-mist">
              {locale === "fa"
                ? "کلینیکی برای این شهر ثبت نشده است."
                : "No clinics listed for this city yet."}
            </p>
          ) : (
            <>
              <select
                value={selected}
                onChange={(e) => setSelected(e.target.value)}
                className="w-full rounded-xl border border-line bg-ink px-3 py-2 text-sm text-snow outline-none"
              >
                {clinics.map((c) => (
                  <option key={c.id} value={c.id}>
                    {clinicName(c)} — {c.area}
                    {c.accepts_urgent ? " ★" : ""}
                  </option>
                ))}
              </select>

              {selected &&
                (() => {
                  const c = clinics.find((x) => x.id === selected);
                  if (!c) return null;
                  return (
                    <div className="rounded-lg border border-line/60 bg-ink/60 p-3 text-xs text-mist space-y-1">
                      <p className="text-snow">
                        {locale === "fa" && c.address_fa
                          ? c.address_fa
                          : c.address_en}
                      </p>
                      <p>
                        {locale === "fa" ? "تلفن" : "Phone"}:{" "}
                        <bdi dir="ltr" className="inline-block tabular-nums tracking-wide" style={{ direction: "ltr", unicodeBidi: "isolate" }}>{formatPhone(c.phone, locale)}</bdi>
                      </p>
                      {c.whatsapp && <p>WhatsApp: {c.whatsapp && (
                          <span dir="ltr" className="inline-block tabular-nums" style={{ unicodeBidi: "isolate" }}>{formatPhone(c.whatsapp, locale)}</span>
                        )}</p>}
                      {(() => {
                        const rawFa = locale === "fa" ? normalizeHoursFa(String((c as any).hours_fa || "")) : "";
                        const rawEn = String(c.hours_en || "");
                        // Secondary phone lines: same row model as "تلفن"
                        const faMatch = rawFa.match(/^(خطوط دیگر)\s*:\s*(.+)$/);
                        const enMatch = rawEn.match(/^(Other lines|Also)\s*:\s*(.+)$/i);
                        if (locale === "fa" && faMatch) {
                          return (
                            <p>
                              {faMatch[1]}:{" "}
                              <bdi
                                dir="ltr"
                                className="inline-block tabular-nums tracking-wide"
                                style={{ direction: "ltr", unicodeBidi: "isolate" }}
                              >
                                {formatPhone(faMatch[2].trim(), locale)}
                              </bdi>
                            </p>
                          );
                        }
                        if (locale !== "fa" && enMatch) {
                          return (
                            <p>
                              Other lines:{" "}
                              <bdi
                                dir="ltr"
                                className="inline-block tabular-nums tracking-wide"
                                style={{ direction: "ltr", unicodeBidi: "isolate" }}
                              >
                                {formatPhone(enMatch[2].trim(), locale)}
                              </bdi>
                            </p>
                          );
                        }
                        // Non-phone hours text (e.g. هماهنگی تلفنی)
                        const text =
                          locale === "fa" && rawFa
                            ? rawFa
                            : formatHours(rawEn);
                        if (!text) return null;
                        return <p>{text}</p>;
                      })()}
                      <a
                        href={mapsLink(c)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex mt-2 text-accent hover:underline"
                      >
                        {locale === "fa"
                          ? "باز کردن در Google Maps"
                          : locale === "ar"
                            ? "فتح في خرائط Google"
                            : "Open in Google Maps"}
                      </a>
                    </div>
                  );
                })()}

              <textarea
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder={
                  locale === "fa"
                    ? "یادداشت برای کلینیک (اختیاری)"
                    : "Note for the clinic (optional)"
                }
                rows={2}
                className="w-full rounded-xl border border-line bg-ink px-3 py-2 text-sm text-snow outline-none"
              />

              <button
                type="button"
                disabled={!selected || sending}
                onClick={submit}
                className="w-full rounded-xl bg-snow px-4 py-2 text-sm font-medium text-ink disabled:opacity-40"
              >
                {sending
                  ? "..."
                  : locale === "fa"
                    ? "ارسال ارجاع در واتساپ"
                    : "Send referral on WhatsApp"}
              </button>
            </>
          )}

          {msg && <p className="text-xs text-emerald-400">{msg}</p>}
          {err && <p className="text-xs text-red-400">{err}</p>}
        </div>
      )}
    </div>
  );
}

"use client";

import { useI18n } from "@/lib/i18n";

const COLORS: Record<string, string> = {
  routine: "bg-urgency-routine",
  soon: "bg-urgency-soon",
  urgent_24h: "bg-urgency-urgent",
  emergency: "bg-urgency-emergency",
};

const FA_LABEL: Record<string, string> = {
  routine: "معمولی",
  soon: "به‌زودی",
  urgent_24h: "فوری — ظرف ۲۴ ساعت",
  emergency: "اورژانس",
};

const EN_LABEL: Record<string, string> = {
  routine: "Routine",
  soon: "Soon",
  urgent_24h: "Urgent — within 24h",
  emergency: "Emergency",
};

type Props = {
  level?: string;
  /** @deprecated use level */
  urgency?: string;
  /** Force language on public share pages (no patient session locale). */
  forceLocale?: "fa" | "en";
};

export function UrgencyBadge({ level, urgency, forceLocale }: Props) {
  const { t, locale } = useI18n();
  const key = level || urgency || "soon";
  const color = COLORS[key] || COLORS.soon;
  const loc = forceLocale || locale;

  let label = "";
  if (!forceLocale) {
    try {
      const tr = t(`result.urgency.${key}`);
      if (tr && !tr.includes("result.urgency") && tr !== `result.urgency.${key}`) {
        label = tr;
      }
    } catch {
      /* */
    }
  }
  if (!label) {
    label = (loc === "fa" ? FA_LABEL : EN_LABEL)[key] || key;
  }

  return (
    <span className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3 py-1 text-xs font-medium text-snow">
      <span className={`h-1.5 w-1.5 rounded-full ${color}`} aria-hidden />
      {label}
    </span>
  );
}

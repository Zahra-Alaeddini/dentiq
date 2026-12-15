"use client";

import { useI18n } from "@/lib/i18n";

type Props = {
  hasConsent: boolean;
  hasCase: boolean;
  hasProfile: boolean;
};

/** Always visible — not dismissed after first visit. */
export function OnboardingChecklist({ hasConsent, hasCase, hasProfile }: Props) {
  const { t, locale } = useI18n();
  const fa = locale === "fa";

  const items = [
    { ok: hasConsent, label: fa ? "پذیرش رضایت‌نامه" : t("onboarding.consent") },
    { ok: hasProfile, label: fa ? "پروفایل سلامت" : t("onboarding.profile") },
    { ok: hasCase, label: fa ? "اولین ارزیابی" : t("onboarding.case") },
  ];

  return (
    <div className="mb-6 rounded-2xl border border-line bg-surface/50 p-4 print:hidden">
      <h3 className="text-sm font-medium text-snow">
        {fa ? "وضعیت آماده‌سازی" : t("onboarding.title") || "Setup status"}
      </h3>
      <ul className="mt-3 space-y-2">
        {items.map((item) => (
          <li key={item.label} className="flex items-center gap-2 text-xs text-mist">
            <span
              className={`flex h-4 w-4 items-center justify-center rounded-full text-[10px] ${
                item.ok
                  ? "bg-emerald-500/20 text-emerald-400"
                  : "border border-line text-accent-dim"
              }`}
            >
              {item.ok ? "✓" : ""}
            </span>
            {item.label}
          </li>
        ))}
      </ul>
    </div>
  );
}

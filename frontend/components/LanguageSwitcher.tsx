"use client";

import { Locale, useI18n } from "@/lib/i18n";

const OPTIONS: { code: Locale; label: string }[] = [
  { code: "en", label: "EN" },
  { code: "fa", label: "FA" },
];

export function LanguageSwitcher() {
  const { locale, setLocale } = useI18n();

  return (
    <div className="inline-flex items-center gap-0.5 rounded-full border border-line bg-surface/80 p-0.5 backdrop-blur">
      {OPTIONS.map((opt) => (
        <button
          key={opt.code}
          type="button"
          onClick={() => setLocale(opt.code)}
          className={`rounded-full px-2.5 py-1 text-2xs font-medium tracking-wide transition ${
            locale === opt.code ? "bg-snow text-void" : "text-mist hover:text-snow"
          }`}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}

"use client";

import { useI18n } from "@/lib/i18n";

/** Logo mark + localized product name */
export function BrandMark({ className = "" }: { className?: string }) {
  const { locale } = useI18n();
  const fa = locale === "fa";
  return (
    <div className={`flex items-center gap-2.5 ${className}`}>
      <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-violet-400 to-fuchsia-500 shadow-[0_0_20px_rgba(168,85,247,0.45)]">
        <span className="text-xs font-bold text-white">{fa ? "د" : "Dq"}</span>
      </div>
      <div className="leading-tight">
        <span className="text-base font-semibold tracking-tight text-snow">
          {fa ? "دنتیک" : "Dentiq"}
        </span>
        <span className="mt-0.5 block text-[10px] text-mist">
          {fa ? "دستیار هوش مصنوعی دندان‌پزشکی" : "AI dental assistant"}
        </span>
      </div>
    </div>
  );
}

"use client";

import { useI18n } from "@/lib/i18n";

export function EmergencyStrip() {
  const { t } = useI18n();
  return (
    <div className="print:hidden border-b border-urgency-emergency/30 bg-urgency-emergency/10 px-4 py-2 text-center text-xs text-urgency-emergency">
      {t("emergency.strip")}{" "}
      <a href="tel:999" className="font-semibold underline">
        999
      </a>
    </div>
  );
}

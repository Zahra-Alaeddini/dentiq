"use client";

import { useState } from "react";
import { useI18n } from "@/lib/i18n";
import { ApiError, submitFollowUp } from "@/lib/api";

type Props = { caseId: string };

export function FollowUpCard({ caseId }: Props) {
  const { t } = useI18n();
  const [done, setDone] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function send(status: "better" | "same" | "worse") {
    setBusy(true);
    setErr(null);
    try {
      await submitFollowUp(caseId, status);
      setDone(true);
      try {
        localStorage.setItem(`followup_done_${caseId}`, status);
      } catch { /* */ }
    } catch (e) {
      setErr(e instanceof ApiError ? e.detail : t("followup.failed"));
    } finally {
      setBusy(false);
    }
  }

  if (done || (typeof window !== "undefined" && localStorage.getItem(`followup_done_${caseId}`))) {
    return (
      <p className="mt-4 text-xs text-mist print:hidden">{t("followup.thanks")}</p>
    );
  }

  return (
    <div className="mt-4 rounded-xl border border-line bg-ink/30 p-4 print:hidden">
      <h3 className="text-sm font-medium text-snow">{t("followup.title")}</h3>
      <p className="mt-1 text-xs text-mist">{t("followup.subtitle")}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {(["better", "same", "worse"] as const).map((s) => (
          <button
            key={s}
            type="button"
            disabled={busy}
            onClick={() => send(s)}
            className="rounded-full border border-line px-4 py-2 text-xs text-mist transition hover:text-snow disabled:opacity-50"
          >
            {t(`followup.${s}`)}
          </button>
        ))}
      </div>
      {err && <p className="mt-2 text-xs text-urgency-emergency">{err}</p>}
    </div>
  );
}

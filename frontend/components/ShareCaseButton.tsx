"use client";

import { useState } from "react";
import { useI18n } from "@/lib/i18n";
import { ApiError, createShareLink } from "@/lib/api";

type Props = { caseId: string };

export function ShareCaseButton({ caseId }: Props) {
  const { t, locale } = useI18n();
  const fa = locale === "fa";
  const [done, setDone] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function create() {
    setBusy(true);
    setErr(null);
    setDone(false);
    try {
      let images: string[] = [];
      try {
        const raw = sessionStorage.getItem(`dentiq_case_photos_${caseId}`);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed)) {
            images = parsed.filter((x) => typeof x === "string").slice(0, 4);
          }
        }
      } catch {
        /* ignore */
      }

      const res = await createShareLink(caseId, images);
      const path = res.url_path?.startsWith("/") ? res.url_path : `/share/${res.token}`;
      const full = `${window.location.origin}${path}`;
      try {
        await navigator.clipboard.writeText(full);
      } catch {
        /* ignore */
      }
      setDone(true);
      window.open(full, "_blank", "noopener,noreferrer");
    } catch (e) {
      setErr(e instanceof ApiError ? e.detail : t("share.failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="inline-flex flex-col print:hidden">
      <button
        type="button"
        disabled={busy}
        onClick={create}
        className="rounded-full border border-line px-4 py-2 text-xs text-mist transition hover:text-snow disabled:opacity-50"
      >
        {busy
          ? fa
            ? "در حال ساخت…"
            : "Creating…"
          : fa
            ? "لینک امن برای دندان‌پزشک"
            : "Secure link for dentist"}
      </button>
      {done && (
        <p className="mt-1 max-w-[200px] text-[10px] leading-snug text-mist">
          {fa ? "لینک کپی شد و در تب جدید باز شد." : "Link copied and opened in a new tab."}
        </p>
      )}
      {err && <p className="mt-1 text-[10px] text-urgency-emergency">{err}</p>}
    </div>
  );
}

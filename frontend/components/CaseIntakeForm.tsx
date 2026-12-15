"use client";

import { useState } from "react";
import { useI18n } from "@/lib/i18n";

export function CaseIntakeForm({
  onSubmit,
  submitting,
}: {
  onSubmit: (text: string) => void;
  submitting: boolean;
}) {
  const { t } = useI18n();
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!text.trim()) {
      setError(t("errors.empty_input"));
      return;
    }
    setError(null);
    onSubmit(text.trim());
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      <div>
        <h2 className="text-lg font-medium tracking-tight text-snow">
          {t("intake.title")}
        </h2>
        <p className="mt-1 text-sm text-mist">{t("tagline")}</p>
      </div>

      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={t("intake.placeholder")}
        rows={6}
        className="w-full resize-none rounded-xl border border-line bg-surface px-4 py-3.5 text-sm leading-relaxed text-snow outline-none transition placeholder:text-accent-dim focus:border-line-strong"
      />
      {error && <p className="text-xs text-urgency-emergency">{error}</p>}

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled
          className="cursor-not-allowed rounded-full border border-line px-4 py-2 text-xs text-accent-dim"
        >
          {t("intake.attach_photo")}
        </button>
        <button
          type="button"
          disabled
          className="cursor-not-allowed rounded-full border border-line px-4 py-2 text-xs text-accent-dim"
        >
          {t("intake.attach_audio")}
        </button>
      </div>

      <button
        type="submit"
        disabled={submitting}
        className="w-full rounded-full bg-snow py-3.5 text-sm font-medium text-void transition hover:bg-white disabled:opacity-50"
      >
        {submitting ? t("intake.submitting") : t("intake.submit")}
      </button>
    </form>
  );
}

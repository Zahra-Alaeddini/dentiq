"use client";

import { useState } from "react";
import { useI18n } from "@/lib/i18n";
import type { StructuredIntake } from "@/lib/api";
import { VoiceInput } from "@/components/VoiceInput";
import { PhotoProtocol, PhotoSlot } from "@/components/PhotoProtocol";

const REGIONS = [
  "upper-right",
  "upper-left",
  "lower-right",
  "lower-left",
  "front",
  "gums",
  "jaw",
  "multiple",
];

const TRIGGERS = ["cold", "hot", "sweet", "chewing", "spontaneous", "pressure"];

type Props = {
  onSubmit: (text: string, structured: StructuredIntake, photoDataUrl?: string | null, photos?: string[]) => void;
  submitting: boolean;
};

export function GuidedIntake({ onSubmit, submitting }: Props) {
  const { t, locale } = useI18n();
  const fa = locale === "fa";

  function toFaDigits(n: number | string): string {
    const s = String(n);
    if (!fa) return s;
    const map = ["۰", "۱", "۲", "۳", "۴", "۵", "۶", "۷", "۸", "۹"];
    return s.replace(/[0-9]/g, (d) => map[Number(d)]!);
  }

  const [step, setStep] = useState(0);
  const [region, setRegion] = useState("");
  const [severity, setSeverity] = useState(5);
  const [duration, setDuration] = useState(2);
  const [swelling, setSwelling] = useState(false);
  const [fever, setFever] = useState(false);
  const [bleeding, setBleeding] = useState(false);
  const [trauma, setTrauma] = useState(false);
  const [triggers, setTriggers] = useState<string[]>([]);
  const [notes, setNotes] = useState("");
  const [photos, setPhotos] = useState<Partial<Record<PhotoSlot, string>>>({});
  const [error, setError] = useState<string | null>(null);

  function toggleTrigger(tr: string) {
    setTriggers((prev) =>
      prev.includes(tr) ? prev.filter((x) => x !== tr) : [...prev, tr]
    );
  }

  function buildStructured(): StructuredIntake {
    return {
      pain_region: region || null,
      severity,
      duration_days: duration,
      swelling,
      fever,
      bleeding,
      trauma,
      triggers,
    };
  }

  function handleAnalyze() {
    const structured = buildStructured();
    if (!notes.trim() && !region) {
      setError(t("errors.empty_input"));
      return;
    }
    setError(null);
    const list = Object.values(photos).filter(Boolean) as string[];
    onSubmit(notes.trim(), structured, list[0] || null, list);
  }

  const steps = [
    // Step 0: region + severity
    <div key="s0" className="space-y-5">
      <div>
        <p className="mb-2 text-2xs font-medium uppercase tracking-wider text-mist">
          {t("intake.region_label")}
        </p>
        <div className="flex flex-wrap gap-2">
          {REGIONS.map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => setRegion(r)}
              className={`rounded-full border px-3 py-1.5 text-xs transition ${
                region === r
                  ? "border-snow bg-snow text-void"
                  : "border-line text-mist hover:border-line-strong hover:text-snow"
              }`}
            >
              {t(`intake.regions.${r}`)}
            </button>
          ))}
        </div>
      </div>
      <div>
        <p className="mb-2 text-2xs font-medium uppercase tracking-wider text-mist">
          {t("intake.severity_label")}:{" "}
            <span dir="ltr" className="inline-flex items-center gap-1 tabular-nums">
              {/* severity on the left, total on the right */}
              <span>{fa ? toFaDigits(severity) : severity}</span>
              <span>/</span>
              <span>{fa ? toFaDigits(10) : 10}</span>
            </span>
        </p>
        <input
          type="range"
          min={0}
          max={10}
          value={severity}
          onChange={(e) => setSeverity(Number(e.target.value))}
          className="w-full accent-white"
        />
      </div>
      <div>
        <p className="mb-2 text-2xs font-medium uppercase tracking-wider text-mist">
          {t("intake.duration_label")}:{" "}
            {fa
              ? `${toFaDigits(duration)} روز`
              : `${duration}d`}
        </p>
        <input
          type="range"
          min={0}
          max={30}
          value={duration}
          onChange={(e) => setDuration(Number(e.target.value))}
          className="w-full accent-white"
        />
      </div>
    </div>,
    // Step 1: signs + triggers
    <div key="s1" className="space-y-5">
      <div className="grid grid-cols-2 gap-2">
        {[
          ["swelling", swelling, setSwelling],
          ["fever", fever, setFever],
          ["bleeding", bleeding, setBleeding],
          ["trauma", trauma, setTrauma],
        ].map(([key, val, setVal]) => (
          <button
            key={String(key)}
            type="button"
            onClick={() => (setVal as (v: boolean) => void)(!(val as boolean))}
            className={`rounded-xl border px-3 py-3 text-xs transition ${fa ? "text-right" : "text-left"} ${
              val
                ? "border-snow/40 bg-snow/10 text-snow"
                : "border-line text-mist hover:border-line-strong"
            }`}
          >
            {t(`intake.signs.${key}`)}
          </button>
        ))}
      </div>
      <div>
        <p className="mb-2 text-2xs font-medium uppercase tracking-wider text-mist">
          {t("intake.triggers_label")}
        </p>
        <div className="flex flex-wrap gap-2">
          {TRIGGERS.map((tr) => (
            <button
              key={tr}
              type="button"
              onClick={() => toggleTrigger(tr)}
              className={`rounded-full border px-3 py-1.5 text-xs transition ${
                triggers.includes(tr)
                  ? "border-snow bg-snow text-void"
                  : "border-line text-mist hover:text-snow"
              }`}
            >
              {t(`intake.triggers.${tr}`)}
            </button>
          ))}
        </div>
      </div>
    </div>,
    // Step 2: notes + photo
    <div key="s2" className="space-y-5">
      <textarea
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
        placeholder={t("intake.placeholder")}
        rows={5}
        className={`w-full resize-none rounded-xl border border-line bg-ink px-4 py-3.5 text-sm leading-relaxed text-snow outline-none transition placeholder:text-accent-dim focus:border-line-strong ${fa ? "text-right" : "text-left"}`}
      />
      <VoiceInput
        onTranscript={(tx) => {
          const piece = (tx || "").trim();
          if (!piece) return;
          setNotes((prev) => {
            const base = (prev || "").trim();
            // avoid duplicating the same utterance if parent is called twice
            if (!base) return piece;
            if (base.endsWith(piece) || base.includes(piece)) return base;
            return base + " " + piece;
          });
        }}
      />
      <div className="mt-4">
        <p className="mb-2 text-xs font-medium text-snow">{t("photos.title")}</p>
        <PhotoProtocol photos={photos} onChange={setPhotos} />
      </div>
    </div>,
  ];

  return (
    <div className="space-y-6" dir={fa ? "rtl" : "ltr"}>
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-medium tracking-tight text-snow">
            {t("intake.title")}
          </h2>
          <p className="mt-1 text-xs text-mist">
            {t("intake.step")}{" "}
            <span dir="ltr" className="inline-block tabular-nums">
              {fa ? `${["۱", "۲", "۳"][step]} / ۳` : `${step + 1} / 3`}
            </span>
          </p>
        </div>
        <div className="flex gap-1">
          {[0, 1, 2].map((i) => (
            <span
              key={i}
              className={`h-1 w-6 rounded-full ${i <= step ? "bg-snow" : "bg-white/15"}`}
            />
          ))}
        </div>
      </div>

      {steps[step]}

      {error && <p className="text-xs text-urgency-emergency">{error}</p>}

      <div className="flex gap-2">
        {step > 0 && (
          <button
            type="button"
            onClick={() => setStep((s) => s - 1)}
            className="rounded-full border border-line px-5 py-3 text-sm text-mist transition hover:text-snow"
          >
            {t("intake.back")}
          </button>
        )}
        {step < 2 ? (
          <button
            type="button"
            onClick={() => setStep((s) => s + 1)}
            className="flex-1 rounded-full bg-snow py-3 text-sm font-medium text-void transition hover:bg-white"
          >
            {t("intake.next")}
          </button>
        ) : (
          <button
            type="button"
            disabled={submitting}
            onClick={handleAnalyze}
            className="flex-1 rounded-full bg-snow py-3 text-sm font-medium text-void transition hover:bg-white disabled:opacity-50"
          >
            {submitting ? t("intake.submitting") : t("intake.submit")}
          </button>
        )}
      </div>
    </div>
  );
}

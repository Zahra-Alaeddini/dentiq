"use client";

import { useI18n } from "@/lib/i18n";

export type PhotoSlot = "front" | "left" | "right" | "occlusal";

const SLOTS: PhotoSlot[] = ["front", "left", "right", "occlusal"];

type Props = {
  photos: Partial<Record<PhotoSlot, string>>;
  onChange: (photos: Partial<Record<PhotoSlot, string>>) => void;
};

export function PhotoProtocol({ photos, onChange }: Props) {
  const { t } = useI18n();

  function setSlot(slot: PhotoSlot, file: File | null) {
    if (!file) {
      const next = { ...photos };
      delete next[slot];
      onChange(next);
      return;
    }
    if (file.size > 4 * 1024 * 1024) return;
    const reader = new FileReader();
    reader.onload = () => {
      onChange({ ...photos, [slot]: String(reader.result) });
    };
    reader.readAsDataURL(file);
  }

  return (
    <div className="space-y-3">
      <p className="text-xs text-mist">{t("photos.help")}</p>
      <div className="grid grid-cols-2 gap-3">
        {SLOTS.map((slot) => (
          <label
            key={slot}
            className="flex cursor-pointer flex-col overflow-hidden rounded-xl border border-dashed border-line bg-ink/40 transition hover:border-line-strong"
          >
            <span className="border-b border-line px-2 py-1.5 text-2xs uppercase tracking-wider text-accent-dim">
              {t(`photos.${slot}`)}
            </span>
            {photos[slot] ? (
              <div className="relative">
                <img
                  src={photos[slot]}
                  alt={slot}
                  className="h-28 w-full object-cover"
                />
                <button
                  type="button"
                  className="absolute right-1 top-1 rounded bg-void/80 px-2 py-0.5 text-2xs text-snow"
                  onClick={(e) => {
                    e.preventDefault();
                    setSlot(slot, null);
                  }}
                >
                  ×
                </button>
              </div>
            ) : (
              <div className="flex h-28 flex-col items-center justify-center gap-1 px-2 text-center text-2xs text-accent-dim">
                <span>{t("photos.add")}</span>
                <span className="opacity-70">{t(`photos.hint_${slot}`)}</span>
              </div>
            )}
            <input
              type="file"
              accept="image/*"
              capture="environment"
              className="hidden"
              onChange={(e) => setSlot(slot, e.target.files?.[0] || null)}
            />
          </label>
        ))}
      </div>
    </div>
  );
}

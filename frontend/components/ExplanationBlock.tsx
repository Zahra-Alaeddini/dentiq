"use client";

function toFaDigits(v: string | number): string {
  return String(v).replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)]);
}

/** Renders structured clinical explainability with clear visual hierarchy. */
export function ExplanationBlock({
  text,
  title,
  fa = false,
}: {
  text?: string | null;
  title?: string;
  fa?: boolean;
}) {
  if (!text || !String(text).trim()) return null;
  const lines = String(text).split("\n");

  return (
    <section
      className="mt-4 rounded-2xl border border-violet-500/25 bg-gradient-to-b from-violet-950/40 to-black/40 p-4 shadow-inner print:border-gray-300 print:bg-white"
      dir="auto"
    >
      {title ? (
        <h3 className="mb-3 text-sm font-semibold tracking-wide text-violet-200 print:text-black">
          {fa ? toFaDigits(title) : title}
        </h3>
      ) : null}
      <div className="space-y-1.5 text-[13px] leading-7 text-snow/90 print:text-gray-900">
        {lines.map((line, idx) => {
          let t = line.trimEnd();
          if (fa) t = toFaDigits(t);
          if (!t) return <div key={idx} className="h-2" />;
          const isHeader =
            /^(\d+[\.\)]|[۰-۹]+[\.\)]|خلاصه|Decision|۱\.|۲\.|۳\.|۴\.|۵\.|۶\.|۷\.|1\.|2\.|3\.|4\.|5\.|6\.|7\.)/.test(
              t.trim()
            ) && !t.trim().startsWith("•");
          const isBullet = t.trim().startsWith("•");
          if (isHeader) {
            return (
              <p
                key={idx}
                className="mt-3 text-[12px] font-semibold uppercase tracking-wide text-violet-300/95 first:mt-0 print:text-black"
              >
                {t}
              </p>
            );
          }
          if (isBullet) {
            return (
              <p key={idx} className="ps-3 text-mist print:text-gray-800">
                <span className="text-violet-400">•</span>{" "}
                {t.replace(/^•\s*/, "")}
              </p>
            );
          }
          return (
            <p key={idx} className="text-mist print:text-gray-800">
              {t}
            </p>
          );
        })}
      </div>
    </section>
  );
}

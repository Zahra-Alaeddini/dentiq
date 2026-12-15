"use client";

import { useEffect, useRef, useState } from "react";
import { useI18n } from "@/lib/i18n";
import { ApiError, chatAssistant } from "@/lib/api";

type Msg = { role: "user" | "assistant"; content: string };

export function ChatWidget() {
  const { locale } = useI18n();
  const fa = locale === "fa";
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (open && msgs.length === 0) {
      setMsgs([
        {
          role: "assistant",
          content: fa
            ? "سلام، من دنتاک هستم؛ دستیار حرفه‌ای دنتیک. درباره علائم، فوریت، عکس استاندارد، اشتراک با دندان‌پزشک یا کار با اپ بپرسید. برای تریاژ ساخت‌یافته از «ارزیابی جدید» استفاده کنید."
            : "Hello — I am Dentalk, Dentiq’s professional assistant. Ask about symptoms, urgency, photo standards, clinician sharing, or the app. For structured triage use New assessment.",
        },
      ]);
      setSuggestions(
        fa
          ? ["چطور ارزیابی شروع کنم؟", "علائم هشدار عفونت چیست؟", "پروتکل عکس استاندارد چیست؟"]
          : ["How do I start an assessment?", "What are infection warning signs?", "What is the photo protocol?"]
      );
    }
  }, [open, fa, msgs.length]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [msgs, open]);

  async function send(text: string) {
    const q = text.trim();
    if (!q || busy) return;
    setInput("");
    setMsgs((m) => [...m, { role: "user", content: q }]);
    setBusy(true);
    try {
      const hist = msgs.map((m) => ({ role: m.role, content: m.content }));
      const res = await chatAssistant(q, locale, hist);
      setMsgs((m) => [...m, { role: "assistant", content: res.reply }]);
      setSuggestions(res.suggestions || []);
    } catch (e) {
      const detail =
        e instanceof ApiError
          ? String(e.detail)
          : fa
            ? "ارتباط با دنتاک برقرار نشد. دوباره تلاش کنید."
            : "Could not reach Dentalk. Please try again.";
      setMsgs((m) => [...m, { role: "assistant", content: detail }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="fixed bottom-5 end-5 z-40 flex h-14 min-w-14 items-center justify-center rounded-full bg-gradient-to-br from-violet-500 to-fuchsia-500 px-3 text-[11px] font-semibold text-white shadow-lg shadow-violet-500/40 print:hidden"
        aria-label={fa ? "دنتاک" : "Dentalk"}
      >
        {open ? "×" : fa ? "دنتاک" : "Dentalk"}
      </button>

      {open && (
        <div className="fixed bottom-24 end-4 z-40 flex h-[min(30rem,72vh)] w-[min(23rem,calc(100vw-2rem))] flex-col overflow-hidden rounded-2xl border border-violet-400/30 bg-[#0c0618]/95 shadow-2xl backdrop-blur-md print:hidden">
          <div className="border-b border-white/10 px-4 py-3">
            <p className="text-sm font-medium text-white">{fa ? "دنتاک" : "Dentalk"}</p>
            <p className="text-[10px] text-white/50">
              {fa
                ? "دستیار حرفه‌ای دنتیک — پشتیبان تصمیم، نه تشخیص قطعی"
                : "Dentiq professional assistant — decision support, not a diagnosis"}
            </p>
          </div>

          <div className="flex-1 space-y-3 overflow-y-auto px-3 py-3">
            {msgs.map((m, i) => (
              <div
                key={i}
                className={`max-w-[92%] whitespace-pre-wrap rounded-2xl px-3 py-2 text-xs leading-relaxed ${
                  m.role === "user"
                    ? "ms-auto bg-violet-600/80 text-white"
                    : "bg-white/10 text-violet-50"
                }`}
              >
                {m.content}
              </div>
            ))}
            {busy && (
              <p className="text-[10px] text-white/40">
                {fa ? "دنتاک در حال پاسخ…" : "Dentalk is responding…"}
              </p>
            )}
            <div ref={bottomRef} />
          </div>

          {suggestions.length > 0 && (
            <div className="flex flex-wrap gap-1.5 border-t border-white/5 px-2 py-2">
              {suggestions.slice(0, 3).map((s) => (
                <button
                  key={s}
                  type="button"
                  disabled={busy}
                  onClick={() => send(s)}
                  className="rounded-full border border-violet-400/30 px-2.5 py-1 text-[10px] text-violet-100 hover:bg-violet-500/20"
                >
                  {s}
                </button>
              ))}
            </div>
          )}

          <form
            className="flex gap-2 border-t border-white/10 p-2"
            onSubmit={(e) => {
              e.preventDefault();
              send(input);
            }}
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={fa ? "از دنتاک بپرسید…" : "Ask Dentalk…"}
              className="flex-1 rounded-xl border border-white/15 bg-black/30 px-3 py-2 text-xs text-white outline-none placeholder:text-white/30 focus:border-violet-400/50"
            />
            <button
              type="submit"
              disabled={busy || !input.trim()}
              className="rounded-xl bg-violet-500 px-3 py-2 text-xs font-medium text-white disabled:opacity-40"
            >
              {fa ? "ارسال" : "Send"}
            </button>
          </form>
        </div>
      )}
    </>
  );
}

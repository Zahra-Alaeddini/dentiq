/* eslint-disable @typescript-eslint/no-explicit-any */
declare global {
  interface Window {
    SpeechRecognition?: any;
    webkitSpeechRecognition?: any;
  }
}

/**
 * STT (browser Web Speech) + TTS (speechSynthesis).
 * TTS: cancel previous utterance before speak — no female-then-male double read.
 */
import type { Locale } from "@/lib/i18n";

export type SpeechLocale = Locale | "fa" | "en" | "ar";

type SttHandlers = {
  onPartial?: (text: string) => void;
  onFinal?: (text: string) => void;
  onError?: (code: string) => void;
  onEnd?: () => void;
};

const TTS_LANG: Record<string, string> = {
  fa: "fa-IR",
  en: "en-US",
  ar: "ar-SA",
};

const STT_LANG: Record<string, string> = {
  fa: "fa-IR",
  en: "en-US",
  ar: "ar-SA",
};

let currentUtterance: SpeechSynthesisUtterance | null = null;

export function isSttSupported(): boolean {
  if (typeof window === "undefined") return false;
  const w = window as any;
  return !!(w.SpeechRecognition || w.webkitSpeechRecognition);
}

export function isTtsSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

export function startBrowserStt(
  locale: SpeechLocale,
  handlers: SttHandlers
): () => void {
  if (!isSttSupported()) {
    handlers.onError?.("not-supported");
    return () => undefined;
  }

  const w = window as any;
  const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition;
  if (!Ctor) {
    handlers.onError?.("not-supported");
    return () => undefined;
  }

  const rec = new Ctor();
  const loc = locale === "fa" ? "fa" : locale === "ar" ? "ar" : "en";
  rec.lang = STT_LANG[loc] || "en-US";
  rec.continuous = true;
  rec.interimResults = true;
  rec.maxAlternatives = 1;

  rec.onresult = (event: any) => {
    let interim = "";
    let finalChunk = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const r = event.results[i];
      const t = r[0]?.transcript || "";
      if (r.isFinal) finalChunk += t;
      else interim += t;
    }
    if (interim) handlers.onPartial?.(interim);
    if (finalChunk) handlers.onFinal?.(finalChunk);
  };

  rec.onerror = (event: Event & { error?: string }) => {
    const code = event?.error || "unknown";
    if (code === "aborted" || code === "no-speech") return;
    handlers.onError?.(String(code));
  };

  rec.onend = () => handlers.onEnd?.();

  try {
    rec.start();
  } catch (e) {
    handlers.onError?.(String(e));
  }

  return () => {
    try {
      rec.onend = null;
      rec.stop();
    } catch {
      /* ignore */
    }
  };
}

export function stopSpeaking(): void {
  if (!isTtsSupported()) return;
  try {
    window.speechSynthesis.cancel();
  } catch {
    /* */
  }
  currentUtterance = null;
}

/** Clean text for clearer speech. */
export function prepareSpeechText(text: string, locale: SpeechLocale): string {
  const fa = locale === "fa";
  return (text || "")
    .replace(/[•●]/g, fa ? "، " : ", ")
    .replace(/\n+/g, ". ")
    .replace(/\s*[\/|]+\s*/g, fa ? " یا " : " or ")
    .replace(/N\/?A/gi, "")
    .replace(/—|–/g, fa ? "، " : ", ")
    .replace(/\s{2,}/g, " ")
    .trim();
}

function pickVoice(locale: "fa" | "en" | "ar"): SpeechSynthesisVoice | null {
  if (!isTtsSupported()) return null;
  const voices = window.speechSynthesis.getVoices() || [];
  if (!voices.length) return null;
  if (locale === "fa") {
    return (
      voices.find((v) => /^fa(-|_)/i.test(v.lang)) ||
      voices.find((v) => /persian|farsi/i.test(v.name)) ||
      null
    );
  }
  if (locale === "ar") {
    return voices.find((v) => /^ar(-|_)/i.test(v.lang)) || null;
  }
  return (
    voices.find(
      (v) => /en-US/i.test(v.lang) && /Google|Microsoft|Samantha|Zira|David/i.test(v.name)
    ) ||
    voices.find((v) => /en-US/i.test(v.lang)) ||
    voices.find((v) => /^en(-|_)/i.test(v.lang)) ||
    voices[0] ||
    null
  );
}

/**
 * Speak once. Always cancels previous speech first (no double voice).
 */
export function speakText(text: string, locale: SpeechLocale = "en"): void {
  if (!isTtsSupported()) return;
  const loc = locale === "fa" ? "fa" : locale === "ar" ? "ar" : "en";
  const cleaned = prepareSpeechText(text, loc);
  if (!cleaned) return;

  stopSpeaking();

  const u = new SpeechSynthesisUtterance(cleaned);
  u.lang = TTS_LANG[loc] || "en-US";
  u.rate = 0.95;
  u.pitch = 1;
  u.volume = 1;

  const voice = pickVoice(loc);
  if (voice) {
    u.voice = voice;
    u.lang = voice.lang || u.lang;
  }

  u.onend = () => {
    if (currentUtterance === u) currentUtterance = null;
  };
  u.onerror = () => {
    if (currentUtterance === u) currentUtterance = null;
  };

  currentUtterance = u;
  window.setTimeout(() => {
    if (currentUtterance !== u) return;
    try {
      window.speechSynthesis.speak(u);
    } catch {
      currentUtterance = null;
    }
  }, 40);
}

export function isSpeaking(): boolean {
  return currentUtterance != null;
}

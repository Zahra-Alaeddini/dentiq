"use client";

import { useEffect, useRef, useState } from "react";
import { useI18n, Locale } from "@/lib/i18n";
import { isSttSupported, startBrowserStt } from "@/lib/speech";
import { startMediaRecorder, RecorderHandle } from "@/lib/recorder";
import { ApiError, transcribeAudio } from "@/lib/api";

type Props = {
  onTranscript: (text: string) => void;
};

/**
 * Continuous browser STT until user presses Stop.
 * Accumulates all final chunks; delivers once on stop (no duplicate).
 * Auto-restart on browser pause is handled inside startBrowserStt.
 */
export function VoiceInput({ onTranscript }: Props) {
  const { t, locale } = useI18n();
  const [listening, setListening] = useState(false);
  const [mode, setMode] = useState<"browser" | "server" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [partial, setPartial] = useState("");
  const stopBrowserRef = useRef<(() => void) | null>(null);
  const recorderRef = useRef<RecorderHandle | null>(null);
  const finalsRef = useRef("");
  const deliveredRef = useRef(false);
  const listeningRef = useRef(false);
  const [captured, setCaptured] = useState("");

  useEffect(() => {
    return () => {
      listeningRef.current = false;
      stopBrowserRef.current?.();
    };
  }, []);

  function deliverOnce() {
    const text = finalsRef.current.trim();
    if (!text || deliveredRef.current) return;
    deliveredRef.current = true;
    onTranscript(text);
  }

  async function start() {
    setError(null);
    setPartial("");
    finalsRef.current = "";
    setCaptured("");
    deliveredRef.current = false;
    listeningRef.current = true;

    if (isSttSupported()) {
      setMode("browser");
      setListening(true);
      stopBrowserRef.current = startBrowserStt(
        locale as Locale,
        {
          onPartial: (tx) => {
            if (listeningRef.current) setPartial(tx);
          },
          onFinal: (tx) => {
            const piece = (tx || "").trim();
            if (!piece) return;
            finalsRef.current = (finalsRef.current + " " + piece).trim();
            setCaptured(finalsRef.current);
            setPartial("");
          },
          onError: (msg) => {
            setError(msg);
            // keep listening unless hard failure — user can still Stop
          },
          onEnd: () => {
            // Only finish session if user already stopped (listeningRef false)
            if (!listeningRef.current) {
              setListening(false);
              deliverOnce();
              setMode(null);
            }
          },
        },
        { continuous: true }
      );
      return;
    }

    try {
      setMode("server");
      setListening(true);
      recorderRef.current = await startMediaRecorder();
    } catch {
      setError(t("voice.mic_denied"));
      setListening(false);
      setMode(null);
      listeningRef.current = false;
    }
  }

  async function stop() {
    if (mode === "browser") {
      listeningRef.current = false;
      stopBrowserRef.current?.();
      stopBrowserRef.current = null;
      setListening(false);
      setPartial("");
      // allow last final result to settle
      window.setTimeout(() => {
        deliverOnce();
        setMode(null);
      }, 200);
      return;
    }

    if (mode === "server" && recorderRef.current) {
      listeningRef.current = false;
      try {
        const { blob } = await recorderRef.current.stop();
        recorderRef.current = null;
        setListening(false);
        setMode(null);
        if (blob.size < 500) {
          setError(t("voice.too_short"));
          return;
        }
        setPartial(t("voice.transcribing"));
        const text = await transcribeAudio(blob, locale);
        setPartial("");
        if (text) onTranscript(text.trim());
        else setError(t("voice.empty"));
      } catch (err) {
        setPartial("");
        setListening(false);
        setMode(null);
        if (err instanceof ApiError) {
          setError(
            err.status === 503
              ? t("voice.server_unavailable")
              : t("voice.failed")
          );
        } else {
          setError(t("voice.failed"));
        }
      }
    }
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        {!listening ? (
          <button
            type="button"
            onClick={start}
            className="inline-flex items-center gap-2 rounded-full border border-line px-4 py-2 text-xs text-mist transition hover:border-line-strong hover:text-snow"
          >
            <span className="h-2 w-2 rounded-full bg-urgency-emergency/80" aria-hidden />
            {t("voice.start")}
          </button>
        ) : (
          <button
            type="button"
            onClick={stop}
            className="inline-flex items-center gap-2 rounded-full border border-urgency-emergency/50 bg-urgency-emergency/10 px-4 py-2 text-xs text-urgency-emergency"
          >
            <span className="h-2 w-2 animate-pulse rounded-full bg-urgency-emergency" />
            {t("voice.stop")}
          </button>
        )}
        <span className="text-2xs text-accent-dim">
          {mode === "browser"
            ? locale === "fa"
              ? "در حال گوش دادن — تا پایان حرف بزنید، بعد توقف"
              : "Listening — speak fully, then press Stop"
            : mode === "server"
              ? t("voice.mode_server")
              : locale === "fa"
                ? "از chrome/edge برای این ویژگی استفاده شود"
                : isSttSupported()
                  ? t("voice.hint_browser")
                  : t("voice.hint_server")}
        </span>
      </div>
      {partial && <p className="text-xs italic text-mist">{partial}</p>}
      {captured && listening && (
        <p className="text-[11px] text-mist/80">
          {locale === "fa" ? "ثبت‌شده تا الان: " : "Captured so far: "}
          {captured}
        </p>
      )}
      {error && <p className="text-xs text-urgency-emergency">{error}</p>}
    </div>
  );
}

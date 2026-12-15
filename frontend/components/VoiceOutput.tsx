"use client";

/**
 * VoiceOutput — TTS helper for reading results (Why this result, treatment, …).
 * Always cancels previous speech before starting a new one (no double voice).
 */
import { isTtsSupported, speakText, stopSpeaking, prepareSpeechText } from "@/lib/speech";
import type { Locale } from "@/lib/i18n";

export function canSpeak(): boolean {
  return isTtsSupported();
}

export function speakResult(text: string, locale: Locale | "fa" | "en"): void {
  if (!text?.trim()) return;
  stopSpeaking();
  const loc = locale === "fa" ? "fa" : "en";
  speakText(text, loc);
}

export function stopResultSpeech(): void {
  stopSpeaking();
}

export function previewSpeechText(text: string, locale: Locale | "fa" | "en"): string {
  const loc = locale === "fa" ? "fa" : "en";
  return prepareSpeechText(text, loc);
}

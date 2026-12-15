"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import en from "@/locales/en.json";
import fa from "@/locales/fa.json";

export type Locale = "en" | "fa";

const STORAGE_KEY = "dentiq_locale";

const DICTIONARIES: Record<Locale, Record<string, unknown>> = {
  en: en as Record<string, unknown>,
  fa: fa as Record<string, unknown>,
};

const RTL_LOCALES: Locale[] = ["fa"];

type I18nContextValue = {
  locale: Locale;
  dir: "rtl" | "ltr";
  setLocale: (l: Locale) => void;
  t: (path: string) => string;
};

const I18nContext = createContext<I18nContextValue | null>(null);

function resolve(dict: unknown, path: string): string {
  const parts = path.split(".");
  let acc: unknown = dict;
  for (const key of parts) {
    if (acc && typeof acc === "object" && key in (acc as object)) {
      acc = (acc as Record<string, unknown>)[key];
    } else {
      return path;
    }
  }
  return typeof acc === "string" ? acc : path;
}

function isLocale(v: unknown): v is Locale {
  return v === "en" || v === "fa";
}

/** Read saved locale (client only). Default: en. */
function readStoredLocale(): Locale {
  if (typeof window === "undefined") return "en";
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (isLocale(raw)) return raw;
    // legacy keys some builds may have used
    const alt = window.localStorage.getItem("locale") || window.localStorage.getItem("language");
    if (isLocale(alt)) return alt;
  } catch {
    /* private mode */
  }
  return "en";
}

function applyDocumentLocale(locale: Locale) {
  if (typeof document === "undefined") return;
  const dir = RTL_LOCALES.includes(locale) ? "rtl" : "ltr";
  document.documentElement.lang = locale;
  document.documentElement.dir = dir;
}

export function I18nProvider({ children }: { children: ReactNode }) {
  // Start with "en" for SSR/hydration match, then hydrate from localStorage
  const [locale, setLocaleState] = useState<Locale>("en");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const stored = readStoredLocale();
    setLocaleState(stored);
    applyDocumentLocale(stored);
    setReady(true);
  }, []);

  const setLocale = useCallback((l: Locale) => {
    if (!isLocale(l)) return;
    setLocaleState(l);
    try {
      window.localStorage.setItem(STORAGE_KEY, l);
    } catch {
      /* ignore */
    }
    applyDocumentLocale(l);
  }, []);

  const dir = RTL_LOCALES.includes(locale) ? "rtl" : "ltr";

  const value = useMemo<I18nContextValue>(
    () => ({
      locale,
      dir,
      setLocale,
      t: (path: string) => resolve(DICTIONARIES[locale], path),
    }),
    [locale, dir, setLocale]
  );

  return (
    <I18nContext.Provider value={value}>
      <div dir={dir} lang={locale} data-locale-ready={ready ? "1" : "0"}>
        {children}
      </div>
    </I18nContext.Provider>
  );
}

export function useI18n() {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used inside I18nProvider");
  return ctx;
}

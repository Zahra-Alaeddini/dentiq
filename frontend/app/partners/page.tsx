"use client";

import { useState } from "react";
import Link from "next/link";
import { useI18n } from "@/lib/i18n";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export default function PartnersPage() {
  const { t } = useI18n();
  const [email, setEmail] = useState("");
  const [clinic, setClinic] = useState("");
  const [city, setCity] = useState("Muscat");
  const [ok, setOk] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const res = await fetch(`${API}/partners/waitlist`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, clinic_name: clinic, city }),
      });
      if (!res.ok) throw new Error("fail");
      setOk(true);
    } catch {
      setErr(t("partners.error"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-void px-6 py-16 text-snow">
      <div className="mx-auto max-w-lg">
        <Link href="/" className="text-xs text-mist hover:text-snow">
          ← Dentiq
        </Link>
        <h1 className="mt-6 text-3xl font-semibold tracking-tight">{t("partners.title")}</h1>
        <p className="mt-3 text-sm leading-relaxed text-mist">{t("partners.sub")}</p>
        {ok ? (
          <p className="mt-8 rounded-2xl border border-line bg-surface/50 p-5 text-sm text-snow">
            {t("partners.thanks")}
          </p>
        ) : (
          <form onSubmit={submit} className="mt-8 space-y-4">
            <input
              required
              type="email"
              placeholder={t("partners.email")}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-line bg-ink px-4 py-3 text-sm outline-none focus:border-line-strong"
            />
            <input
              required
              placeholder={t("partners.clinic")}
              value={clinic}
              onChange={(e) => setClinic(e.target.value)}
              className="w-full rounded-xl border border-line bg-ink px-4 py-3 text-sm outline-none focus:border-line-strong"
            />
            <input
              placeholder={t("partners.city")}
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="w-full rounded-xl border border-line bg-ink px-4 py-3 text-sm outline-none focus:border-line-strong"
            />
            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-full bg-snow py-3 text-sm font-semibold text-void disabled:opacity-50"
            >
              {busy ? "…" : t("partners.submit")}
            </button>
            {err && <p className="text-xs text-urgency-emergency">{err}</p>}
          </form>
        )}
      </div>
    </div>
  );
}

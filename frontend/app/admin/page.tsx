"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AdminStats,
  ApiError,
  clearAuth,
  fetchAdminReferrals,
  fetchAdminStats,
} from "@/lib/api";

export default function AdminPage() {
  const router = useRouter();
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [referrals, setReferrals] = useState<any[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!localStorage.getItem("access_token")) {
      router.replace("/auth?mode=login");
      return;
    }
    (async () => {
      try {
        const s = await fetchAdminStats();
        setStats(s);
        const r = await fetchAdminReferrals();
        setReferrals(r);
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) {
          clearAuth();
          router.replace("/auth?mode=login");
        } else if (e instanceof ApiError && e.status === 403) {
          setError("Forbidden — set your email in ADMIN_EMAILS on the server.");
        } else {
          setError("Failed to load admin stats");
        }
      }
    })();
  }, [router]);

  return (
    <div className="min-h-screen bg-void text-snow">
      <header className="border-b border-line px-6 py-4">
        <div className="mx-auto flex max-w-4xl items-center justify-between">
          <h1 className="text-sm font-medium tracking-wide">Admin</h1>
          <Link href="/app" className="text-xs text-mist hover:text-snow">
            ← Back to app
          </Link>
        </div>
      </header>
      <main className="mx-auto max-w-4xl space-y-8 px-6 py-10">
        {error && <p className="text-sm text-urgency-emergency">{error}</p>}
        {stats && (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[
              ["Users", stats.users],
              ["Cases", stats.cases],
              ["Completed", stats.completed_cases],
              ["Referrals", stats.referrals_logged],
            ].map(([label, val]) => (
              <div
                key={String(label)}
                className="rounded-2xl border border-line bg-surface/60 p-5"
              >
                <p className="text-2xs uppercase tracking-widest text-accent-dim">
                  {label}
                </p>
                <p className="mt-2 text-3xl font-semibold tabular-nums">{val}</p>
              </div>
            ))}
          </div>
        )}
        {stats && (
          <div className="rounded-2xl border border-line bg-surface/60 p-5">
            <h2 className="text-sm font-medium">Urgency breakdown</h2>
            <ul className="mt-3 space-y-2 text-sm text-mist">
              {Object.entries(stats.by_urgency).map(([k, v]) => (
                <li key={k} className="flex justify-between border-b border-line/50 py-1">
                  <span>{k}</span>
                  <span className="tabular-nums text-snow">{v}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
        <div className="rounded-2xl border border-line bg-surface/60 p-5">
          <h2 className="text-sm font-medium">Recent clinic referrals</h2>
          {referrals.length === 0 ? (
            <p className="mt-3 text-xs text-mist">No referrals yet.</p>
          ) : (
            <ul className="mt-3 space-y-3 text-xs text-mist">
              {referrals.map((r) => (
                <li key={r.id} className="rounded-xl border border-line/60 p-3">
                  <p className="text-snow">{r.clinic_name}</p>
                  <p>{r.user_email}</p>
                  <p>{r.created_at}</p>
                  {r.patient_note && <p className="mt-1 italic">{r.patient_note}</p>}
                </li>
              ))}
            </ul>
          )}
        </div>
      </main>
    </div>
  );
}

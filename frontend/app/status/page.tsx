"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export default function StatusPage() {
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${API}/health`)
      .then((r) => r.json())
      .then(setData)
      .catch(() => setErr("API unreachable"));
  }, []);

  const status = data?.status || (err ? "down" : "…");

  return (
    <div className="min-h-screen bg-void px-6 py-16 text-snow">
      <div className="mx-auto max-w-xl">
        <Link href="/" className="text-xs text-mist hover:text-snow">
          ← Dentiq
        </Link>
        <h1 className="mt-6 text-3xl font-semibold tracking-tight">System status</h1>
        <div className="mt-8 flex items-center gap-3 rounded-2xl border border-line bg-surface/50 px-5 py-4">
          <span
            className={`h-2.5 w-2.5 rounded-full ${
              status === "ok" ? "bg-emerald-400" : status === "degraded" ? "bg-amber-400" : "bg-red-400"
            }`}
          />
          <span className="text-sm capitalize">{status}</span>
        </div>
        {data?.checks && (
          <ul className="mt-6 space-y-2 text-xs text-mist">
            {Object.entries(data.checks).map(([k, v]) => (
              <li key={k} className="flex justify-between border-b border-line/40 py-2">
                <span>{k}</span>
                <span className="max-w-[60%] truncate text-right text-snow">
                  {typeof v === "object" ? JSON.stringify(v) : String(v)}
                </span>
              </li>
            ))}
          </ul>
        )}
        {err && <p className="mt-4 text-sm text-urgency-emergency">{err}</p>}
        <div className="mt-12">
          <h2 className="text-xs uppercase tracking-[0.2em] text-accent-dim">Changelog</h2>
          <ul className="mt-4 space-y-3 text-sm text-mist">
            <li>
              <span className="text-snow">v1.0</span> — Production release: red-flag net, profile, partners, full triage OS
            </li>
            <li>
              <span className="text-snow">v0.9</span> — Multi-photo, share links, follow-up, clinics
            </li>
            <li>
              <span className="text-snow">v0.8</span> — Core triage agent + Ollama + knowledge graph
            </li>
          </ul>
        </div>
      </div>
    </div>
  );
}

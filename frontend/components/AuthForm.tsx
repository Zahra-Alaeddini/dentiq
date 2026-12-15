"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useI18n } from "@/lib/i18n";
import { ApiError, login, register } from "@/lib/api";

export function AuthForm({
  initialMode = "login",
}: {
  initialMode?: "login" | "register";
}) {
  const { t, locale } = useI18n();
  const fa = locale === "fa";
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">(
    initialMode === "register" ? "register" : "login"
  );
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const token =
        mode === "login"
          ? await login(email.trim(), password)
          : await register(email.trim(), password, fullName.trim(), locale);
      localStorage.setItem("access_token", token);
      router.push("/app");
    } catch (err) {
      if (err instanceof ApiError) {
        const d = String(err.detail || "");
        if (d.includes("already registered") || d.includes("Email already")) {
          setError(fa ? "این ایمیل قبلاً ثبت شده. وارد شوید." : "Email already registered. Please sign in.");
        } else if (d.includes("Incorrect") || err.status === 401) {
          setError(fa ? "ایمیل یا رمز عبور نادرست است." : "Incorrect email or password.");
        } else {
          setError(d || t("errors.generic"));
        }
      } else {
        setError(t("errors.generic"));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="text-center">
        <h1 className="text-xl font-semibold text-snow">
          {mode === "login"
            ? fa
              ? "ورود به حساب"
              : "Sign in"
            : fa
              ? "ساخت حساب کاربری"
              : "Create account"}
        </h1>
        <p className="mt-2 text-xs text-mist">
          {mode === "login"
            ? fa
              ? "برای انجام ارزیابی سلامت و پروندهٔ خود وارد شوید."
              : "Sign in to run assessments and view your profile."
            : fa
              ? "علائم و عکس را ثبت کنید و راهنمای فوریت دریافت کنید."
              : "Log symptoms and photos to get urgency guidance."}
        </p>
      </div>

      {mode === "register" && (
        <div>
          <label className="mb-1.5 block text-2xs font-medium uppercase tracking-wider text-mist">
            {t("auth.full_name")}
          </label>
          <input
            type="text"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="w-full rounded-lg border border-line bg-surface px-4 py-3 text-sm text-snow outline-none focus:border-line-strong"
            autoComplete="name"
          />
        </div>
      )}

      <div>
        <label className="mb-1.5 block text-2xs font-medium uppercase tracking-wider text-mist">
          {t("auth.email")}
        </label>
        <input
          type="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="w-full rounded-lg border border-line bg-surface px-4 py-3 text-sm text-snow outline-none focus:border-line-strong"
          autoComplete="email"
        />
      </div>

      <div>
        <label className="mb-1.5 block text-2xs font-medium uppercase tracking-wider text-mist">
          {t("auth.password")}
        </label>
        <input
          type="password"
          required
          minLength={6}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="w-full rounded-lg border border-line bg-surface px-4 py-3 text-sm text-snow outline-none focus:border-line-strong"
          autoComplete={mode === "login" ? "current-password" : "new-password"}
        />
      </div>

      {error && <p className="text-xs text-urgency-emergency">{error}</p>}

      <button
        type="submit"
        disabled={busy}
        className="w-full rounded-full bg-snow py-3 text-sm font-medium text-void disabled:opacity-50"
      >
        {busy ? "…" : mode === "login" ? t("auth.login") : t("auth.register")}
      </button>

      <button
        type="button"
        className="w-full text-center text-xs text-mist hover:text-snow"
        onClick={() => {
          setError(null);
          setMode(mode === "login" ? "register" : "login");
        }}
      >
        {mode === "login" ? t("auth.switch_to_register") : t("auth.switch_to_login")}
      </button>
    </form>
  );
}

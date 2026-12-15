"use client";

/**
 * Cinematic introduction. dark start, flood light, slow orb, scroll reveal
 */

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { useI18n } from "@/lib/i18n";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { GalaxyBackground } from "@/components/GalaxyBackground";

type Phase = "dark" | "flood_down" | "flood_up" | "ready";
type Side = "left" | "right" | "center";

type Block = {
  side: Side;
  title: string;
  body: string;
};

type FloatTooth = {
  top: string;
  left: string;
  s: number;
  rot: number;
  delay: string;
  dur: string;
};

function DamagedRobotTooth(props: {
  side: "left" | "right";
  variant: "help" | "cry";
  fa?: boolean;
}) {
  const { side, variant, fa = false } = props;
  const flip = side === "right" ? "scale-x-[-1]" : "";
  return (
    <div className={"relative h-32 w-24 sm:h-40 sm:w-28 " + flip}>
      <svg viewBox="0 0 110 150" className="h-full w-full">
        <defs>
          <linearGradient id={"g-" + side} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#ede9fe" />
            <stop offset="40%" stopColor="#a78bfa" />
            <stop offset="100%" stopColor="#5b21b6" />
          </linearGradient>
        </defs>
        <path
          d="M24 22 C24 10 34 6 55 6 C76 6 86 10 86 22 L90 72 C90 92 76 104 55 104 C34 104 20 92 20 72 Z"
          fill={"url(#g-" + side + ")"}
          stroke="#e9d5ff"
          strokeWidth="2"
          opacity="0.95"
        />
        <path d="M48 12 L42 38 L50 48 L44 70" fill="none" stroke="#f0abfc" strokeWidth="1.6" strokeLinecap="round" />
        <path d="M70 20 L66 44" fill="none" stroke="#c084fc" strokeWidth="1.2" opacity="0.8" />
        <path d="M78 28 L86 36 L80 42 Z" fill="#1e1b4b" stroke="#f5d0fe" strokeWidth="1" />
        <path d="M36 102 C34 120 30 136 38 142 C42 144 46 136 48 122 L50 102" fill="#7c3aed" stroke="#ddd6fe" strokeWidth="1" />
        <path d="M74 102 C76 120 80 136 72 142 C68 144 64 136 62 122 L60 102" fill="#7c3aed" stroke="#ddd6fe" strokeWidth="1" />
        <rect x="32" y="30" width="46" height="40" rx="7" fill="#0f0a1a" stroke="#c4b5fd" strokeWidth="1.4" />
        <line x1="34" y1="42" x2="76" y2="38" stroke="#4c1d95" strokeWidth="1" opacity="0.6" />
        {variant === "cry" ? (
          <>
            <rect x="38" y="38" width="12" height="7" rx="1.5" fill="#67e8f9" opacity="0.85" />
            <rect x="60" y="38" width="12" height="7" rx="1.5" fill="#67e8f9" opacity="0.85" />
            <circle cx="44" cy="52" r="2" fill="#7dd3fc">
              <animate attributeName="cy" values="50;68;50" dur="1.8s" repeatCount="indefinite" />
              <animate attributeName="opacity" values="0.9;0;0.9" dur="1.8s" repeatCount="indefinite" />
            </circle>
            <circle cx="66" cy="54" r="1.6" fill="#a5f3fc">
              <animate attributeName="cy" values="52;72;52" dur="2.1s" begin="0.4s" repeatCount="indefinite" />
              <animate attributeName="opacity" values="0.8;0;0.8" dur="2.1s" begin="0.4s" repeatCount="indefinite" />
            </circle>
            <path d="M44 62 Q55 58 66 62" fill="none" stroke="#94a3b8" strokeWidth="1.5" />
          </>
        ) : (
          <>
            <rect x="38" y="36" width="12" height="8" rx="1.5" fill="#f0abfc" />
            <rect x="60" y="36" width="12" height="8" rx="1.5" fill="#f0abfc" />
            <rect x="44" y="56" width="22" height="6" rx="1" fill="#e879f9" />
            <g>
              <animateTransform
                attributeName="transform"
                type="translate"
                values="0 0; 4 -10; 8 -28; 10 -42"
                dur="2.6s"
                repeatCount="indefinite"
              />
              <animate attributeName="opacity" values="0;1;1;0" dur="2.6s" repeatCount="indefinite" />
              <text
                x="55"
                y="54"
                textAnchor="middle"
                fill="#fdf4ff"
                fontSize="8"
                fontWeight="700"
                fontFamily="system-ui,sans-serif"
              >
                {fa ? "کمک" : "HELP"}
              </text>
            </g>
          </>
        )}
        <line x1="55" y1="6" x2="58" y2="-4" stroke="#e9d5ff" strokeWidth="1.4" />
        <circle cx="59" cy="-6" r="2.5" fill="#f472b6" opacity="0.9">
          <animate attributeName="opacity" values="0.3;1;0.3" dur="1.2s" repeatCount="indefinite" />
        </circle>
      </svg>
    </div>
  );
}

function FloatingNeonTeeth() {
  const items: FloatTooth[] = [
    { top: "8%", left: "5%", s: 0.72, rot: -16, delay: "0s", dur: "11s" },
    { top: "14%", left: "78%", s: 0.58, rot: 20, delay: "0.8s", dur: "13s" },
    { top: "24%", left: "12%", s: 0.65, rot: 8, delay: "1.4s", dur: "12s" },
    { top: "28%", left: "92%", s: 0.5, rot: -22, delay: "0.4s", dur: "14s" },
    { top: "38%", left: "3%", s: 0.6, rot: 28, delay: "2s", dur: "15s" },
    { top: "42%", left: "86%", s: 0.68, rot: -10, delay: "1.1s", dur: "11.5s" },
    { top: "52%", left: "9%", s: 0.55, rot: 14, delay: "2.6s", dur: "13.5s" },
    { top: "56%", left: "94%", s: 0.62, rot: -26, delay: "0.6s", dur: "12.5s" },
    { top: "66%", left: "6%", s: 0.7, rot: 6, delay: "1.7s", dur: "14.5s" },
    { top: "70%", left: "80%", s: 0.52, rot: -18, delay: "2.2s", dur: "11s" },
    { top: "80%", left: "15%", s: 0.64, rot: 24, delay: "0.3s", dur: "16s" },
    { top: "84%", left: "88%", s: 0.58, rot: -12, delay: "1.9s", dur: "13s" },
    { top: "92%", left: "22%", s: 0.48, rot: 16, delay: "2.8s", dur: "12s" },
    { top: "18%", left: "48%", s: 0.42, rot: -8, delay: "1.3s", dur: "17s" },
    { top: "74%", left: "48%", s: 0.46, rot: 11, delay: "0.9s", dur: "15s" },
  ];

  return (
    <div className="pointer-events-none absolute inset-0 z-[1] overflow-hidden" aria-hidden>
      {items.map(function renderTooth(it, i) {
        return (
          <div
            key={i}
            className="absolute"
            style={{
              top: it.top,
              left: it.left,
              width: 56 * it.s * 1.55,
              height: 88 * it.s * 1.55,
              transform: "rotate(" + it.rot + "deg)",
              opacity: 0.2,
              filter: "drop-shadow(0 0 8px rgba(167,139,250,0.4))",
            }}
          >
            <div
              style={{
                animation: "floatTooth " + it.dur + " ease-in-out " + it.delay + " infinite",
                width: "100%",
                height: "100%",
              }}
            >
              <svg viewBox="0 0 70 110" className="h-full w-full">
                <defs>
                  <linearGradient id={"fn-" + i} x1="0.2" y1="0" x2="0.8" y2="1">
                    <stop offset="0%" stopColor="#faf5ff" />
                    <stop offset="35%" stopColor="#e9d5ff" />
                    <stop offset="70%" stopColor="#c4b5fd" />
                    <stop offset="100%" stopColor="#7c3aed" />
                  </linearGradient>
                  <linearGradient id={"fr-" + i} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#a78bfa" />
                    <stop offset="100%" stopColor="#5b21b6" />
                  </linearGradient>
                </defs>
                <path
                  d="M14 16 C16 7 24 3 35 3 C46 3 54 7 56 16 L60 52 C61 64 54 72 35 72 C16 72 9 64 10 52 Z"
                  fill={"url(#fn-" + i + ")"}
                  stroke="#ede9fe"
                  strokeWidth="1.2"
                />
                <path d="M22 14 Q28 10 35 12 Q42 10 48 14" fill="none" stroke="#f5f3ff" strokeWidth="1" opacity="0.55" />
                <ellipse cx="35" cy="70" rx="16" ry="4" fill="#8b5cf6" opacity="0.35" />
                <path
                  d="M24 72 C22 84 20 96 26 106 C28 109 32 107 33 100 C34 90 33 80 32 72 Z"
                  fill={"url(#fr-" + i + ")"}
                  stroke="#ddd6fe"
                  strokeWidth="0.8"
                />
                <path
                  d="M46 72 C48 84 50 96 44 106 C42 109 38 107 37 100 C36 90 37 80 38 72 Z"
                  fill={"url(#fr-" + i + ")"}
                  stroke="#ddd6fe"
                  strokeWidth="0.8"
                />
              </svg>
            </div>
          </div>
        );
      })}
    </div>
  );
}

function DentalkMark(props: { fa: boolean }) {
  const fa = props.fa;
  return (
    <div className="mx-auto flex max-w-xl flex-col items-center gap-6 sm:flex-row sm:items-center sm:gap-10">
      <div className="relative h-24 w-24 shrink-0">
        <svg viewBox="0 0 120 120" className="h-full w-full">
          <defs>
            <linearGradient id="dk" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#e879f9" />
              <stop offset="50%" stopColor="#a78bfa" />
              <stop offset="100%" stopColor="#6366f1" />
            </linearGradient>
          </defs>
          <g>
            <animateTransform attributeName="transform" type="rotate" from="0 60 60" to="360 60 60" dur="18s" repeatCount="indefinite" />
            <circle cx="60" cy="60" r="52" fill="none" stroke="url(#dk)" strokeWidth="1.5" strokeDasharray="6 10" opacity="0.85" />
          </g>
          <g>
            <animateTransform attributeName="transform" type="rotate" from="360 60 60" to="0 60 60" dur="12s" repeatCount="indefinite" />
            <circle cx="60" cy="60" r="44" fill="none" stroke="#7c3aed" strokeWidth="1" strokeDasharray="2 8" opacity="0.7" />
          </g>
          <circle cx="60" cy="60" r="36" fill="#0b0614" stroke="#4c1d95" strokeWidth="1.2" />
          <rect x="40" y="34" width="40" height="34" rx="9" fill="#1e1b4b" stroke="#c4b5fd" strokeWidth="1.4" />
          <rect x="47" y="43" width="9" height="7" rx="1.5" fill="#67e8f9">
            <animate attributeName="opacity" values="0.45;1;0.45" dur="1.8s" repeatCount="indefinite" />
          </rect>
          <rect x="64" y="43" width="9" height="7" rx="1.5" fill="#67e8f9">
            <animate attributeName="opacity" values="0.45;1;0.45" dur="1.8s" begin="0.35s" repeatCount="indefinite" />
          </rect>
          <rect x="52" y="56" width="16" height="3.5" rx="1" fill="#a78bfa" />
          <circle cx="60" cy="88" r="9" fill="#312e81" stroke="#818cf8" strokeWidth="1.3" />
          <circle cx="60" cy="88" r="3.2" fill="#e879f9">
            <animate attributeName="r" values="2.5;3.5;2.5" dur="1.6s" repeatCount="indefinite" />
          </circle>
          <line x1="60" y1="68" x2="60" y2="79" stroke="#818cf8" strokeWidth="1.8" />
        </svg>
      </div>
      <div className={fa ? "max-w-sm text-center sm:text-right" : "max-w-sm text-center sm:text-left"}>
        <p className="text-[10px] uppercase tracking-[0.2em] text-fuchsia-300/85">
          {fa ? "دستیار هوشمند دنتیک" : "Dentiq intelligent assistant"}
        </p>
        <h2 className="mt-1 text-2xl font-semibold text-white">{fa ? "دنتاک" : "Dentalk"}</h2>
        <p className="mt-3 text-sm leading-7 text-white/70">
          {fa
            ? "دنتاک همونیه که داخل اپ کنارته! اگر ندونی قدم بعدی چیه، یا بخوای بدونی یک علامت چقدر جدیه، به زبان ساده راهنماییت می‌کنه. مثل یک همراهِ دقیق، نه جایگزین دندان‌پزشک."
            : "Dentalk is the one right there with you in the app. If you do not know the next step, or you want to know how serious a symptom may be, it guides you in plain language. A careful companion, not a replacement for a dentist."}
        </p>
      </div>
    </div>
  );
}

export default function LandingPage() {
  const { locale } = useI18n();
  const fa = locale === "fa";
  const [phase, setPhase] = useState<Phase>("dark");
  const [scrollY, setScrollY] = useState(0);
  const [maxScroll, setMaxScroll] = useState(1000);
  const [viewportH, setViewportH] = useState(800);
  const [idle, setIdle] = useState(true);
  const [t, setT] = useState(0);
  const [floodP, setFloodP] = useState(0);
  const idleTimer = useRef<number | null>(null);
  const blocksRef = useRef<Array<HTMLElement | null>>([]);

  useEffect(function phaseSequence() {
    const a = window.setTimeout(function () {
      setPhase("flood_down");
    }, 900);
    const b = window.setTimeout(function () {
      setPhase("flood_up");
    }, 3200);
    const c = window.setTimeout(function () {
      setPhase("ready");
    }, 5200);
    return function () {
      clearTimeout(a);
      clearTimeout(b);
      clearTimeout(c);
    };
  }, []);

  useEffect(function timeLoop() {
    let raf = 0;
    function loop(now: number) {
      setT(now * 0.001);
      raf = requestAnimationFrame(loop);
    }
    raf = requestAnimationFrame(loop);
    return function () {
      cancelAnimationFrame(raf);
    };
  }, []);

  useEffect(function measure() {
    function onResize() {
      setViewportH(window.innerHeight);
      setMaxScroll(Math.max(500, document.body.scrollHeight - window.innerHeight));
    }
    onResize();
    window.addEventListener("resize", onResize);
    return function () {
      window.removeEventListener("resize", onResize);
    };
  }, []);

  useEffect(function onScrollFx() {
    function onScroll() {
      setScrollY(window.scrollY);
      setIdle(false);
      if (idleTimer.current) window.clearTimeout(idleTimer.current);
      idleTimer.current = window.setTimeout(function () {
        setIdle(true);
      }, 220);
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    return function () {
      window.removeEventListener("scroll", onScroll);
      if (idleTimer.current) window.clearTimeout(idleTimer.current);
    };
  }, []);

  useEffect(
    function floodAnim() {
      if (phase !== "flood_down" && phase !== "flood_up") return;
      let raf = 0;
      const t0 = performance.now();
      const dur = phase === "flood_down" ? 2200 : 1800;
      function tick(now: number) {
        const u = Math.min(1, (now - t0) / dur);
        setFloodP(u);
        if (u < 1) raf = requestAnimationFrame(tick);
      }
      raf = requestAnimationFrame(tick);
      return function () {
        cancelAnimationFrame(raf);
      };
    },
    [phase]
  );

  const activeSide: Side = useMemo(
    function () {
      const mid = scrollY + viewportH * 0.42;
      let bestSide: Side = "center";
      let bestDist = 1e9;
      blocksRef.current.forEach(function (el) {
        if (!el) return;
        const r = el.getBoundingClientRect();
        const center = r.top + window.scrollY + r.height / 2;
        const dist = Math.abs(center - mid);
        const sideAttr = el.dataset.side;
        const side: Side =
          sideAttr === "left" || sideAttr === "right" || sideAttr === "center" ? sideAttr : "center";
        if (dist < bestDist) {
          bestDist = dist;
          bestSide = side;
        }
      });
      return bestSide;
    },
    [scrollY, viewportH]
  );

  let lightX = 50;
  let lightY = -25;
  let lightR = 380;

  if (phase === "dark") {
    lightY = -40;
    lightR = 120;
  } else if (phase === "flood_down") {
    lightX = 50;
    lightY = 5 + floodP * 85;
    lightR = 680 + floodP * 80;
  } else if (phase === "flood_up") {
    lightX = 50;
    lightY = 90 - floodP * 70;
    lightR = 600;
  } else {
    const denom = maxScroll > 0 ? maxScroll : 1;
    const progress = Math.min(1, scrollY / denom);
    lightY = 20 + progress * 62 + Math.sin(t * 0.15) * 3;
    const sideKey = String(activeSide || "center");
    if (sideKey === "left") {
      lightX = idle ? 20 : 26 + Math.sin(scrollY * 0.008) * 4;
    } else if (sideKey === "right") {
      lightX = idle ? 80 : 74 + Math.sin(scrollY * 0.008) * 4;
    } else {
      lightX = 50 + Math.sin(t * 0.12) * 8;
    }
    lightR = idle ? 360 : 400;
  }

  // Mirror neon path for Persian (RTL): left/right sides swap
  if (fa) {
    lightX = 100 - lightX;
  }

  const veil =
    phase === "dark" ? 0.96 : phase === "flood_down" ? 0.12 : phase === "flood_up" ? 0.28 : 0.48;

  const showCopy = phase !== "dark";
  const copyClass =
    phase === "dark"
      ? "text-white/0"
      : phase === "flood_down" || phase === "flood_up"
        ? "text-white"
        : "text-white/90";
  const mutedClass =
    phase === "dark"
      ? "text-white/0"
      : phase === "flood_down" || phase === "flood_up"
        ? "text-white/80"
        : "text-white/55";

  const blocksFa: Block[] = [
    {
      side: "left",
      title: "از نگرانی تا تصور بهتر",
      body: "علائم را به زبان خودت بنویس، اگر خواستی عکس بگیر، و در چند دقیقه ببین موضوع چقدر فوری به نظر می‌رسه. هدف اینه که با آرامش بیشتری بدونی قدم بعدی چیه؟",
    },
    {
      side: "right",
      title: "تبدیل اطلاعات پراکنده به گزارش منظم",
      body: "به‌جای یک متن درهم، محل درد، شدت، مدت و نشانه‌های همراه، کنار هم قرار می‌گیرند. این نظم بهت و بعداً به دندان‌پزشک کمک می‌کنه سریع‌تر اصل ماجرا رو متوجه بشید.",
    },
    {
      side: "left",
      title: "فهمیدن دلیل تشخیص",
      body: "فوریت، برداشت اولیه و گزینه‌های محتمل رو می‌بینی و در بخش «چرا این نتیجه؟» می‌خونی منطق تشخیص چی بوده. شفافیت اینجا بخشی از احترام به تو هستش.",
    },
    {
      side: "right",
      title: "برای زمانی که دسترسی به اطلاعات مناسب نداری",
      body: "وقتی نمی‌دونی باید الان اقدام کنی یا می‌تونی مدتی صبر کنی، داشتن یک راهنمای مرتب، بهتر از جست‌وجوی پراکنده در اینترنت هست. دنتیک برای همین لحظه‌ها ساخته شده.",
    },
    {
      side: "left",
      title: "خلاصهٔ پرونده‌ات را با دندان‌پزشک به اشتراک بذار",
      body: "می‌تونی یک لینک امن برای دندان‌پزشک بسازی، نسخهٔ چاپی پرونده ات رو بگیری، یا در صورت نیاز از فهرست کلینیک‌ها، برای هماهنگی بعدی استفاده کنی.",
    },
    {
      side: "right",
      title: "صادقانه بگم بهت محدودیت کجاست؟",
      body: "دنتیک تشخیص قطعی نمی‌ده و دارو تجویز نمی‌کنه. کمک می‌کنه بهتر آماده شی برای روند درمان. هرچی داده و بازخورد واقعی‌تر شه، راهنمایی هم دقیق‌تر می‌شه. تصمیم نهایی همیشه با معاینه حضوری است.",
    },
  ];

  const blocksEn: Block[] = [
    {
      side: "left",
      title: "From worry to a clearer vision",
      body: "Write your symptoms in your own words, add a photo if you want, and in a few minutes see how urgent it looks. The goal is to know your next step with a bit more calm.",
    },
    {
      side: "right",
      title: "Scattered details become an orderly report",
      body: "Instead of a messy paragraph, pain location, severity, duration, and related signs sit side by side. That order helps you, and later helps a dentist grasps the core story faster.",
    },
    {
      side: "left",
      title: "Understanding why this result",
      body: "You see urgency, a first reading of the problem, and likely options. In “Why this result?” you read the reasoning behind it. Clarity here is part of respecting you.",
    },
    {
      side: "right",
      title: "When you lack the right information",
      body: "When you cannot tell whether to act now or wait a while, a structured guide is better than scattered searches online. Dentiq is built for those moments.",
    },
    {
      side: "left",
      title: "Share your case summary with a dentist",
      body: "You can create a secure link for a dentist, get a printed copy, or use the clinic list when you need help with the next step.",
    },
    {
      side: "right",
      title: "Honestly, where are the limits?",
      body: "Dentiq does not give a final diagnosis and does not prescribe medicine. It helps you prepare for care. As real data and feedback grow, the guidance can get sharper. The final decision always rests with an in-person exam.",
    },
  ];

  const blocks = fa ? blocksFa : blocksEn;
  const faNums = ["۰۱", "۰۲", "۰۳", "۰۴", "۰۵", "۰۶"];
  const enNums = ["01", "02", "03", "04", "05", "06"];

  const spotlightBg =
    "radial-gradient(circle " +
    lightR +
    "px at " +
    lightX +
    "% " +
    lightY +
    "%, transparent 0%, transparent 28%, rgba(0,0,0," +
    veil * 0.5 +
    ") 55%, rgba(0,0,0," +
    Math.min(0.97, veil * 0.95) +
    ") 100%)";

  return (
    <div className="relative min-h-[400vh] overflow-x-hidden bg-[#03010a] text-white">
      <GalaxyBackground mode="stars" />
      <FloatingNeonTeeth />

      <div
        className="pointer-events-none fixed inset-0 z-20"
        style={{
          background: spotlightBg,
          transition: phase === "ready" ? "background 0.2s linear" : "background 0.05s linear",
        }}
      />

      {phase !== "dark" ? (
        <div
          className="pointer-events-none fixed z-30"
          style={{
            left: lightX + "%",
            top: lightY + "%",
            width: phase.indexOf("flood") === 0 ? 200 : 140,
            height: phase.indexOf("flood") === 0 ? 200 : 140,
            transform: "translate(-50%, -50%)",
            transition:
              phase === "ready" ? "left 0.35s ease-out, top 0.35s ease-out" : "left 0.08s linear, top 0.08s linear",
          }}
        >
          <div
            className="absolute inset-0 rounded-full"
            style={{
              background:
                "radial-gradient(circle, rgba(255,255,255,0.55) 0%, rgba(232,121,249,0.25) 32%, transparent 70%)",
              boxShadow: "0 0 36px 16px rgba(168,85,247,0.4), 0 0 80px 36px rgba(217,70,239,0.18)",
            }}
          />
          <div className="absolute left-1/2 top-1/2 h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-white shadow-[0_0_16px_6px_rgba(255,255,255,0.9)]" />
        </div>
      ) : null}

      <header className="relative z-40 mx-auto flex max-w-6xl items-center justify-between px-5 py-5">
        <div className="flex items-center gap-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-violet-400 to-fuchsia-500 text-[10px] font-bold">
            Dq
          </div>
          <span className={"text-lg font-semibold transition-colors duration-700 " + (showCopy ? "text-white" : "text-white/0")}>
            {fa ? "دنتیک" : "Dentiq"}
          </span>
        </div>
        <div className={"flex items-center gap-3 transition-opacity duration-700 " + (showCopy ? "opacity-100" : "opacity-0")}>
          <LanguageSwitcher />
          <Link
            href="/auth?mode=register"
            className="rounded-full bg-gradient-to-r from-violet-500 to-fuchsia-500 px-4 py-1.5 text-xs font-semibold"
          >
            {fa ? "شروع رایگان" : "Get started"}
          </Link>
          <Link href="/auth?mode=login" className="rounded-full border border-white/20 px-4 py-1.5 text-xs hover:bg-white/10">
            {fa ? "ورود" : "Sign in"}
          </Link>
        </div>
      </header>

      <section className="relative z-40 mx-auto flex min-h-[92vh] max-w-5xl flex-col items-center justify-center px-4">
        <div className="flex w-full items-center justify-center gap-1 sm:gap-6">
          <DamagedRobotTooth side="left" variant="help" fa={fa} />
          <div className="max-w-lg text-center">
            <p className={"text-[10px] uppercase tracking-[0.28em] transition-colors duration-700 " + mutedClass}>
              {fa ? "همراه شما پیش از تصمیم مراجعه به دندانپزشک" : "With you before you decide to see a dentist"}
            </p>
            <h1 className={"mt-3 text-3xl font-bold leading-[1.15] transition-colors duration-700 sm:text-5xl " + copyClass}>
              {fa ? "دندون درد داری و نمی‌دونی چقدر جدی هست؟" : "Got a toothache and not sure how serious it is?"}
            </h1>
            <p className={"mx-auto mt-4 max-w-md text-sm leading-relaxed transition-colors duration-700 sm:text-base " + mutedClass}>
              {fa
                ? "گاهی نمی‌دونی امشب باید به اورژانس بری یا می‌تونی تا فردا صبر کنی. دنتیک کمک می‌کنه علائم رو مرتب بنویسی، فوریت را بهتر ببینی و با دنتاک قدم بعدی رو بهتر انتخاب کنی. این ابزار جای دندان‌پزشک رو نمی‌گیره؛ فقط مسیر را واضح‌تر می‌کنه برات."
                : "Sometimes you cannot tell if you need urgent care tonight or can wait until tomorrow. Dentiq helps you organize symptoms, see urgency more clearly, and pick a next step with Dentalk. It does not replace a dentist. It just makes the path clearer for you."}
            </p>
          </div>
          <DamagedRobotTooth side="right" variant="cry" fa={fa} />
        </div>
      </section>

      <div className="relative z-40 mx-auto max-w-6xl space-y-52 px-6 pb-48 pt-8">
        {blocks.map(function renderBlock(b, i) {
          const bright = phase === "ready" && idle && activeSide === b.side;
          return (
            <article
              key={b.title}
              ref={function (el) {
                blocksRef.current[i] = el;
              }}
              data-side={b.side}
              className={
                "max-w-md transition-all duration-500 " +
                (b.side === "left" ? "me-auto text-start " : "ms-auto text-start ") +
                (showCopy ? "opacity-100" : "opacity-0")
              }
              style={{
                filter: bright ? "brightness(1.25)" : phase === "ready" ? "brightness(0.72)" : "none",
              }}
            >
              <p className="text-[10px] uppercase tracking-[0.2em] text-fuchsia-300/70">
                {fa ? faNums[i] : enNums[i]}
              </p>
              <h2 className="mt-2 text-xl font-semibold text-white">{b.title}</h2>
              <p className="mt-3 text-sm leading-7 text-white/60">{b.body}</p>
              <div className="mt-4 h-px w-16 bg-gradient-to-r from-violet-400/80 to-transparent" />
            </article>
          );
        })}

        <section
          ref={function (el) {
            blocksRef.current[blocks.length] = el;
          }}
          data-side="center"
          className={
            "mx-auto max-w-2xl pt-44 pb-16 transition-opacity duration-700 " + (showCopy ? "opacity-100" : "opacity-0")
          }
        >
          <DentalkMark fa={fa} />
        </section>

        <div
          className={
            "mx-auto max-w-xl pt-56 text-center transition-colors duration-700 " + (showCopy ? "opacity-100" : "opacity-0")
          }
        >
          {fa ? (
            <div className="space-y-1">
              <p className={"text-sm leading-snug " + mutedClass}>
                هرچی می‌خونی راهنماست، نه حکم نهایی.
              </p>
              <p className={"text-[13px] leading-snug " + mutedClass}>
                تشخیص و درمان درست فقط با معاینهٔ حضوری ممکنه.
              </p>
              <p className={"text-xs leading-snug " + mutedClass}>
                ایده، طراحی و توسعه ی کل اپلیکیشن توسط زهرا علاءالدینی.
              </p>
            </div>
          ) : (
            <div className="space-y-1">
              <p className={"text-sm leading-snug " + mutedClass}>
                Whatever you read here is guidance, not a final verdict.
              </p>
              <p className={"text-[13px] leading-snug " + mutedClass}>
                Sound diagnosis and treatment are only possible with an in-person exam.
              </p>
              <p className={"text-xs leading-snug " + mutedClass}>
                Idea, design, and full development of the entire application by Zahra Alaeddini.
              </p>
            </div>
          )}
          <div className="h-[12rem]" aria-hidden />
        </div>
      </div>

      <style
        dangerouslySetInnerHTML={{
          __html:
            "@keyframes floatTooth {" +
            "0%, 100% { transform: translate(0, 0); opacity: 0.18; }" +
            "33% { transform: translate(6px, -14px); opacity: 0.26; }" +
            "66% { transform: translate(-5px, -8px); opacity: 0.22; }" +
            "}",
        }}
      />
    </div>
  );
}

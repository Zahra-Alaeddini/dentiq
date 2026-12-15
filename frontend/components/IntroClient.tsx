"use client";

/**
 * Visual effects only for introduction. No routing.
 */

import { useEffect, useState } from "react";

export function IntroClient() {
  const [flash, setFlash] = useState({ x: 20, y: 30 });
  const [phase, setPhase] = useState<"dark" | "flash" | "orb">("dark");
  const [orb, setOrb] = useState({ x: 30, y: 40 });

  useEffect(() => {
    const t1 = setTimeout(() => setPhase("flash"), 400);
    const t2 = setTimeout(() => setPhase("orb"), 3000);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
    };
  }, []);

  useEffect(() => {
    if (phase !== "flash") return;
    let u = 0;
    let id = 0;
    const step = () => {
      u += 0.02;
      if (u > 1) return;
      setFlash({ x: 10 + u * 80, y: 20 + Math.sin(u * Math.PI) * 40 });
      id = requestAnimationFrame(step);
    };
    id = requestAnimationFrame(step);
    return () => cancelAnimationFrame(id);
  }, [phase]);

  useEffect(() => {
    if (phase !== "orb") return;
    let t = 0;
    let id = 0;
    const step = () => {
      t += 0.016;
      setOrb({
        x: 50 + Math.sin(t * 0.4) * 35,
        y: 35 + Math.cos(t * 0.3) * 20,
      });
      id = requestAnimationFrame(step);
    };
    id = requestAnimationFrame(step);
    return () => cancelAnimationFrame(id);
  }, [phase]);

  const light = phase === "flash" ? flash : orb;
  const veil = phase === "dark" ? 0.95 : phase === "flash" ? 0.85 : 0.45;

  return (
    <>
      <div
        className="pointer-events-none absolute inset-0 z-20"
        style={{
          background: `radial-gradient(circle 190px at ${light.x}% ${light.y}%, transparent 0%, transparent 35%, rgba(0,0,0,${veil}) 70%, rgba(0,0,0,0.95) 100%)`,
        }}
      />
      {phase === "orb" && (
        <div
          className="pointer-events-none absolute z-30 h-14 w-14 rounded-full"
          style={{
            left: `${orb.x}%`,
            top: `${orb.y}%`,
            transform: "translate(-50%, -50%)",
            background:
              "radial-gradient(circle, rgba(232,121,249,0.9) 0%, rgba(139,92,246,0.4) 45%, transparent 70%)",
            boxShadow: "0 0 40px 12px rgba(168,85,247,0.5)",
          }}
        />
      )}

      {/* Teeth */}
      <div className="pointer-events-none absolute bottom-4 left-0 right-0 z-10 flex justify-center gap-12">
        <div className="relative" style={{ animation: "lookUp 2.2s ease-in-out infinite" }}>
          {[0, 1].map((i) => (
            <span
              key={i}
              className="absolute left-1/2 z-10 -translate-x-1/2 rounded-full border border-fuchsia-300/50 bg-fuchsia-950/90 px-2 py-0.5 text-[10px] font-bold text-fuchsia-100"
              style={{
                top: "30%",
                animation: `helpPop 2.2s ease-out ${i * 1.1}s infinite`,
              }}
            >
              HELP!
            </span>
          ))}
          <ToothSvg cracked />
        </div>
        <div className="relative" style={{ animation: "sob 1.5s ease-in-out infinite" }}>
          <ToothSvg bandage />
          {[0, 1, 2].map((i) => (
            <span
              key={i}
              className="absolute left-1/2 h-2 w-1.5 -translate-x-1/2 rounded-full bg-sky-300"
              style={{
                top: "36%",
                marginLeft: (i - 1) * 8,
                animation: `tear 1.8s ease-in ${i * 0.45}s infinite`,
                boxShadow: "0 0 6px #38bdf8",
              }}
            />
          ))}
        </div>
      </div>

      <style
        dangerouslySetInnerHTML={{
          __html: `
        @keyframes lookUp {
          0%,100% { transform: translateY(0) rotate(-3deg); }
          50% { transform: translateY(-12px) rotate(4deg); }
        }
        @keyframes sob {
          0%,100% { transform: rotate(0); }
          30% { transform: rotate(-6deg) translateY(2px); }
          60% { transform: rotate(5deg); }
        }
        @keyframes helpPop {
          0% { opacity: 0; transform: translate(-50%, 6px) scale(0.6); }
          20% { opacity: 1; transform: translate(-50%, -8px) scale(1); }
          100% { opacity: 0; transform: translate(-50%, -28px) scale(0.9); }
        }
        @keyframes tear {
          0% { opacity: 0; transform: translateY(0); }
          20% { opacity: 1; }
          100% { opacity: 0; transform: translateY(28px); }
        }
      `,
        }}
      />
    </>
  );
}

function ToothSvg({ cracked, bandage }: { cracked?: boolean; bandage?: boolean }) {
  return (
    <svg viewBox="0 0 80 100" className="h-24 w-20" style={{ filter: "drop-shadow(0 0 8px #a855f7)" }}>
      <path
        d="M20 28 C18 12 30 4 40 4 C50 4 62 12 60 28 L58 72 C57 88 48 96 40 96 C32 96 23 88 22 72 Z"
        fill="none"
        stroke={cracked ? "#e879f9" : "#c4b5fd"}
        strokeWidth="2.2"
      />
      {cracked && (
        <>
          <path d="M40 18 L36 55 L42 70" fill="none" stroke="#f0abfc" strokeWidth="1.5" />
          <ellipse cx="42" cy="52" rx="6" ry="8" fill="#4c1d95" stroke="#c084fc" />
          <ellipse cx="40" cy="62" rx="5" ry="3" fill="#2e1065" stroke="#f0abfc" />
        </>
      )}
      {bandage && (
        <>
          <rect x="28" y="36" width="24" height="12" rx="2" fill="#a78bfa" transform="rotate(-10 40 42)" />
          <path d="M28 30 Q32 34 36 30" fill="none" stroke="#e9d5ff" strokeWidth="1.6" />
          <path d="M44 30 Q48 34 52 30" fill="none" stroke="#e9d5ff" strokeWidth="1.6" />
        </>
      )}
    </svg>
  );
}

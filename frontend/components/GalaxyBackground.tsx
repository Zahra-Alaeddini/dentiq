"use client";

import { useEffect, useRef } from "react";

type Props = {
  /** "app" = tooth neon halos; "stars" = starfield only (intro) */
  mode?: "app" | "stars";
};

export function GalaxyBackground({ mode = "app" }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const showTeeth = mode === "app";

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let raf = 0;
    let w = 0;
    let h = 0;
    let t = 0;

    type Dot = { x: number; y: number; z: number; r: number; blue: boolean };
    type Halo = { x: number; y: number; scale: number; birth: number; life: number; rot: number };

    let dots: Dot[] = [];
    let halos: Halo[] = [];
    let nextSpawn = 0;

    function resize() {
      w = canvas!.width = window.innerWidth;
      h = canvas!.height = window.innerHeight;
      const n = Math.min(showTeeth ? 180 : 90, Math.floor((w * h) / 12000));
      dots = Array.from({ length: n }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        z: 0.35 + Math.random() * 0.65,
        r: 0.6 + Math.random() * 1.8,
        blue: Math.random() > 0.4,
      }));
    }

    function toothPath(cx: number, cy: number, s: number, rot: number) {
      ctx!.save();
      ctx!.translate(cx, cy);
      ctx!.rotate(rot);
      ctx!.scale(s, s);
      ctx!.beginPath();
      ctx!.moveTo(0, -28);
      ctx!.bezierCurveTo(14, -28, 20, -18, 20, -6);
      ctx!.bezierCurveTo(20, 8, 16, 22, 10, 34);
      ctx!.bezierCurveTo(6, 42, 4, 42, 2, 34);
      ctx!.bezierCurveTo(0, 26, 0, 26, -2, 34);
      ctx!.bezierCurveTo(-4, 42, -6, 42, -10, 34);
      ctx!.bezierCurveTo(-16, 22, -20, 8, -20, -6);
      ctx!.bezierCurveTo(-20, -18, -14, -28, 0, -28);
      ctx!.closePath();
      ctx!.restore();
    }

    function frame(now: number) {
      t = now * 0.001;
      ctx!.clearRect(0, 0, w, h);

      const bg = ctx!.createRadialGradient(
        w * 0.5,
        h * 0.35,
        0,
        w * 0.5,
        h * 0.5,
        Math.max(w, h) * 0.8
      );
      bg.addColorStop(0, "rgba(48,24,88,0.55)");
      bg.addColorStop(0.5, "rgba(16,8,36,0.25)");
      bg.addColorStop(1, "rgba(0,0,0,0)");
      ctx!.fillStyle = bg;
      ctx!.fillRect(0, 0, w, h);

      for (const d of dots) {
        const tw = 0.4 + 0.6 * Math.sin(t * (1.3 + d.z) + d.x * 0.01);
        const a = (0.35 + 0.6 * tw) * d.z;
        ctx!.beginPath();
        ctx!.fillStyle = d.blue
          ? `rgba(170,210,255,${a})`
          : `rgba(230,190,255,${a})`;
        ctx!.arc(d.x, d.y, d.r * d.z, 0, Math.PI * 2);
        ctx!.fill();
      }

      if (showTeeth) {
        if (now > nextSpawn && halos.length < 6) {
          halos.push({
            x: w * (0.1 + Math.random() * 0.8),
            y: h * (0.1 + Math.random() * 0.8),
            scale: 0.85 + Math.random() * 1.1,
            birth: now,
            life: 2400 + Math.random() * 2000,
            rot: Math.random() * Math.PI * 2,
          });
          nextSpawn = now + 700 + Math.random() * 1200;
        }

        const still: Halo[] = [];
        for (const halo of halos) {
          const age = now - halo.birth;
          if (age > halo.life) continue;
          still.push(halo);
          const u = age / halo.life;
          let alpha = 0;
          if (u < 0.1) alpha = u / 0.1;
          else if (u < 0.4) alpha = 1;
          else alpha = 1 - (u - 0.4) / 0.6;
          alpha = Math.max(0, Math.min(1, alpha));
          const s = halo.scale * (0.9 + 0.15 * Math.sin(u * Math.PI));
          ctx!.save();
          ctx!.strokeStyle = `rgba(210,150,255,${0.95 * alpha})`;
          ctx!.lineWidth = 2.2;
          ctx!.shadowColor = "rgba(180,100,255,1)";
          ctx!.shadowBlur = 28;
          toothPath(halo.x, halo.y, s, halo.rot);
          ctx!.stroke();
          ctx!.fillStyle = `rgba(168,85,247,${0.2 * alpha})`;
          toothPath(halo.x, halo.y, s, halo.rot);
          ctx!.fill();
          ctx!.restore();
        }
        halos = still;
      }

      raf = requestAnimationFrame(frame);
    }

    resize();
    nextSpawn = performance.now() + 300;
    raf = requestAnimationFrame(frame);
    window.addEventListener("resize", resize);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
    };
  }, [showTeeth]);

  return (
    <canvas
      ref={ref}
      className="pointer-events-none fixed inset-0 z-0 h-full w-full"
      style={{ background: "transparent" }}
      aria-hidden
    />
  );
}

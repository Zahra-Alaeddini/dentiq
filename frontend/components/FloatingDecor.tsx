"use client";

import type { CSSProperties } from "react";

/** Static purple mesh stays in CSS; these are the physical floating bodies. */
export function FloatingDecor() {
  return (
    <div className="float-stage pointer-events-none" aria-hidden>
      {/* Soft glass orbs */}
      <div
        className="float-orb"
        style={
          {
            ["--size" as string]: "160px",
            ["--dur" as string]: "12s",
            ["--delay" as string]: "0s",
            top: "8%",
            left: "6%",
          } as CSSProperties
        }
      />
      <div
        className="float-orb"
        style={
          {
            ["--size" as string]: "100px",
            ["--dur" as string]: "10s",
            ["--delay" as string]: "1.5s",
            top: "62%",
            right: "8%",
          } as CSSProperties
        }
      />

      {/* Neon rings */}
      <div
        className="float-ring"
        style={
          {
            ["--size" as string]: "130px",
            ["--dur" as string]: "14s",
            ["--delay" as string]: "0.8s",
            top: "22%",
            right: "12%",
          } as CSSProperties
        }
      />
      <div
        className="float-ring"
        style={
          {
            ["--size" as string]: "70px",
            ["--dur" as string]: "11s",
            ["--delay" as string]: "2s",
            bottom: "18%",
            left: "14%",
          } as CSSProperties
        }
      />

      {/* Tooth shapes */}
      <Tooth
        style={
          {
            ["--size" as string]: "78px",
            ["--dur" as string]: "9s",
            ["--delay" as string]: "0.3s",
            ["--rot" as string]: "-12deg",
            top: "14%",
            right: "18%",
          } as CSSProperties
        }
      />
      <Tooth
        style={
          {
            ["--size" as string]: "56px",
            ["--dur" as string]: "11s",
            ["--delay" as string]: "1.2s",
            ["--rot" as string]: "10deg",
            top: "48%",
            left: "8%",
          } as CSSProperties
        }
      />
      <Tooth
        style={
          {
            ["--size" as string]: "64px",
            ["--dur" as string]: "10s",
            ["--delay" as string]: "2.4s",
            ["--rot" as string]: "-6deg",
            bottom: "12%",
            right: "22%",
          } as CSSProperties
        }
      />
    </div>
  );
}

function Tooth({ style }: { style?: CSSProperties }) {
  return (
    <div className="float-tooth" style={style}>
      <svg viewBox="0 0 80 100" fill="none" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <linearGradient id="toothFill" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#e9d5ff" stopOpacity="0.95" />
            <stop offset="45%" stopColor="#c084fc" stopOpacity="0.85" />
            <stop offset="100%" stopColor="#7c3aed" stopOpacity="0.75" />
          </linearGradient>
          <linearGradient id="toothEdge" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#f5f3ff" stopOpacity="0.9" />
            <stop offset="100%" stopColor="#a855f7" stopOpacity="0.5" />
          </linearGradient>
        </defs>
        {/* Crown + roots — simplified clinical tooth silhouette */}
        <path
          d="M28 12c-8 0-16 7-16 18 0 14 6 30 8 44 1.2 8 4 14 8 14 3 0 5.5-4 7-10 1.2-5 2.2-12 5-12s3.8 7 5 12c1.5 6 4 10 7 10 4 0 6.8-6 8-14 2-14 8-30 8-44 0-11-8-18-16-18-5 0-9 2.5-12 7-3-4.5-7-7-12-7z"
          fill="url(#toothFill)"
          stroke="url(#toothEdge)"
          strokeWidth="1.4"
        />
        <path
          d="M32 22c2-1 6-1 8 0 2 1 3 3 2 5-1 1.5-4 2-6 2s-5-.5-6-2c-1-2 0-4 2-5z"
          fill="rgba(255,255,255,0.35)"
        />
      </svg>
    </div>
  );
}

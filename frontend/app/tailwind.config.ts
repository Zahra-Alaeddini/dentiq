import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        void: "#07050f",
        ink: "#0c0814",
        surface: {
          DEFAULT: "#12101c",
          raised: "#1a1528",
          hover: "#221c32",
        },
        line: "rgba(168,85,247,0.16)",
        "line-strong": "rgba(192,132,252,0.35)",
        mist: "#c4b5fd",
        snow: "#f5f3ff",
        accent: {
          DEFAULT: "#c084fc",
          dim: "#a78bfa",
          neon: "#a855f7",
          glow: "#d946ef",
        },
        urgency: {
          routine: "#34d399",
          soon: "#fbbf24",
          urgent: "#fb923c",
          emergency: "#f87171",
        },
      },
      fontFamily: {
        sans: [
          "Inter",
          "Vazirmatn",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "sans-serif",
        ],
      },
      fontSize: {
        "2xs": ["0.65rem", { lineHeight: "1rem" }],
      },
      letterSpacing: {
        tighter: "-0.04em",
        tight: "-0.02em",
      },
      boxShadow: {
        glow: "0 0 40px rgba(168,85,247,0.18)",
        card: "0 0 0 1px rgba(168,85,247,0.18), 0 0 32px rgba(168,85,247,0.08), 0 20px 50px rgba(0,0,0,0.5)",
        neon: "0 0 20px rgba(168,85,247,0.45), 0 0 60px rgba(217,70,239,0.15)",
      },
      animation: {
        "fade-in": "fadeIn 0.6s ease-out forwards",
        "fade-up": "fadeUp 0.7s ease-out forwards",
        "pulse-soft": "pulseSoft 3s ease-in-out infinite",
      },
      keyframes: {
        fadeIn: {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" },
        },
        fadeUp: {
          "0%": { opacity: "0", transform: "translateY(16px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        pulseSoft: {
          "0%, 100%": { opacity: "0.4" },
          "50%": { opacity: "0.8" },
        },
      },
    },
  },
  plugins: [],
};

export default config;

import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        void: "#000000",
        ink: "#0a0a0a",
        surface: {
          DEFAULT: "#111111",
          raised: "#161616",
          hover: "#1c1c1c",
        },
        line: "rgba(255,255,255,0.08)",
        "line-strong": "rgba(255,255,255,0.14)",
        mist: "#a1a1aa",
        snow: "#fafafa",
        accent: {
          DEFAULT: "#e8e8e8",
          dim: "#71717a",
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
        glow: "0 0 40px rgba(255,255,255,0.04)",
        card: "0 0 0 1px rgba(255,255,255,0.06), 0 20px 50px rgba(0,0,0,0.5)",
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

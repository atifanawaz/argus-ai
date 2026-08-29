import type { Config } from "tailwindcss";

/**
 * Argus design tokens.
 *
 * Color is the information system, not decoration: `agent.*` colors are a
 * fixed identity per agent, used consistently for that agent's prefix bar
 * in the live thought stream and its status dot everywhere else in the UI —
 * the same way a multiplexed terminal color-codes concurrent processes.
 * `signal.*` colors follow real monitoring conventions (amber=warning,
 * red=error/critical, cyan=verified, green=resolved) so the palette reads
 * correctly to anyone who has used Grafana or Datadog, rather than an
 * arbitrary brand palette applied to a monitoring tool.
 */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0B0E14",
        surface: "#12151F",
        "surface-elevated": "#171B27",
        border: "#242938",
        "border-subtle": "#1A1E2B",
        text: "#E5E8F0",
        "text-muted": "#8890A6",
        "text-faint": "#565D72",

        agent: {
          orchestrator: "#9B8CF2",
          log: "#4FD1C5",
          metrics: "#F5A623",
          trace: "#5B9DF5",
          skeptic: "#EF5A5A",
          synthesizer: "#6FCF97",
        },

        signal: {
          warning: "#F5A623",
          critical: "#EF5A5A",
          verified: "#4FD1C5",
          resolved: "#6FCF97",
          neutral: "#8890A6",
        },
      },
      fontFamily: {
        display: ["'Space Grotesk'", "sans-serif"],
        body: ["'Inter'", "sans-serif"],
        mono: ["'JetBrains Mono'", "monospace"],
      },
      boxShadow: {
        glow: "0 0 0 1px rgba(155, 140, 242, 0.15), 0 0 24px rgba(155, 140, 242, 0.08)",
      },
      animation: {
        "pulse-slow": "pulse 2.4s cubic-bezier(0.4, 0, 0.6, 1) infinite",
        "slide-in": "slide-in 0.25s ease-out",
      },
      keyframes: {
        "slide-in": {
          "0%": { opacity: "0", transform: "translateY(4px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
      },
    },
  },
  plugins: [],
} satisfies Config;
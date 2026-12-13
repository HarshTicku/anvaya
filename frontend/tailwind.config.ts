import type { Config } from "tailwindcss";

/**
 * Light and dark themes (see app/globals.css and docs in frontend/README.md).
 *
 * Colours that change with the theme are CSS variables holding "R G B" channels, so opacity modifiers
 * (`bg-white/70`, `text-ink/60`) keep working. Existing class names keep their meaning:
 *   bg-white   = a raised surface (white by day, deep green-grey by night)
 *   text-ink   = main text (ink by day, near-white by night)
 *   zinc-*     = neutrals, mirrored at night so `text-zinc-500` stays "secondary text"
 *   *-50..200  = soft tints (dark tints at night); *-600..900 = coloured text (lighter at night)
 * Some colours never change: lime (brand 300/DEFAULT/500), the saturated reds/ambers, `text-white`,
 * and `bg-ink` (always a dark card; slightly lifted at night).
 */
const v = (name: string) => `rgb(var(--c-${name}) / <alpha-value>)`;
const scale = (name: string, steps: (number | string)[]) =>
  Object.fromEntries(steps.map((s) => [s, v(`${name}-${s}`)]));

const config: Config = {
  darkMode: "class",
  content: [
    "./pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "var(--font-jakarta)", "ui-sans-serif", "-apple-system", "BlinkMacSystemFont", "\"Segoe UI\"",
          "\"Noto Sans Devanagari\"", "\"Noto Sans Tamil\"", "\"Helvetica Neue\"", "Arial", "sans-serif",
        ],
      },
      colors: {
        white: v("white"),
        paper: v("paper"), // the app's background
        panel: { DEFAULT: v("panel"), 2: v("panel-2") }, // modal and inset backgrounds
        line: v("line"), // hairlines and dividers
        zinc: scale("zinc", [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950]),
        red: { ...scale("red", [50, 100, 200, 600, 700, 800, 900]), 300: "#fca5a5", 400: "#f87171", 500: "#ef4444" },
        amber: { ...scale("amber", [50, 100, 200, 600, 700, 800]), 300: "#fcd34d", 400: "#fbbf24", 500: "#f59e0b" },
        emerald: { ...scale("emerald", [50, 100, 600, 700]), 400: "#34d399", 500: "#10b981" },
        // Fresh lime: the one brand colour. Used for active states, highlights and good news.
        brand: {
          ...scale("brand", [50, 100, 200, 600, 700]),
          300: "#b4e26f",
          DEFAULT: "#8fd14f",
          500: "#76bd34",
        },
        // Main text colour (and ink outlines). Backgrounds use the fixed `bg-ink` below.
        ink: { DEFAULT: v("ink"), 800: v("ink-800"), 700: v("ink-700"), 600: v("ink-600") },
        canvas: v("canvas"),
        // Kept for older screens (call, report, live): now the same green family.
        accent: { DEFAULT: v("accent"), hover: v("accent-hover"), soft: v("accent-soft"), ink: v("accent-ink") },
      },
      // Text on dark cards and red/lime buttons is always white.
      textColor: { white: "rgb(255 255 255 / <alpha-value>)" },
      // Deep green-charcoal for dark cards, overlays and primary buttons, in both themes.
      backgroundColor: { ink: { DEFAULT: v("inkbg"), 800: v("inkbg-800"), 700: v("inkbg-700"), 600: v("inkbg-600") } },
      boxShadowColor: { ink: "rgb(31 42 34 / <alpha-value>)" },
      // Height breakpoints: laptop browser windows are often only ~700-800 px tall.
      screens: { short: { raw: "(max-height: 820px)" }, tiny: { raw: "(max-height: 740px)" } },
      borderRadius: { "4xl": "2rem" },
      boxShadow: {
        soft: "var(--shadow-soft)",
        lift: "var(--shadow-lift)",
        glow: "0 0 0 4px rgba(143,209,79,0.25)",
      },
      letterSpacing: { label: "0.06em" },
      keyframes: {
        float: { "0%,100%": { transform: "translateY(0)" }, "50%": { transform: "translateY(-8px)" } },
        ping2: { "0%": { transform: "scale(1)", opacity: "0.6" }, "100%": { transform: "scale(2.2)", opacity: "0" } },
        marquee: { from: { transform: "translateX(0)" }, to: { transform: "translateX(-50%)" } },
        beam: { "0%": { transform: "translateX(-100%)" }, "100%": { transform: "translateX(400%)" } },
        dash: { to: { strokeDashoffset: "-24" } },
        shine: { "0%": { transform: "translateX(-150%) skewX(-20deg)" }, "55%,100%": { transform: "translateX(350%) skewX(-20deg)" } },
        eq: { "0%,100%": { transform: "scaleY(0.25)" }, "50%": { transform: "scaleY(1)" } },
        drift: {
          "0%,100%": { transform: "translate(0,0) scale(1)" },
          "33%": { transform: "translate(40px,-30px) scale(1.12)" },
          "66%": { transform: "translate(-30px,25px) scale(0.92)" },
        },
      },
      animation: {
        float: "float 6s ease-in-out infinite",
        "float-slow": "float 8s ease-in-out infinite",
        ping2: "ping2 1.8s cubic-bezier(0,0,0.2,1) infinite",
        marquee: "marquee 45s linear infinite",
        beam: "beam 1.3s linear infinite",
        dash: "dash 0.9s linear infinite",
        "marquee-rev": "marquee 55s linear infinite reverse",
        shine: "shine 4s ease-in-out infinite",
        eq: "eq 0.9s ease-in-out infinite",
        drift: "drift 18s ease-in-out infinite",
        "drift-slow": "drift 26s ease-in-out infinite reverse",
      },
    },
  },
  plugins: [],
};
export default config;

import type { Config } from "tailwindcss";

const config: Config = {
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
        // Fresh lime: the one brand colour. Used for active states, highlights and good news.
        brand: {
          50: "#f5fbec",
          100: "#e8f6d2",
          200: "#d2eea6",
          300: "#b4e26f",
          DEFAULT: "#8fd14f",
          500: "#76bd34",
          600: "#5c9a22",
          700: "#467519",
        },
        // Deep green-charcoal for dark cards and primary buttons.
        ink: {
          DEFAULT: "#1f2a22",
          800: "#2b382f",
          700: "#3a4a3e",
          600: "#536457",
        },
        canvas: "#eef1ec",
        // Kept for older screens (call, report, live): now the same green family.
        accent: {
          DEFAULT: "#5c9a22",
          hover: "#467519",
          soft: "#e8f6d2",
          ink: "#2b382f",
        },
      },
      // Height breakpoints: laptop browser windows are often only ~700-800 px tall.
      screens: { short: { raw: "(max-height: 820px)" }, tiny: { raw: "(max-height: 740px)" } },
      borderRadius: { "4xl": "2rem" },
      boxShadow: {
        soft: "0 1px 2px rgba(31,42,34,0.04), 0 8px 24px -12px rgba(31,42,34,0.12)",
        lift: "0 2px 4px rgba(31,42,34,0.05), 0 18px 40px -16px rgba(31,42,34,0.22)",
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

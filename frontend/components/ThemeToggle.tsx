"use client";
import { motion } from "framer-motion";
import { useId } from "react";
import { useTheme } from "@/lib/theme";

/** Sun by day, moon by night. The sun's disc shrinks into a crescent and its rays fold away.
 *  `tone="onLime"` is for the lime rail (ink on lime); `tone="plain"` for ordinary surfaces. */
export default function ThemeToggle({ tone = "plain", className = "", label = false }:
  { tone?: "plain" | "onLime"; className?: string; label?: boolean }) {
  const { theme, toggle } = useTheme();
  const mask = `moon-${useId().replace(/:/g, "")}`;
  const night = theme === "dark";
  const next = night ? "day" : "night";
  const ease = [0.65, 0, 0.35, 1] as const;

  return (
    <button type="button"
      onClick={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        toggle({ x: r.left + r.width / 2, y: r.top + r.height / 2 });
      }}
      aria-label={`Switch to ${next} theme`} title={`Switch to ${next} theme`}
      className={`group flex shrink-0 flex-col items-center gap-1 ${className}`}>
      <span className={`relative grid h-10 w-10 place-items-center rounded-full transition-[transform,background-color] duration-300 group-hover:scale-105 group-active:scale-95 ${
        tone === "onLime"
          ? "bg-ink/10 text-ink group-hover:bg-ink/15 dark:bg-white/[0.06] dark:text-brand dark:group-hover:bg-white/10"
          : "bg-zinc-100 text-ink group-hover:bg-zinc-200 dark:text-brand"}`}>
        <svg viewBox="0 0 24 24" width={20} height={20} aria-hidden className="overflow-visible">
          <mask id={mask}>
            <rect x="-4" y="-4" width="32" height="32" fill="white" />
            <motion.circle r="6" fill="black" initial={false}
              animate={night ? { cx: 16.5, cy: 8 } : { cx: 30, cy: -6 }} transition={{ duration: 0.6, ease }} />
          </mask>
          <motion.circle cx="12" cy="12" fill="currentColor" mask={`url(#${mask})`} initial={false}
            animate={{ r: night ? 8 : 4.6 }} transition={{ duration: 0.6, ease }} />
          <motion.g stroke="currentColor" strokeWidth={2} strokeLinecap="round" initial={false}
            animate={night ? { opacity: 0, rotate: -45, scale: 0.5 } : { opacity: 1, rotate: 0, scale: 1 }}
            transition={{ duration: 0.5, ease }} style={{ originX: "12px", originY: "12px" }}>
            {[0, 45, 90, 135, 180, 225, 270, 315].map((a) => (
              <line key={a} x1="12" y1="2.2" x2="12" y2="4.2" transform={`rotate(${a} 12 12)`} />
            ))}
          </motion.g>
        </svg>
      </span>
      {label && (
        <span className={`text-[10.5px] font-semibold ${tone === "onLime" ? "text-ink/70 group-hover:text-ink dark:text-white/55 dark:group-hover:text-white" : "text-zinc-500"}`}>
          {night ? "Night" : "Day"}
        </span>
      )}
    </button>
  );
}

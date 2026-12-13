"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { useApp } from "@/lib/store";
import PetalVoice from "@/components/voice/PetalVoice";
import ThemeToggle from "@/components/ThemeToggle";

type Item = { href: string; label: string; icon: JSX.Element; badge?: "alerts" };

const ICON = {
  home: (
    <svg viewBox="0 0 24 24" width={20} height={20} fill="currentColor" aria-hidden>
      <path d="M11.3 3.3a1 1 0 0 1 1.4 0l8 7.4A1 1 0 0 1 20 12.4h-1.5V19a2 2 0 0 1-2 2H14v-5a2 2 0 0 0-4 0v5H7.5a2 2 0 0 1-2-2v-6.6H4a1 1 0 0 1-.7-1.7z" />
    </svg>
  ),
  dashboard: (
    <svg viewBox="0 0 24 24" width={20} height={20} fill="currentColor" aria-hidden>
      <rect x="3" y="3" width="8" height="10" rx="2.5" /><rect x="13" y="3" width="8" height="6" rx="2.5" />
      <rect x="13" y="11" width="8" height="10" rx="2.5" /><rect x="3" y="15" width="8" height="6" rx="2.5" />
    </svg>
  ),
  alerts: (
    <svg viewBox="0 0 24 24" width={20} height={20} fill="currentColor" aria-hidden>
      <path d="M12 2.5a6.5 6.5 0 0 0-6.5 6.5v3.6l-1.6 2.9A1 1 0 0 0 4.8 17h14.4a1 1 0 0 0 .9-1.5l-1.6-2.9V9A6.5 6.5 0 0 0 12 2.5Z" />
      <path d="M9.2 18.5a2.9 2.9 0 0 0 5.6 0z" />
    </svg>
  ),
  health: (
    <svg viewBox="0 0 24 24" width={20} height={20} fill="currentColor" aria-hidden>
      <path d="M12 20.5s-8.5-4.9-8.5-11A4.8 4.8 0 0 1 12 6.6a4.8 4.8 0 0 1 8.5 2.9c0 6.1-8.5 11-8.5 11Z" />
      <path d="M5.5 12h3l1.4-2.5 2.2 5 1.6-2.5h4.8" fill="none" stroke="#8fd14f" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  ),
  calls: (
    <svg viewBox="0 0 24 24" width={20} height={20} fill="currentColor" aria-hidden>
      <path d="M5 3.5h3.6a1 1 0 0 1 .9.6l1.6 3.9a1 1 0 0 1-.4 1.2l-2 1.3a11.5 11.5 0 0 0 4.8 4.8l1.3-2a1 1 0 0 1 1.2-.4l3.9 1.6a1 1 0 0 1 .6.9V19a1.5 1.5 0 0 1-1.5 1.5A16.5 16.5 0 0 1 3.5 5 1.5 1.5 0 0 1 5 3.5Z" />
    </svg>
  ),
  flow: (
    <svg viewBox="0 0 24 24" width={20} height={20} fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" aria-hidden>
      <rect x="3" y="3.5" width="7" height="5" rx="1.8" fill="currentColor" stroke="none" />
      <rect x="14" y="15.5" width="7" height="5" rx="1.8" fill="currentColor" stroke="none" />
      <path d="M6.5 8.5v4a3 3 0 0 0 3 3H14" />
      <circle cx="17.5" cy="6" r="2.5" fill="currentColor" stroke="none" />
      <path d="M10 6h5" />
    </svg>
  ),
};

const ITEMS: Item[] = [
  { href: "/home", label: "Home", icon: ICON.home },
  { href: "/dashboard", label: "Dashboard", icon: ICON.dashboard },
  { href: "/alerts", label: "Alerts", icon: ICON.alerts, badge: "alerts" },
  { href: "/health", label: "Health", icon: ICON.health },
  { href: "/calls", label: "Calls", icon: ICON.calls },
  { href: "/how-it-works", label: "How it works", icon: ICON.flow },
];

export function Logo({ className = "" }: { className?: string }) {
  // Four petals: the patient, the family, the doctor and Anvaya, joined in the middle ("anvaya" = connection).
  return (
    <svg viewBox="0 0 32 32" width={30} height={30} className={className} aria-hidden>
      <g fill="currentColor">
        <rect x="12" y="2" width="8" height="12" rx="4" /><rect x="12" y="18" width="8" height="12" rx="4" />
        <rect x="2" y="12" width="12" height="8" rx="4" /><rect x="18" y="12" width="12" height="8" rx="4" />
      </g>
    </svg>
  );
}

/** Alert count on a nav icon: red when something urgent is open. */
function Count({ n, red, ring }: { n: number; red: boolean; ring: string }) {
  return (
    <AnimatePresence>
      {n > 0 && (
        <motion.span key={n} initial={{ scale: 0 }} animate={{ scale: 1 }} exit={{ scale: 0 }}
          className={`absolute -right-2.5 -top-2 grid h-[18px] min-w-[18px] place-items-center rounded-full px-1 text-[10px] font-bold tabular-nums text-white ring-2 ${ring} ${red ? "bg-red-500" : "bg-ink"}`}>
          {n}
        </motion.span>
      )}
    </AnimatePresence>
  );
}

function AskButton({ compact = false }: { compact?: boolean }) {
  const { ask } = useApp();
  return (
    <button onClick={() => ask()} title="Ask Anvaya (⌘K)" aria-label="Ask Anvaya"
      className="group flex shrink-0 flex-col items-center gap-1">
      <span className={`relative grid place-items-center rounded-full bg-ink shadow-lift ring-4 ring-white/25 transition-transform group-hover:scale-110 group-active:scale-95 dark:ring-brand/15 ${compact ? "h-10 w-10" : "h-12 w-12"}`}>
        <PetalVoice state="idle" size={compact ? 34 : 42} />
        {!compact && <span className="absolute -right-1 -top-1 grid h-[18px] place-items-center rounded-full bg-white px-1 text-[9px] font-extrabold text-ink shadow-soft">⌘K</span>}
      </span>
      {!compact && <span className="text-[10.5px] font-bold text-ink dark:text-white/80">Ask</span>}
    </button>
  );
}

/** Lime rail on the left (desktop); on phones a slim top bar plus a bottom tab bar within thumb reach.
 *  By day: ink icons on lime (white-on-lime failed contrast). By night: a dark rail where lime is the light. */
export default function Sidebar() {
  const path = usePathname();
  const { alerts, offline } = useApp();
  const open = alerts.filter((a) => !a.acknowledged_at);
  const red = open.some((a) => a.priority === "red");
  const rail = "theme-follow bg-gradient-to-b from-brand-300 via-brand to-brand-500 dark:bg-none dark:bg-[#0d1410]";

  const status = (
    <span className="flex items-center gap-1.5" title={offline ? "Can't reach the API" : "Refreshes every 5 seconds"}>
      <span className="relative flex h-2.5 w-2.5">
        {!offline && <span className="absolute inset-0 animate-ping2 rounded-full bg-ink/60 dark:bg-brand" />}
        <span className={`relative h-2.5 w-2.5 rounded-full ${offline ? "bg-red-500" : "bg-ink/80 dark:bg-brand"}`} />
      </span>
      <span className="text-[10px] font-semibold text-ink/70 dark:text-white/55">{offline ? "Offline" : "Live"}</span>
    </span>
  );

  return (
    <>
      {/* ── desktop rail ───────────────────────────────────────────────────────────── */}
      <nav aria-label="Main"
        className={`no-print hidden h-full w-[92px] shrink-0 flex-col items-center py-6 lg:flex dark:border-r dark:border-white/[0.06] ${rail}`}>
        <Link href="/home" className="grid h-12 w-12 shrink-0 place-items-center text-white transition-transform hover:rotate-45 dark:text-brand" title="Anvaya">
          <Logo />
        </Link>
        <ul className="mt-8 flex w-full flex-col gap-1.5">
          {ITEMS.map((it) => {
            const active = !!path?.startsWith(it.href);
            return (
              <li key={it.href} className="relative w-full">
                <Link href={it.href} className="group relative flex flex-col items-center gap-1 px-3 py-2.5" aria-current={active ? "page" : undefined}>
                  {active && (
                    <motion.span layoutId="nav-active" transition={{ type: "spring", stiffness: 420, damping: 34 }}
                      className="absolute inset-y-0 left-2 right-0 rounded-l-2xl bg-white/35 dark:bg-brand/[0.09]" />
                  )}
                  {active && (
                    // centred with inset-y-0 + my-auto, not -translate-y-1/2: framer-motion owns `transform` on a
                    // layoutId element and resets it after the glide, which dropped the bar 16px until a refresh
                    <motion.span layoutId="nav-bar" transition={{ type: "spring", stiffness: 420, damping: 34 }}
                      className="absolute inset-y-0 right-0 my-auto h-8 w-1 rounded-l-full bg-ink dark:bg-brand dark:shadow-[0_0_14px_2px_rgba(143,209,79,0.6)]" />
                  )}
                  <span className={`relative transition-transform group-hover:scale-110 ${active ? "text-ink dark:text-brand" : "text-ink/60 group-hover:text-ink dark:text-white/45 dark:group-hover:text-white"}`}>
                    {it.icon}
                    {it.badge === "alerts" && <Count n={open.length} red={red} ring="ring-brand dark:ring-[#0d1410]" />}
                  </span>
                  <span className={`relative whitespace-nowrap text-[10.5px] font-semibold ${active ? "text-ink dark:text-white" : "text-ink/60 group-hover:text-ink dark:text-white/45 dark:group-hover:text-white"}`}>{it.label}</span>
                </Link>
              </li>
            );
          })}
        </ul>
        <div className="mt-auto flex flex-col items-center gap-5">
          <ThemeToggle tone="onLime" label />
          <AskButton />
          {status}
        </div>
      </nav>

      {/* ── phone: top bar ─────────────────────────────────────────────────────────── */}
      <header className={`no-print flex items-center justify-between gap-3 px-4 py-2.5 lg:hidden ${rail} dark:border-b dark:border-white/[0.06]`}>
        <Link href="/home" className="flex items-center gap-2 text-white dark:text-brand" title="Anvaya">
          <Logo className="h-7 w-7 transition-transform active:rotate-45" />
          <span className="text-[17px] font-extrabold tracking-tight text-ink dark:text-white">Anvaya</span>
        </Link>
        <div className="flex items-center gap-3">
          {status}
          <ThemeToggle tone="onLime" />
          <AskButton compact />
        </div>
      </header>

      {/* ── phone: bottom tab bar ──────────────────────────────────────────────────── */}
      <nav aria-label="Main"
        className="no-print theme-follow fixed inset-x-0 bottom-0 z-40 border-t border-line bg-white/85 pb-[env(safe-area-inset-bottom)] backdrop-blur-xl lg:hidden">
        <ul className="mx-auto grid max-w-lg grid-cols-6">
          {ITEMS.map((it) => {
            const active = !!path?.startsWith(it.href);
            return (
              <li key={it.href}>
                <Link href={it.href} aria-current={active ? "page" : undefined}
                  className="relative flex flex-col items-center gap-0.5 px-1 pb-2 pt-2.5">
                  {active && (
                    <motion.span layoutId="tab-active" transition={{ type: "spring", stiffness: 420, damping: 34 }}
                      className="absolute inset-x-2 top-0 h-[3px] rounded-b-full bg-brand-500 dark:bg-brand dark:shadow-[0_0_12px_1px_rgba(143,209,79,0.6)]" />
                  )}
                  <span className={`relative ${active ? "text-ink dark:text-brand" : "text-zinc-400"}`}>
                    {it.icon}
                    {it.badge === "alerts" && <Count n={open.length} red={red} ring="ring-white" />}
                  </span>
                  <span className={`w-full truncate text-center text-[10px] font-semibold ${active ? "text-ink" : "text-zinc-500"}`}>
                    {it.label === "How it works" ? "How" : it.label}
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </>
  );
}

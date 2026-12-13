"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { useApp } from "@/lib/store";
import PetalVoice from "@/components/voice/PetalVoice";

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

export default function Sidebar() {
  const path = usePathname();
  const { alerts, offline, ask } = useApp();
  const open = alerts.filter((a) => !a.acknowledged_at);
  const red = open.some((a) => a.priority === "red");
  return (
    <nav className="no-print flex shrink-0 flex-row items-center justify-between gap-2 overflow-x-auto bg-gradient-to-b from-brand-300 via-brand to-brand-500 px-3 py-2 lg:h-full lg:w-[92px] lg:flex-col lg:justify-start lg:overflow-visible lg:px-0 lg:py-6">
      <Link href="/home" className="grid h-12 w-12 shrink-0 place-items-center text-white transition-transform hover:rotate-45" title="Anvaya">
        <Logo />
      </Link>
      <ul className="flex flex-row gap-1 lg:mt-8 lg:w-full lg:flex-col lg:gap-1.5">
        {ITEMS.map((it) => {
          const active = path?.startsWith(it.href);
          const count = it.badge === "alerts" ? open.length : 0;
          return (
            <li key={it.href} className="relative lg:w-full">
              <Link href={it.href} className="group relative flex flex-col items-center gap-1 px-3 py-2 lg:py-2.5" aria-current={active ? "page" : undefined}>
                {active && (
                  <motion.span layoutId="nav-active" transition={{ type: "spring", stiffness: 420, damping: 34 }}
                    className="absolute inset-0 rounded-2xl bg-white/25 lg:inset-y-0 lg:left-2 lg:right-0 lg:rounded-l-2xl lg:rounded-r-none lg:bg-white/30" />
                )}
                {active && (
                  <motion.span layoutId="nav-bar" transition={{ type: "spring", stiffness: 420, damping: 34 }}
                    className="absolute right-0 top-1/2 hidden h-8 w-1 -translate-y-1/2 rounded-l-full bg-white lg:block" />
                )}
                <span className={`relative transition-transform group-hover:scale-110 ${active ? "text-white" : "text-white/70 group-hover:text-white"}`}>
                  {it.icon}
                  <AnimatePresence>
                    {count > 0 && (
                      <motion.span key={count} initial={{ scale: 0 }} animate={{ scale: 1 }} exit={{ scale: 0 }}
                        className={`absolute -right-2.5 -top-2 grid h-[18px] min-w-[18px] place-items-center rounded-full px-1 text-[10px] font-bold tabular-nums text-white ring-2 ring-brand ${red ? "bg-red-500" : "bg-ink"}`}>
                        {count}
                      </motion.span>
                    )}
                  </AnimatePresence>
                </span>
                <span className={`relative whitespace-nowrap text-[10.5px] font-semibold ${active ? "text-white" : "text-white/70 group-hover:text-white"}`}>{it.label}</span>
              </Link>
            </li>
          );
        })}
      </ul>
      <button onClick={() => ask()} title="Ask Anvaya (⌘K)" aria-label="Ask Anvaya"
        className="group flex shrink-0 flex-col items-center gap-1 px-2 lg:mt-auto lg:mb-5">
        <span className="relative grid h-12 w-12 place-items-center rounded-full bg-ink shadow-lift ring-4 ring-white/25 transition-transform group-hover:scale-110 group-active:scale-95">
          <PetalVoice state="idle" size={42} />
          <span className="absolute -right-1 -top-1 grid h-[18px] place-items-center rounded-full bg-white px-1 text-[9px] font-extrabold text-ink shadow-soft">⌘K</span>
        </span>
        <span className="hidden text-[10.5px] font-bold text-white lg:block">Ask</span>
      </button>
      <div className="hidden lg:flex lg:flex-col lg:items-center lg:gap-1.5" title={offline ? "Can't reach the API" : "Refreshes every 5 seconds"}>
        <span className="relative flex h-2.5 w-2.5">
          {!offline && <span className="absolute inset-0 animate-ping2 rounded-full bg-white" />}
          <span className={`relative h-2.5 w-2.5 rounded-full ${offline ? "bg-red-500" : "bg-white"}`} />
        </span>
        <span className="text-[10px] font-semibold text-white/80">{offline ? "Offline" : "Live"}</span>
      </div>
    </nav>
  );
}

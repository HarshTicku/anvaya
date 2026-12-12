"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "framer-motion";

type Item = { href: string; label: string; icon: JSX.Element };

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
  return (
    <nav className="no-print flex shrink-0 flex-row lg:h-full items-center justify-between gap-2 bg-gradient-to-b from-brand-300 via-brand to-brand-500 px-3 py-2 lg:w-[92px] lg:flex-col lg:justify-start lg:px-0 lg:py-7">
      <Link href="/home" className="grid h-12 w-12 place-items-center text-white transition-transform hover:rotate-45" title="Anvaya">
        <Logo />
      </Link>
      <ul className="flex flex-row gap-1 lg:mt-14 lg:w-full lg:flex-col lg:gap-3">
        {ITEMS.map((it) => {
          const active = path?.startsWith(it.href);
          return (
            <li key={it.href} className="relative lg:w-full">
              <Link href={it.href} className="group relative flex flex-col items-center gap-1 px-3 py-2 lg:py-3" aria-current={active ? "page" : undefined}>
                {active && (
                  <motion.span layoutId="nav-active" transition={{ type: "spring", stiffness: 420, damping: 34 }}
                    className="absolute inset-0 rounded-2xl bg-white/25 lg:inset-y-0 lg:left-2 lg:right-0 lg:rounded-l-2xl lg:rounded-r-none lg:bg-white/30" />
                )}
                {active && (
                  <motion.span layoutId="nav-bar" transition={{ type: "spring", stiffness: 420, damping: 34 }}
                    className="absolute right-0 top-1/2 hidden h-8 w-1 -translate-y-1/2 rounded-l-full bg-white lg:block" />
                )}
                <span className={`relative transition-transform group-hover:scale-110 ${active ? "text-white" : "text-white/70 group-hover:text-white"}`}>{it.icon}</span>
                <span className={`relative text-[10.5px] font-semibold ${active ? "text-white" : "text-white/70 group-hover:text-white"}`}>{it.label}</span>
              </Link>
            </li>
          );
        })}
      </ul>
      <div className="hidden lg:mt-auto lg:flex lg:flex-col lg:items-center lg:gap-1.5" title="Dashboard refreshes every 5 seconds">
        <span className="relative flex h-2.5 w-2.5">
          <span className="absolute inset-0 animate-ping2 rounded-full bg-white" />
          <span className="relative h-2.5 w-2.5 rounded-full bg-white" />
        </span>
        <span className="text-[10px] font-semibold text-white/80">Live</span>
      </div>
    </nav>
  );
}

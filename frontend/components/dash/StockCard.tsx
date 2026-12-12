"use client";
import { motion } from "framer-motion";
import Image from "next/image";
import type { Patient } from "@/lib/api";

const FULL_DAYS = 30; // a bar is full at a month's supply

/** Lime card: how long each medicine lasts. Low ones (under 5 days) stand out. */
export default function StockCard({ p, onEdit }: { p: Patient; onEdit: () => void }) {
  const low = p.forecast.filter((f) => f.low);
  return (
    <div className="relative flex h-full flex-col overflow-hidden rounded-3xl bg-gradient-to-br from-brand-300 via-brand to-brand-500 p-5 text-ink shadow-lift">
      {/* soft organic blobs */}
      <svg aria-hidden className="pointer-events-none absolute -right-10 -top-10 h-48 w-48 animate-float-slow text-white/20" viewBox="0 0 200 200">
        <path fill="currentColor" d="M44.7,-63.6C56.3,-54.1,63.2,-39.1,68.6,-23.6C74,-8,77.8,8.1,72.9,21.2C68,34.4,54.3,44.6,40.2,53.9C26.1,63.2,11.5,71.6,-4.3,77.5C-20.1,83.4,-37.1,86.8,-48.2,79C-59.3,71.2,-64.5,52.2,-70.1,34.6C-75.7,17,-81.7,0.7,-78.5,-13.6C-75.3,-28,-63,-40.4,-49.4,-49.6C-35.8,-58.9,-20.9,-65,-4.6,-58.7C11.7,-52.4,33.1,-73.1,44.7,-63.6Z" transform="translate(100 100)" />
      </svg>
      <svg aria-hidden className="pointer-events-none absolute -bottom-14 -left-12 h-44 w-44 animate-float text-white/15" viewBox="0 0 200 200">
        <path fill="currentColor" d="M39.9,-52.4C51.8,-46.3,61.6,-34.5,66.8,-20.6C72,-6.7,72.5,9.3,66.1,22C59.7,34.7,46.3,44,32.4,52.5C18.5,61,4.1,68.6,-11.5,69.6C-27.1,70.6,-43.9,65,-55.4,53.6C-66.9,42.1,-73.1,24.8,-72.6,8.3C-72.1,-8.2,-64.9,-23.8,-54.3,-35.6C-43.7,-47.4,-29.7,-55.4,-15.9,-60.2C-2.1,-65,11.5,-66.6,24.1,-62.4C36.7,-58.2,28,-58.5,39.9,-52.4Z" transform="translate(100 100)" />
      </svg>
      <div className="relative flex items-start justify-between gap-2">
        <div>
          <div className="text-[13px] font-semibold text-ink/70">Pill stock</div>
          <div className="text-[22px] font-extrabold leading-tight tracking-tight">
            {low.length ? `${low.length} running low` : "All stocked up"}
          </div>
        </div>
        <Image src="/3d/pill.png" alt="" width={46} height={46} className="animate-float drop-shadow-lg" />
      </div>
      <ul className="relative mt-4 space-y-2.5">
        {p.forecast.map((f, i) => (
          <li key={f.medicine_id}>
            <div className="flex items-baseline justify-between text-[12.5px] font-semibold">
              <span>{f.brand}</span>
              <span className={`tabular-nums ${f.low ? "rounded-full bg-ink px-2 py-px text-[11px] text-brand-300" : "text-ink/70"}`}>
                {f.days_left} day{f.days_left === 1 ? "" : "s"}
              </span>
            </div>
            <div className="mt-1 h-2 overflow-hidden rounded-full bg-white/40">
              <motion.div initial={{ width: 0 }} animate={{ width: `${Math.min(100, (f.days_left / FULL_DAYS) * 100)}%` }}
                transition={{ duration: 0.9, delay: 0.1 + i * 0.08, ease: "easeOut" }}
                className={`h-full rounded-full ${f.low ? "bg-ink" : "bg-white"}`} />
            </div>
          </li>
        ))}
      </ul>
      <div className="min-h-4 flex-1" />
      <button onClick={onEdit} className="relative self-start rounded-full border-2 border-white/80 px-4 py-1.5 text-[13px] font-bold text-ink transition-colors hover:bg-white/30">
        Update medicines
      </button>
    </div>
  );
}

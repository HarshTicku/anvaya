"use client";
import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import type { TimelineDay } from "@/lib/api";
import { NOT_SYMPTOMS, pretty } from "@/lib/body";

export function dayPct(d: TimelineDay): number | null {
  const total = (d.doses.taken || 0) + (d.doses.missed || 0) + (d.doses.partial || 0) + (d.doses.unclear || 0);
  return total ? Math.round(((d.doses.taken || 0) + 0.5 * (d.doses.partial || 0)) / total * 100) : null;
}

const dot = (p: number | null) => (p === null ? "bg-white/20" : p >= 99 ? "bg-brand" : p >= 60 ? "bg-amber-400" : "bg-red-400");

/** Dark diary card: one chip per day (dot = how many doses were taken); tap a day to see what happened. */
export default function DayStrip({ days, children }: { days: TimelineDay[]; children?: React.ReactNode }) {
  const last = days.slice(-10);
  const [sel, setSel] = useState<string | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const today = last[last.length - 1]?.date;
  const picked = last.find((d) => d.date === (sel ?? today));
  useEffect(() => { scroller.current?.scrollTo({ left: 9999 }); }, [today]);

  const syms = picked ? picked.symptoms.filter((s) => !NOT_SYMPTOMS.has(s.name)) : [];
  const total = picked ? (picked.doses.taken || 0) + (picked.doses.missed || 0) + (picked.doses.partial || 0) + (picked.doses.unclear || 0) : 0;

  return (
    <div className="card-dark relative overflow-hidden px-5 py-4 tiny:py-3">
      <div aria-hidden className="pointer-events-none absolute -right-16 -top-20 h-56 w-56 rounded-full bg-brand/10 blur-2xl" />
      <div className="relative flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-[17px] font-bold tracking-tight">Call diary</h2>
        {children}
      </div>
      <div ref={scroller} className="scroll-thin relative mt-3 flex gap-2 tiny:mt-2 overflow-x-auto pb-1">
        {last.map((d) => {
          const dt = new Date(d.date + "T00:00:00");
          const active = d.date === (sel ?? today);
          const p = dayPct(d);
          return (
            <button key={d.date} onClick={() => setSel(d.date)}
              className={`relative flex w-[56px] shrink-0 flex-col items-center rounded-2xl py-2 short:py-1.5 tiny:py-1 transition-colors ${active ? "text-ink" : "bg-white/[0.07] text-white/80 hover:bg-white/[0.12]"}`}>
              {active && <motion.span layoutId="day-active" className="absolute inset-0 rounded-2xl bg-brand shadow-glow" transition={{ type: "spring", stiffness: 400, damping: 32 }} />}
              <span className="relative text-[11px] font-medium opacity-80">{d.date === today ? "Today" : dt.toLocaleDateString("en-IN", { weekday: "short" })}</span>
              <span className="relative text-lg font-bold tabular-nums tiny:text-base tiny:leading-tight">{dt.getDate()}</span>
              <span className={`relative mt-0.5 h-1.5 w-1.5 rounded-full ${active ? "bg-ink" : dot(p)}`} />
            </button>
          );
        })}
      </div>
      <AnimatePresence mode="wait">
        {picked && (
          <motion.div key={picked.date} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -4 }} transition={{ duration: 0.2 }}
            className="relative mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[13px] text-white/75 short:hidden">
            <span>
              {total ? <><b className="tabular-nums text-white">{picked.doses.taken || 0}</b>/{total} doses taken</>
                : <span className="text-white/60">No answers recorded yet</span>}
              {(picked.doses.missed || 0) > 0 && <span className="text-red-300"> · {picked.doses.missed} missed</span>}
            </span>
            {syms.length > 0 ? syms.slice(0, 3).map((s, i) => (
              <span key={i} className="truncate rounded-full bg-white/10 px-2.5 py-0.5 text-[12px]" title={s.quote_en || s.quote || ""}>
                {pretty(s.name)}{s.quote_en ? `: “${s.quote_en}”` : ""}
              </span>
            )) : <span className="text-white/45">No symptoms reported</span>}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

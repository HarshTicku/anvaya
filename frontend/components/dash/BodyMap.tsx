"use client";
import { AnimatePresence, motion } from "framer-motion";
import Image from "next/image";
import { useMemo, useState } from "react";
import Model, { type IExerciseData, type IMuscleStats, type Muscle } from "react-body-highlighter";
import type { TimelineDay } from "@/lib/api";
import { bodyPart, NOT_SYMPTOMS, pretty, RED_FLAGS } from "@/lib/body";

export type SymptomSummary = {
  name: string; count: number; last: string; quote: string | null; quote_en: string | null; kind: string;
  muscles: Muscle[]; icon: string; region: string; red: boolean;
};

export function summarise(days: TimelineDay[]): SymptomSummary[] {
  const by = new Map<string, SymptomSummary>();
  for (const d of days) {
    for (const s of d.symptoms) {
      if (NOT_SYMPTOMS.has(s.name)) continue;
      const part = bodyPart(s.name);
      const cur = by.get(s.name);
      if (cur) {
        cur.count += 1;
        if (d.date >= cur.last) Object.assign(cur, { last: d.date, quote: s.quote, quote_en: s.quote_en });
      } else {
        by.set(s.name, { name: s.name, count: 1, last: d.date, quote: s.quote, quote_en: s.quote_en, kind: s.kind,
          muscles: part.muscles, icon: part.icon, region: part.region, red: RED_FLAGS.has(s.name) });
      }
    }
  }
  return Array.from(by.values()).sort((a, b) => Number(b.red) - Number(a.red) || b.count - a.count);
}

// Colour by how often it came up: once → soft lime, a few times → amber, red flag → red.
const COLORS = ["#b4e26f", "#f6c453", "#f08a4b", "#ef4444"];
const level = (s: SymptomSummary) => (s.red ? 4 : Math.min(3, s.count));

export default function BodyMap({ symptoms }: { symptoms: SymptomSummary[] }) {
  const [picked, setPicked] = useState<string | null>(null);
  const onBody = symptoms.filter((s) => s.muscles.length);
  // One entry per body area at its highest level: the library adds up entries that share an area, which would
  // turn two mild symptoms on the head into the red-flag colour.
  const data: IExerciseData[] = useMemo(() => {
    const top = new Map<Muscle, { lvl: number; name: string }>();
    for (const s of onBody) for (const m of s.muscles) if ((top.get(m)?.lvl ?? 0) < level(s)) top.set(m, { lvl: level(s), name: s.name });
    return Array.from(top, ([m, v]) => ({ name: v.name, muscles: [m], frequency: v.lvl }));
  },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [JSON.stringify(onBody.map((s) => [s.name, level(s)]))],
  );
  const shown = symptoms.find((s) => s.name === picked) ?? onBody[0] ?? symptoms[0];

  const click = (m: IMuscleStats) => {
    const hit = onBody.find((s) => s.muscles.includes(m.muscle));
    setPicked(hit ? hit.name : null);
  };

  return (
    <div className="relative flex h-full min-h-[340px] flex-col lg:min-h-0">
      {/* faint grid lines behind the figure, as in the reference */}
      <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-8 top-3 flex flex-col justify-between">
        {[0, 1, 2, 3, 4, 5].map((i) => <div key={i} className="border-t border-dashed border-zinc-200/80" />)}
      </div>
      {/* The figure takes whatever height the column has left (the SVG is 1:2), so it never pushes the page into a scroll. */}
      <div className="body-map relative min-h-0 flex-1 py-3 pl-1">
        <Model type="anterior" data={data} onClick={click} bodyColor="var(--body-base)" highlightedColors={COLORS}
          style={{ height: "100%", width: "auto", aspectRatio: "1 / 2", maxWidth: "55%" }}
          svgStyle={{ filter: "drop-shadow(0 10px 18px rgba(31,42,34,0.10))" }} />
      </div>

      <AnimatePresence mode="wait">
        {shown ? (
          <motion.div key={shown.name} initial={{ opacity: 0, y: 8, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -6, scale: 0.97 }} transition={{ duration: 0.25 }}
            className="absolute right-0 top-10 w-[165px] rounded-2xl border border-white bg-white/90 p-3.5 shadow-lift backdrop-blur tiny:top-4 tiny:p-3">
            <div className="flex items-center gap-2.5">
              <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl ${shown.red ? "bg-red-50" : "bg-brand-50"}`}>
                <Image src={`/3d/${shown.icon}.png`} alt="" width={28} height={28} />
              </span>
              <div className="min-w-0">
                <div className="text-[11px] font-medium text-zinc-500">{shown.region}</div>
                <div className="truncate text-[15px] font-bold leading-tight">{pretty(shown.name)}</div>
              </div>
            </div>
            <div className="mt-2.5 flex items-baseline gap-1">
              <span className="text-2xl font-extrabold tabular-nums">{shown.count}×</span>
              <span className="text-[11px] text-zinc-500">in 14 days</span>
            </div>
            {(shown.quote_en || shown.quote) && (
              <p className="mt-1.5 line-clamp-3 text-[11.5px] italic tiny:line-clamp-2 leading-snug text-zinc-600">“{shown.quote_en || shown.quote}”</p>
            )}
            <div className="mt-1.5 text-[10.5px] text-zinc-400">Last on {new Date(shown.last).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}</div>
          </motion.div>
        ) : (
          <motion.div key="none" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            className="absolute right-0 top-10 w-[165px] rounded-2xl border border-white bg-white/90 p-3.5 text-[12px] text-zinc-500 shadow-lift">
            <Image src="/3d/sparkles.png" alt="" width={26} height={26} />
            <div className="mt-1.5 font-semibold text-ink">All clear</div>
            Nothing reported in the last 14 days.
          </motion.div>
        )}
      </AnimatePresence>

      <div className="flex shrink-0 flex-wrap items-center justify-center gap-x-4 gap-y-1 text-[11px] font-medium text-zinc-500">
        <span className="inline-flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-[4px]" style={{ background: COLORS[0] }} />Once</span>
        <span className="inline-flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-[4px]" style={{ background: COLORS[2] }} />Repeating</span>
        <span className="inline-flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-[4px]" style={{ background: COLORS[3] }} />Red flag</span>
        <span className="text-zinc-400">Tap the body</span>
      </div>
    </div>
  );
}

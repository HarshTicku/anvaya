"use client";
import { motion } from "framer-motion";
import Image from "next/image";
import Link from "next/link";
import { useMemo } from "react";
import InsightList from "@/components/InsightList";
import SymptomTimeline from "@/components/SymptomTimeline";
import { summarise } from "@/components/dash/BodyMap";
import { fadeUp, PageHeader, Waiting } from "@/components/shell/Shared";
import { pretty } from "@/lib/body";
import { useApp } from "@/lib/store";

const KIND: Record<string, string> = { side_effect: "Side effect", concern: "Raised by patient", wellbeing: "Well-being", symptom: "Symptom" };

/** Everything about health over time: patterns, what was reported, the 14-day timeline, the doctor's side. */
export default function HealthPage() {
  const { p, timeline, insights } = useApp();
  const symptoms = useMemo(() => summarise(timeline), [timeline]);
  if (!p) return <Waiting />;
  const watch = insights.filter((i) => i.level === "watch").length;

  return (
    <motion.div initial="hidden" animate="show" className="space-y-5 px-5 py-6 lg:px-8">
      <PageHeader eyebrow="Health" title={`${p.name.split(" ")[0]}'s last two weeks`}
        sub="Patterns, symptoms and the patient's own words. Observations for the doctor, never a diagnosis." />

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
        <motion.div variants={fadeUp} custom={1} className="card p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-[17px] font-bold tracking-tight">Patterns to watch</h2>
            {watch > 0 && <span className="chip bg-amber-50 text-amber-700">{watch} to watch</span>}
          </div>
          <p className="mb-4 text-[12px] text-zinc-400">Plain rules over recorded calls · last 14 days</p>
          <InsightList items={insights} />
        </motion.div>

        <motion.div variants={fadeUp} custom={2} className="card-dark relative flex flex-col overflow-hidden p-6">
          <div aria-hidden className="pointer-events-none absolute -right-16 -top-16 h-48 w-48 rounded-full bg-brand/15 blur-2xl" />
          <Image src="/3d/stethoscope.png" alt="" width={56} height={56} className="relative animate-float" />
          <h2 className="relative mt-4 text-[20px] font-extrabold tracking-tight">For the doctor</h2>
          <p className="relative mt-1 text-[13px] text-white/60">30 days of doses, reasons, symptoms and concerns on one printable page.</p>
          {p.notes && (
            <div className="relative mt-4 rounded-2xl bg-white/10 p-4 text-[13px] leading-relaxed text-white/85">
              <div className="mb-1 text-[11px] font-bold uppercase tracking-label text-brand-300">Doctor&apos;s instructions</div>
              {p.notes}
            </div>
          )}
          <div className="min-h-4 flex-1" />
          <Link href={`/report/${p.id}`} className="btn-lime relative mt-4 self-start">Open doctor report →</Link>
        </motion.div>
      </div>

      <motion.section variants={fadeUp} custom={3}>
        <h2 className="px-1 text-[17px] font-bold tracking-tight">Reported in the last 14 days</h2>
        {symptoms.length === 0 ? (
          <div className="card mt-3 flex items-center gap-3 p-5 text-sm text-zinc-500"><Image src="/3d/sparkles.png" alt="" width={28} height={28} />Nothing reported.</div>
        ) : (
          <div className="mt-3 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {symptoms.map((s, i) => (
              <motion.div key={s.name} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.05 * i }} whileHover={{ y: -4 }}
                className={`card group p-5 ${s.red ? "!border-red-100 bg-red-50/40" : ""}`}>
                <div className="flex items-start justify-between">
                  <span className={`grid h-14 w-14 place-items-center rounded-2xl transition-transform group-hover:-rotate-6 ${s.red ? "bg-red-100" : "bg-brand-50"}`}>
                    <Image src={`/3d/${s.icon}.png`} alt="" width={36} height={36} />
                  </span>
                  <span className="text-[26px] font-extrabold tabular-nums">{s.count}×</span>
                </div>
                <div className="mt-3 text-[15px] font-bold">{pretty(s.name)}</div>
                <div className="text-[11.5px] text-zinc-400">{s.region} · {KIND[s.kind] || s.kind} · last {new Date(s.last).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}</div>
                {(s.quote_en || s.quote) && <p className="mt-2 line-clamp-2 text-[12.5px] italic text-zinc-600">“{s.quote_en || s.quote}”</p>}
              </motion.div>
            ))}
          </div>
        )}
      </motion.section>

      <motion.div variants={fadeUp} custom={4} className="card p-6">
        <h2 className="mb-4 text-[17px] font-bold tracking-tight">Day by day</h2>
        <SymptomTimeline days={timeline} />
      </motion.div>
    </motion.div>
  );
}

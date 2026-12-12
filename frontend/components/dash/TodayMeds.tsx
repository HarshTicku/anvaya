"use client";
import { motion } from "framer-motion";
import Image from "next/image";
import type { Patient } from "@/lib/api";
import { REASON_LABEL } from "@/components/StatusBadge";

const STATUS: Record<string, { label: string; card: string; chip: string }> = {
  taken: { label: "Taken", card: "bg-ink text-white border-ink", chip: "bg-brand text-ink" },
  missed: { label: "Missed", card: "bg-white border-red-200", chip: "bg-red-500 text-white" },
  partial: { label: "Partly", card: "bg-white border-amber-200", chip: "bg-amber-400 text-ink" },
  unclear: { label: "Unclear", card: "bg-white border-amber-200", chip: "bg-amber-100 text-amber-800" },
  pending: { label: "Pending", card: "bg-white/60 border-dashed border-zinc-300", chip: "bg-zinc-100 text-zinc-500" },
};

/** Today's doses as pill cards on a time lane per call (morning / evening). */
export default function TodayMeds({ p }: { p: Patient }) {
  const slots = ["morning", "evening"].filter((s) => p.today.some((t) => t.slot === s));
  const med = (id: number) => p.medicines.find((m) => m.id === id);
  const counts = p.today.reduce<Record<string, number>>((a, t) => ({ ...a, [t.status]: (a[t.status] || 0) + 1 }), {});

  return (
    <div className="card px-5 py-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-[17px] font-bold tracking-tight">Today&apos;s medicines</h2>
        <div className="flex flex-wrap items-center gap-3 text-[12px] font-medium text-zinc-500">
          <span className="inline-flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-full bg-brand" />Taken {counts.taken || 0}</span>
          <span className="inline-flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-full bg-red-500" />Missed {counts.missed || 0}</span>
          <span className="inline-flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-full bg-zinc-300" />Pending {counts.pending || 0}</span>
        </div>
      </div>
      {slots.length === 0 && <p className="mt-4 text-sm text-zinc-400">No doses scheduled today.</p>}
      <div className="mt-3 space-y-3">
        {slots.map((slot) => (
          <div key={slot} className="grid gap-3 sm:grid-cols-[88px_1fr]">
            <div className="flex items-center gap-2 sm:flex-col sm:items-start sm:gap-0 sm:pt-1.5">
              <span className="text-[13px] font-bold capitalize">{slot}</span>
              <span className="text-[12px] tabular-nums text-zinc-400">{p.call_times[slot]}</span>
            </div>
            <div className="relative">
              {/* dashed time rails like the reference schedule */}
              <div aria-hidden className="pointer-events-none absolute inset-0 flex justify-between px-6">
                {[0, 1, 2, 3, 4].map((i) => <div key={i} className="h-full border-l border-dashed border-zinc-200" />)}
              </div>
              <div className="scroll-thin relative flex gap-3 overflow-x-auto pb-1">
                {p.today.filter((t) => t.slot === slot).map((t, i) => {
                  const m = med(t.medicine_id);
                  const st = STATUS[t.status] || STATUS.pending;
                  return (
                    <motion.div key={`${t.medicine_id}-${slot}`} layout initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }}
                      transition={{ delay: i * 0.05 }} whileHover={{ y: -3 }}
                      className={`flex min-w-[250px] items-center gap-3 rounded-[22px] border px-3.5 py-3 shadow-soft transition-colors ${st.card} !py-2.5`}>
                      <span className={`grid h-11 w-11 shrink-0 place-items-center rounded-2xl ${t.status === "taken" ? "bg-white/10" : "bg-brand-50"}`}>
                        <Image src="/3d/pill.png" alt="" width={30} height={30} className={t.status === "pending" ? "opacity-60 grayscale" : ""} />
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[14px] font-bold">{t.brand}</div>
                        <div className={`truncate text-[11.5px] ${t.status === "taken" ? "text-white/60" : "text-zinc-500"}`}>
                          {m ? `${m.dose} · ${m.look_en}` : ""}
                        </div>
                        <span className={`chip mt-1.5 px-2 py-0.5 text-[10.5px] ${st.chip}`}>{st.label}</span>
                        {t.reason && <div className="mt-0.5 text-[11.5px] font-semibold text-red-600">Why: {REASON_LABEL[t.reason] || t.reason}</div>}
                      </div>
                    </motion.div>
                  );
                })}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

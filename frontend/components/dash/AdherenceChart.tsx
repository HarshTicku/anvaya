"use client";
import { animate, motion, useMotionValue, useTransform } from "framer-motion";
import { useEffect } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { TimelineDay } from "@/lib/api";
import { dayPct } from "./DayStrip";

function CountUp({ value }: { value: number }) {
  const mv = useMotionValue(0);
  const text = useTransform(mv, (v) => `${Math.round(v)}%`);
  useEffect(() => { const c = animate(mv, value, { duration: 1.1, ease: "easeOut" }); return c.stop; }, [mv, value]);
  return <motion.span>{text}</motion.span>;
}

function Tip({ active, payload }: { active?: boolean; payload?: { payload: { label: string; pct: number; taken: number; total: number } }[] }) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="rounded-xl bg-ink px-3 py-2 text-[12px] text-white shadow-lift">
      <div className="font-bold">{d.pct}% taken</div>
      <div className="text-white/60">{d.label} · {d.taken}/{d.total} doses</div>
    </div>
  );
}

/** Share of doses taken per day over the last 14 days, as a smooth lime curve. */
export default function AdherenceChart({ days, badge }: { days: TimelineDay[]; badge: React.ReactNode }) {
  const data = days.map((d) => {
    const total = (d.doses.taken || 0) + (d.doses.missed || 0) + (d.doses.partial || 0) + (d.doses.unclear || 0);
    return { label: new Date(d.date + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" }),
      day: new Date(d.date + "T00:00:00").getDate(), pct: dayPct(d), taken: d.doses.taken || 0, total };
  }).filter((d) => d.pct !== null) as { label: string; day: number; pct: number; taken: number; total: number }[];
  const taken = data.reduce((s, d) => s + d.taken, 0);
  const total = data.reduce((s, d) => s + d.total, 0);
  const overall = total ? Math.round((taken / total) * 100) : 0;

  return (
    <div className="card flex h-full flex-col p-5 short:py-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="text-[13px] font-semibold text-zinc-500">Doses taken · 14 days</div>
          <div className="mt-0.5 text-[30px] font-extrabold leading-none tracking-tight tabular-nums"><CountUp value={overall} /></div>
        </div>
        {badge}
      </div>
      <div className="relative mt-2 min-h-[100px] flex-1">
        {data.length > 1 ? (
          <ResponsiveContainer width="100%" height="100%" className="!absolute inset-0">
            <AreaChart data={data} margin={{ top: 10, right: 6, left: -22, bottom: 0 }}>
              <defs>
                <linearGradient id="lime" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#8fd14f" stopOpacity={0.45} />
                  <stop offset="100%" stopColor="#8fd14f" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid vertical={false} strokeDasharray="4 6" stroke="var(--chart-grid)" />
              <XAxis dataKey="day" tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: "var(--chart-tick)" }} />
              <YAxis domain={[0, 100]} ticks={[0, 50, 100]} tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: "var(--chart-tick)" }} />
              <Tooltip content={<Tip />} cursor={{ stroke: "rgb(var(--c-ink))", strokeWidth: 1, strokeDasharray: "3 3" }} />
              <Area type="monotone" dataKey="pct" stroke="#76bd34" strokeWidth={3} fill="url(#lime)" animationDuration={900}
                dot={{ r: 0 }} activeDot={{ r: 6, fill: "rgb(var(--c-ink))", stroke: "rgb(var(--c-white))", strokeWidth: 3 }} />
            </AreaChart>
          </ResponsiveContainer>
        ) : <div className="grid h-full place-items-center text-sm text-zinc-400">Not enough calls yet.</div>}
      </div>
    </div>
  );
}

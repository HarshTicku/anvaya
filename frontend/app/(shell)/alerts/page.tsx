"use client";
import { motion } from "framer-motion";
import Image from "next/image";
import { useState } from "react";
import AlertsInbox from "@/components/AlertsInbox";
import { fadeUp, PageHeader, Waiting } from "@/components/shell/Shared";
import type { Alert } from "@/lib/api";
import { useApp } from "@/lib/store";

type Filter = "open" | "red" | "high" | "normal" | "seen";
const FILTERS: { id: Filter; label: string; test: (a: Alert) => boolean }[] = [
  { id: "open", label: "Open", test: (a) => !a.acknowledged_at },
  { id: "red", label: "Urgent", test: (a) => !a.acknowledged_at && a.priority === "red" },
  { id: "high", label: "High", test: (a) => !a.acknowledged_at && a.priority === "high" },
  { id: "normal", label: "Info", test: (a) => !a.acknowledged_at && a.priority === "normal" },
  { id: "seen", label: "Seen", test: (a) => !!a.acknowledged_at },
];

const TILES: { pr: Alert["priority"]; label: string; icon: string; tone: string }[] = [
  { pr: "red", label: "Urgent", icon: "drop_of_blood", tone: "bg-red-50 text-red-700" },
  { pr: "high", label: "Needs action", icon: "bell", tone: "bg-amber-50 text-amber-800" },
  { pr: "normal", label: "For your information", icon: "sparkles", tone: "bg-zinc-50 text-zinc-700" },
];

export default function AlertsPage() {
  const { alerts, p, refresh, loaded } = useApp();
  const [filter, setFilter] = useState<Filter>("open");
  const [mine, setMine] = useState(true);
  if (!loaded) return <Waiting />;

  const scoped = mine && p ? alerts.filter((a) => a.patient_id === p.id) : alerts;
  const f = FILTERS.find((x) => x.id === filter)!;
  const shown = scoped.filter(f.test);
  const delivered = scoped.filter((a) => (a.notify_log || []).length > 0).length;

  return (
    <div className="space-y-5 px-5 py-6 lg:px-8">
      <PageHeader eyebrow="Alerts" title="What the family should know"
        sub="Every alert also goes to the family on WhatsApp; a red flag rings their phone too.">
        <button onClick={() => setMine((m) => !m)} className="btn">{mine ? `Only ${p?.name.split(" ")[0] ?? ""}` : "All patients"}</button>
      </PageHeader>

      <motion.div initial="hidden" animate="show" className="grid gap-4 sm:grid-cols-4">
        {TILES.map((t, i) => {
          const n = scoped.filter((a) => !a.acknowledged_at && a.priority === t.pr).length;
          return (
            <motion.button key={t.pr} variants={fadeUp} custom={i} whileHover={{ y: -3 }} onClick={() => setFilter(t.pr)}
              className={`card flex items-center gap-4 p-5 text-left ${filter === t.pr ? "ring-2 ring-ink/10" : ""}`}>
              <span className={`grid h-12 w-12 place-items-center rounded-2xl ${t.tone}`}><Image src={`/3d/${t.icon}.png`} alt="" width={30} height={30} /></span>
              <div>
                <div className="text-[28px] font-extrabold leading-none tabular-nums">{n}</div>
                <div className="mt-1 text-[12.5px] text-zinc-500">{t.label}</div>
              </div>
            </motion.button>
          );
        })}
        <motion.div variants={fadeUp} custom={3} className="card-dark flex items-center gap-4 p-5">
          <span className="grid h-12 w-12 place-items-center rounded-2xl bg-white/10"><Image src="/3d/telephone_receiver.png" alt="" width={30} height={30} /></span>
          <div>
            <div className="text-[28px] font-extrabold leading-none tabular-nums">{delivered}</div>
            <div className="mt-1 text-[12.5px] text-white/60">sent to the family&apos;s phone</div>
          </div>
        </motion.div>
      </motion.div>

      <div className="flex flex-wrap gap-1.5">
        {FILTERS.map((x) => {
          const n = scoped.filter(x.test).length;
          const active = x.id === filter;
          return (
            <button key={x.id} onClick={() => setFilter(x.id)}
              className={`relative rounded-full px-4 py-2 text-[13px] font-semibold transition-colors ${active ? "text-white" : "bg-white text-zinc-500 shadow-soft hover:text-ink"}`}>
              {active && <motion.span layoutId="alert-filter" className="absolute inset-0 rounded-full bg-ink" transition={{ type: "spring", stiffness: 420, damping: 34 }} />}
              <span className="relative">{x.label} <span className="tabular-nums opacity-60">{n}</span></span>
            </button>
          );
        })}
      </div>

      <motion.div key={`${filter}-${mine}`} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25 }}>
        <AlertsInbox alerts={shown} onChange={refresh} seenLimit={50} title={`${f.label} alerts`} />
      </motion.div>
    </div>
  );
}

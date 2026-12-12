"use client";
import { AnimatePresence, motion, type Variants } from "framer-motion";
import Image from "next/image";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import AlertsInbox, { ago } from "@/components/AlertsInbox";
import Icon from "@/components/Icon";
import InsightList from "@/components/InsightList";
import MedicineEditor from "@/components/MedicineEditor";
import AdherenceChart from "@/components/dash/AdherenceChart";
import BodyMap, { summarise } from "@/components/dash/BodyMap";
import DayStrip from "@/components/dash/DayStrip";
import StockCard from "@/components/dash/StockCard";
import TodayMeds from "@/components/dash/TodayMeds";
import {
  getAlerts, getCalls, getInsights, getPatients, getTimeline, LANG_NAME, retryNow, ring,
  type Alert, type CallRow, type Insight, type Patient, type TimelineDay,
} from "@/lib/api";
import { pretty } from "@/lib/body";

const fadeUp: Variants = {
  hidden: { opacity: 0, y: 14 },
  show: (i: number = 0) => ({ opacity: 1, y: 0, transition: { delay: 0.05 * i, duration: 0.45, ease: [0.22, 1, 0.36, 1] } }),
};

function nextCallLabel(n: Patient["next_call"]) {
  if (!n) return "—";
  const at = new Date(n.at);
  const day = at.toDateString() === new Date().toDateString() ? "Today" : "Tomorrow";
  const t = at.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  return `${day}, ${t}${n.kind === "retry" ? ` · retry #${n.attempt}` : ""}`;
}

const OUTCOME: Record<string, string> = {
  completed: "Completed", red_flag: "Red flag", later: "Asked to call later", no_response: "No response",
  no_answer: "Not answered", hung_up: "Hung up", concern_recorded: "Patient called in", ringing: "Ringing now…",
  superseded: "Replaced", switched_channel: "Switched channel", expired: "Expired",
};
const OUTCOME_DOT: Record<string, string> = {
  completed: "bg-brand", red_flag: "bg-red-500", concern_recorded: "bg-amber-400",
};

function initials(name: string) { return name.split(" ").map((w) => w[0]).slice(0, 2).join(""); }

export default function Dashboard() {
  const [patients, setPatients] = useState<Patient[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [pid, setPid] = useState<number | null>(null);
  const [timeline, setTimeline] = useState<TimelineDay[]>([]);
  const [calls, setCalls] = useState<CallRow[]>([]);
  const [insights, setInsights] = useState<Insight[]>([]);
  const [editing, setEditing] = useState<Patient | null>(null);
  const [rang, setRang] = useState<number | null>(null);
  const [tick, setTick] = useState(0);
  const [offline, setOffline] = useState(false);
  // Set in the browser: the page is pre-rendered at build time, so a date computed during render would be stale.
  const [todayLabel, setTodayLabel] = useState("");
  useEffect(() => {
    setTodayLabel(new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" }));
  }, []);

  const refresh = useCallback(() => {
    getPatients().then((ps) => { setPatients(ps); setOffline(false); }).catch(() => setOffline(true));
    getAlerts().then(setAlerts).catch(() => {});
    setTick((t) => t + 1);
  }, []);
  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 5000);
    return () => clearInterval(t);
  }, [refresh]);

  const p = patients.find((x) => x.id === pid) ?? patients[0];
  useEffect(() => {
    if (!p) return;
    getTimeline(p.id).then(setTimeline).catch(() => {});
    getCalls(p.id).then(setCalls).catch(() => {});
    getInsights(p.id).then(setInsights).catch(() => {});
  }, [p?.id, tick]); // eslint-disable-line react-hooks/exhaustive-deps

  const symptoms = useMemo(() => summarise(timeline), [timeline]);
  const open = alerts.filter((a) => !a.acknowledged_at);
  const urgent = open.find((a) => a.priority === "red");
  const cg = p?.caregivers[0];
  const watch = insights.filter((i) => i.level === "watch").length;
  const scheduled = calls.filter((c) => c.status === "scheduled");
  const recent = calls.filter((c) => c.status !== "scheduled").slice(0, 5);

  if (!p) {
    return (
      <div className="grid min-h-[70vh] place-items-center p-8 text-center">
        <div>
          <Image src={offline ? "/3d/telephone_receiver.png" : "/3d/sparkles.png"} alt="" width={64} height={64} className="mx-auto animate-float" />
          <p className="mt-4 text-sm text-zinc-500">{offline ? "Can't reach the Anvaya API. Is the backend running?" : "Loading the family dashboard…"}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="grid min-h-screen xl:grid-cols-[380px_minmax(0,1fr)]">
      {/* ── left: who, and what their body has been telling us ───────────────────────── */}
      <motion.aside initial="hidden" animate="show" className="border-b border-zinc-100 bg-white px-6 py-7 xl:rounded-r-[32px] xl:border-b-0 xl:shadow-soft">
        <motion.div variants={fadeUp} className="flex items-start justify-between gap-3">
          <div>
            <h1 className="text-[28px] font-extrabold leading-tight tracking-tight">
              Namaste, {cg?.name.split(" ")[0] || "there"} <motion.span className="inline-block origin-[70%_70%]" animate={{ rotate: [0, 16, -8, 16, 0] }} transition={{ duration: 1.6, delay: 0.6 }}>👋</motion.span>
            </h1>
            <p className="mt-0.5 h-5 text-[13px] text-zinc-500">{todayLabel}</p>
          </div>
          <button onClick={() => document.getElementById("alerts")?.scrollIntoView({ behavior: "smooth", block: "start" })}
            className="relative grid h-12 w-12 shrink-0 place-items-center rounded-2xl border-2 border-zinc-200 transition-all hover:-translate-y-0.5 hover:border-zinc-300" title="Alerts">
            <Image src="/3d/bell.png" alt="Alerts" width={24} height={24} className={open.length ? "origin-top animate-[wiggle_2s_ease-in-out_infinite]" : ""} />
            {open.length > 0 && (
              <span className="absolute -right-1.5 -top-1.5 grid h-5 min-w-5 place-items-center rounded-full bg-red-500 px-1 text-[10px] font-bold tabular-nums text-white ring-2 ring-white">{open.length}</span>
            )}
          </button>
        </motion.div>

        {/* patient switcher */}
        <motion.div variants={fadeUp} custom={1} className="mt-5 flex flex-wrap gap-2">
          {patients.map((x) => {
            const active = x.id === p.id;
            return (
              <button key={x.id} onClick={() => setPid(x.id)}
                className={`relative flex items-center gap-2 rounded-full py-1.5 pl-1.5 pr-3.5 text-[13px] font-semibold transition-colors ${active ? "text-ink" : "bg-zinc-100 text-zinc-500 hover:text-ink"}`}>
                {active && <motion.span layoutId="patient-tab" className="absolute inset-0 rounded-full bg-brand-100 ring-1 ring-brand-300" transition={{ type: "spring", stiffness: 420, damping: 34 }} />}
                <span className="relative grid h-7 w-7 place-items-center overflow-hidden rounded-full bg-white">
                  <Image src="/3d/old_woman.png" alt="" width={22} height={22} />
                </span>
                <span className="relative">{x.name.split(" ")[0]}</span>
                {x.unacked_alerts > 0 && <span className="relative h-1.5 w-1.5 rounded-full bg-red-500" />}
              </button>
            );
          })}
        </motion.div>

        <AnimatePresence mode="wait">
          <motion.div key={p.id} initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 10 }} transition={{ duration: 0.25 }}>
            <div className="mt-5">
              <div className="text-[17px] font-bold">{p.name}</div>
              <div className="mt-0.5 text-[12.5px] text-zinc-500">
                <span className="tabular-nums">{p.age}</span> yrs · {p.city} · speaks {LANG_NAME[p.language]}
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {p.conditions.map((c) => <span key={c} className="chip bg-zinc-100 text-zinc-600">{c}</span>)}
              </div>
              {cg && <div className="mt-2 text-[12px] text-zinc-400">Family: {cg.name} ({cg.relation}, {cg.city})</div>}
            </div>

            <div className="mt-6 flex items-center justify-between">
              <h2 className="text-[15px] font-bold">Body map</h2>
              <span className="text-[11.5px] font-medium text-zinc-400">what they told Anvaya · 14 days</span>
            </div>
            <BodyMap symptoms={symptoms} />

            <h2 className="mt-6 text-[15px] font-bold">Reported recently</h2>
            <div className="mt-3 grid grid-cols-4 gap-2.5">
              {symptoms.slice(0, 3).map((s) => (
                <motion.div key={s.name} whileHover={{ y: -4, rotate: -1 }} title={`${pretty(s.name)} · ${s.count}×`}
                  className={`group relative grid aspect-square place-items-center rounded-2xl ${s.red ? "bg-red-50" : "bg-zinc-50"}`}>
                  <Image src={`/3d/${s.icon}.png`} alt={pretty(s.name)} width={44} height={44} className="transition-transform group-hover:scale-110" />
                  <span className="absolute bottom-1.5 left-0 right-0 truncate px-1 text-center text-[10px] font-semibold text-zinc-500">{pretty(s.name)}</span>
                </motion.div>
              ))}
              {symptoms.length > 3 ? (
                <div className="grid aspect-square place-items-center rounded-2xl bg-zinc-50 text-lg font-extrabold text-zinc-700">{symptoms.length - 3}+</div>
              ) : symptoms.length === 0 ? (
                <div className="col-span-4 rounded-2xl bg-zinc-50 px-4 py-3 text-[13px] text-zinc-500">No symptoms reported. 🌿</div>
              ) : null}
            </div>

            {p.notes && (
              <div className="mt-6 rounded-2xl bg-brand-50 p-4 text-[13px] leading-relaxed text-ink-700">
                <div className="mb-1 flex items-center gap-2 font-bold text-ink"><Image src="/3d/stethoscope.png" alt="" width={18} height={18} />Doctor&apos;s instructions</div>
                {p.notes}
              </div>
            )}
          </motion.div>
        </AnimatePresence>
      </motion.aside>

      {/* ── right: today, trends, alerts ───────────────────────────────────────────── */}
      <motion.section initial="hidden" animate="show" className="min-w-0 space-y-5 px-5 py-6 lg:px-7">
        <motion.header variants={fadeUp} className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="text-[12px] font-semibold uppercase tracking-label text-zinc-400">Family dashboard</div>
            <div className="text-[20px] font-extrabold tracking-tight">{p.name.split(" ")[0]}&apos;s day at a glance</div>
          </div>
          <div className="flex items-center gap-2.5">
            <span className={`chip ${offline ? "bg-red-50 text-red-600" : "bg-white text-zinc-500 shadow-soft"}`}>
              <span className={`h-1.5 w-1.5 rounded-full ${offline ? "bg-red-500" : "animate-pulse bg-brand-500"}`} />
              {offline ? "Offline" : "Live"}
            </span>
            <div className="flex items-center gap-2.5 rounded-full bg-white py-1 pl-1 pr-4 shadow-soft">
              <span className="grid h-9 w-9 place-items-center rounded-full bg-brand-100"><Image src="/3d/man.png" alt="" width={26} height={26} /></span>
              <div className="leading-tight">
                <div className="text-[13px] font-bold">{cg?.name || "Caregiver"}</div>
                <div className="text-[11px] text-zinc-400">Caregiver · demo</div>
              </div>
            </div>
          </div>
        </motion.header>

        <AnimatePresence>
          {urgent && (
            <motion.div role="alert" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}
              className="overflow-hidden">
              <div className="relative flex items-center gap-4 overflow-hidden rounded-3xl bg-red-500 px-5 py-4 text-white shadow-lift">
                <span className="relative grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-white/20">
                  <span className="absolute inset-0 animate-ping2 rounded-2xl bg-white/30" />
                  <Icon name="alert" size={20} />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="text-[13px] font-extrabold uppercase tracking-label">Urgent · {urgent.patient_name}</div>
                  <div className="mt-0.5 text-[14px] text-white/90">{urgent.message}</div>
                </div>
                <button onClick={() => document.getElementById("alerts")?.scrollIntoView({ behavior: "smooth" })} className="rounded-full bg-white px-4 py-1.5 text-[13px] font-bold text-red-600">View</button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        <motion.div variants={fadeUp} custom={1}>
          <DayStrip days={timeline}>
            <div className="flex flex-wrap items-center gap-2">
              <span className="mr-1 text-[12.5px] text-white/60">
                Next call <b className="font-semibold text-white">{nextCallLabel(p.next_call)}</b>
                <span className="ml-1.5 rounded-full bg-white/10 px-2 py-0.5 text-[11px]">{p.call_channel === "phone" ? "📞 Real phone" : "💻 Browser"}</span>
              </span>
              <button onClick={() => ring(p.id).then(() => setRang(p.id))} className="btn-lime">
                <Icon name="phone" size={14} />{rang === p.id ? (p.call_channel === "phone" ? "Calling…" : "Ringing…") : "Ring now"}
              </button>
              <Link href={`/call/${p.id}`} className="inline-flex h-9 items-center rounded-full bg-white/10 px-4 text-[13px] font-semibold text-white transition-colors hover:bg-white/20">Their phone</Link>
            </div>
          </DayStrip>
        </motion.div>

        <motion.div variants={fadeUp} custom={2}><TodayMeds p={p} /></motion.div>

        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
          <motion.div variants={fadeUp} custom={3}>
            <AdherenceChart days={timeline} badge={
              watch ? <span className="chip bg-amber-50 text-amber-700"><Icon name="alert" size={12} />{watch} to watch</span>
                : <span className="chip bg-brand-50 text-brand-700">✓ Steady</span>} />
          </motion.div>
          <motion.div variants={fadeUp} custom={4}><StockCard p={p} onEdit={() => setEditing(p)} /></motion.div>
        </div>

        <div className="grid gap-5 lg:grid-cols-2">
          <motion.div variants={fadeUp} custom={5} id="alerts" className="scroll-mt-6"><AlertsInbox alerts={alerts} onChange={refresh} /></motion.div>
          <motion.div variants={fadeUp} custom={6} className="space-y-5">
            <div className="card p-5">
              <h2 className="text-[17px] font-bold tracking-tight">Patterns to watch</h2>
              <p className="mb-3 text-[12px] text-zinc-400">Last 14 days · observations, not a diagnosis</p>
              <InsightList items={insights} />
            </div>
            <div className="card p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-[17px] font-bold tracking-tight">Calls</h2>
                <div className="flex gap-2">
                  <button onClick={() => setEditing(p)} className="btn h-8 px-3 text-xs">Schedule</button>
                  <Link href={`/report/${p.id}`} className="btn h-8 px-3 text-xs">Doctor report →</Link>
                </div>
              </div>
              <ul className="space-y-1">
                {scheduled.map((c) => (
                  <li key={c.id} className="flex items-center gap-3 rounded-xl bg-amber-50/60 px-3 py-2 text-[13px]">
                    <Icon name="refresh" size={14} className="text-amber-600" />
                    <span>Retry #{c.attempt} ({c.slot}) at <span className="tabular-nums">{c.scheduled_at ? new Date(c.scheduled_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}</span></span>
                    <button onClick={() => retryNow(c.id).then(() => setRang(p.id))} className="btn ml-auto h-7 px-3 text-xs">Retry now</button>
                  </li>
                ))}
                {recent.map((c) => (
                  <li key={c.id} className="flex items-center gap-3 rounded-xl px-3 py-2 text-[13px] transition-colors hover:bg-zinc-50">
                    <span className={`h-2 w-2 shrink-0 rounded-full ${OUTCOME_DOT[c.outcome || ""] || "bg-zinc-300"}`} />
                    <span className="font-semibold">{c.direction === "inbound" ? "Patient called" : <span className="capitalize">{c.slot} call</span>}</span>
                    <span className={c.outcome === "red_flag" ? "font-semibold text-red-600" : "text-zinc-500"}>{OUTCOME[c.outcome || c.status] || c.outcome || c.status}</span>
                    {c.started_at && <span className="ml-auto text-[11.5px] tabular-nums text-zinc-400">{ago(c.started_at)}</span>}
                  </li>
                ))}
                {scheduled.length === 0 && recent.length === 0 && <li className="px-3 py-2 text-sm text-zinc-400">No calls yet.</li>}
              </ul>
            </div>
          </motion.div>
        </div>
      </motion.section>
      {editing && <MedicineEditor patient={editing} onClose={(changed) => { setEditing(null); if (changed) refresh(); }} />}
    </div>
  );
}

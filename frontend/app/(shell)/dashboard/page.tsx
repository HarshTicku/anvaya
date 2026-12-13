"use client";
import { motion } from "framer-motion";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import Icon from "@/components/Icon";
import AdherenceChart from "@/components/dash/AdherenceChart";
import BodyMap, { summarise } from "@/components/dash/BodyMap";
import DayStrip from "@/components/dash/DayStrip";
import StockCard from "@/components/dash/StockCard";
import TodayMeds from "@/components/dash/TodayMeds";
import { RotatingWord, Waveform } from "@/components/home/fx";
import PetalVoice from "@/components/voice/PetalVoice";
import { ASK_ANVAYA } from "@/lib/features";
import { fadeUp, PatientSwitcher, Waiting } from "@/components/shell/Shared";
import { ring, type Patient } from "@/lib/api";
import { langName, useLanguages } from "@/lib/languages";
import { useApp } from "@/lib/store";

function nextCallLabel(n: Patient["next_call"]) {
  if (!n) return "—";
  const at = new Date(n.at);
  const day = at.toDateString() === new Date().toDateString() ? "Today" : "Tomorrow";
  const t = at.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  return `${day}, ${t}${n.kind === "retry" ? ` · retry #${n.attempt}` : ""}`;
}

/** Today at a glance, on one screen: who, what their body told Anvaya, today's doses, the trend and stock.
 *  Everything else lives on Alerts, Health and Calls. */
export default function Dashboard() {
  const languages = useLanguages();
  const { p, alerts, timeline, insights, offline, edit, ask } = useApp();
  const [rang, setRang] = useState<number | null>(null);
  const [ringFailed, setRingFailed] = useState(false);
  const ringNow = (id: number) => {
    setRingFailed(false);
    ring(id)
      .then(() => { setRang(id); setTimeout(() => setRang(null), 8000); })
      .catch(() => { setRingFailed(true); setTimeout(() => setRingFailed(false), 6000); });
  };
  // Set in the browser: the page is pre-rendered at build time, so a date computed during render would be stale.
  const [todayLabel, setTodayLabel] = useState("");
  useEffect(() => {
    setTodayLabel(new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" }));
  }, []);
  const symptoms = useMemo(() => summarise(timeline), [timeline]);

  if (!p) return <Waiting />;
  const open = alerts.filter((a) => !a.acknowledged_at);
  const cg = p.caregivers[0];
  const watch = insights.filter((i) => i.level === "watch").length;
  const first = p.name.split(" ")[0];

  return (
    <div className="grid lg:h-screen lg:grid-cols-[360px_minmax(0,1fr)] lg:overflow-hidden">
      {/* ── left: who, and what their body has been telling Anvaya ─────────────────── */}
      <motion.aside initial="hidden" animate="show"
        className="flex min-h-0 flex-col border-b border-zinc-100 bg-white px-6 py-6 short:py-4 lg:rounded-r-[32px] lg:border-b-0 lg:shadow-soft">
        <motion.div variants={fadeUp} className="flex items-start justify-between gap-3">
          <div>
            <h1 className="text-[26px] font-extrabold leading-tight tracking-tight tiny:text-[22px]">
              Namaste, {cg?.name.split(" ")[0] || "there"}{" "}
              <motion.span className="inline-block origin-[70%_70%]" animate={{ rotate: [0, 16, -8, 16, 0] }} transition={{ duration: 1.6, delay: 0.6 }}>👋</motion.span>
            </h1>
            <p className="mt-0.5 h-5 text-[13px] text-zinc-500">{todayLabel}</p>
          </div>
          <Link href="/alerts" title="Alerts"
            className="relative grid h-12 w-12 shrink-0 place-items-center rounded-2xl border-2 border-zinc-200 transition-all hover:-translate-y-0.5 hover:border-zinc-300">
            <Image src="/3d/bell.png" alt="Alerts" width={24} height={24} className={open.length ? "origin-top animate-[wiggle_2s_ease-in-out_infinite]" : ""} />
            {open.length > 0 && (
              <span className="absolute -right-1.5 -top-1.5 grid h-5 min-w-5 place-items-center rounded-full bg-red-500 px-1 text-[10px] font-bold tabular-nums text-white ring-2 ring-white">{open.length}</span>
            )}
          </Link>
        </motion.div>

        <motion.div variants={fadeUp} custom={1}><PatientSwitcher className="mt-4 tiny:mt-3" /></motion.div>

        <motion.div key={p.id} initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.25 }}
          className="mt-4 flex min-h-0 flex-1 flex-col tiny:mt-3">
          <div>
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0 truncate text-[16px] font-bold">{p.name}</div>
              {ASK_ANVAYA && <button onClick={() => ask({ period: "today" })} title="Hear a spoken summary of today"
                className="group flex shrink-0 items-center gap-2 rounded-full bg-ink py-1 pl-1 pr-3 text-[12px] font-bold text-white shadow-lift transition-transform hover:-translate-y-0.5">
                <span className="grid h-7 w-7 place-items-center rounded-full bg-brand text-ink transition-transform group-hover:scale-110">
                  <svg viewBox="0 0 24 24" width={12} height={12} fill="currentColor" aria-hidden><path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.5-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5Z" /></svg>
                </span>
                Hear today
                <Waveform active bars={5} className="!h-3.5 w-5 gap-[2px] [&>span]:!w-[2px]" />
              </button>}
            </div>
            <div className="mt-0.5 text-[12.5px] text-zinc-500">
              <span className="tabular-nums">{p.age}</span> yrs · {p.city} · speaks {langName(languages, p.language)}
            </div>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {p.conditions.map((c) => <span key={c} className="chip bg-zinc-100 px-2.5 py-0.5 text-[11.5px] text-zinc-600">{c}</span>)}
            </div>
          </div>

          <div className="mt-5 flex items-center justify-between tiny:mt-3">
            <h2 className="text-[15px] font-bold">Body map</h2>
            <Link href="/health" className="text-[11.5px] font-semibold text-zinc-400 transition-colors hover:text-ink">14 days · details →</Link>
          </div>
          <div className="min-h-0 flex-1"><BodyMap symptoms={symptoms} /></div>
        </motion.div>
      </motion.aside>

      {/* ── right: today, trend, stock ─────────────────────────────────────────────── */}
      <motion.section initial="hidden" animate="show" className="flex min-h-0 min-w-0 flex-col gap-4 px-5 py-5 lg:px-6 short:gap-3 short:py-3">
        <motion.header variants={fadeUp} className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="text-[12px] font-semibold uppercase tracking-label text-zinc-400 tiny:hidden">Family dashboard</div>
            <div className="text-[20px] font-extrabold tracking-tight tiny:text-[18px]">{p.name.split(" ")[0]}&apos;s day at a glance</div>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            {offline && (
              <span className="chip bg-red-50 text-red-600"><span className="h-1.5 w-1.5 rounded-full bg-red-500" />Offline</span>
            )}
            {ASK_ANVAYA && <button onClick={() => ask()} title="Ask Anvaya by voice (⌘K)"
              className="group relative hidden h-11 items-center gap-2.5 overflow-hidden rounded-full bg-ink pl-1.5 pr-2 text-left text-white shadow-lift transition-transform hover:-translate-y-0.5 sm:flex">
              <span aria-hidden className="pointer-events-none absolute inset-0 -translate-x-full animate-shine bg-gradient-to-r from-transparent via-white/10 to-transparent" />
              <PetalVoice state="idle" size={34} />
              <span className="leading-tight">
                <span className="block text-[13px] font-bold">Ask Anvaya</span>
                <span className="block w-[178px] overflow-hidden text-[11px] text-white/50 tiny:hidden">
                  <RotatingWord every={2600} words={[
                    `“How was ${first} this week?”`, "“Move the evening call to 9”",
                    `“Set ${p.medicines[0]?.brand || "the"} stock to 30”`, `“Call ${first} now”`,
                  ]} />
                </span>
              </span>
              <kbd className="ml-1 rounded-md bg-white/10 px-1.5 py-0.5 font-sans text-[10.5px] font-semibold text-white/70">⌘K</kbd>
            </button>}
            <div className="flex items-center gap-2.5 rounded-full bg-white py-1 pl-1 pr-4 shadow-soft">
              <span className="grid h-9 w-9 place-items-center rounded-full bg-brand-100"><Image src="/3d/man.png" alt="" width={26} height={26} /></span>
              <div className="leading-tight">
                <div className="text-[13px] font-bold">{cg?.name || "Caregiver"}</div>
                <div className="text-[11px] text-zinc-400">{cg ? `${cg.relation} · ${cg.city}` : "demo"}</div>
              </div>
            </div>
          </div>
        </motion.header>

        <motion.div variants={fadeUp} custom={1}>
          <DayStrip days={timeline}>
            <div className="flex flex-wrap items-center gap-2">
              <span className="mr-1 text-[12.5px] text-white/60">
                Next call <b className="font-semibold text-white">{nextCallLabel(p.next_call)}</b>
                <span className="ml-1.5 rounded-full bg-white/10 px-2 py-0.5 text-[11px]">{p.call_channel === "phone" ? "📞 Real phone" : "💻 Browser"}</span>
              </span>
              <button onClick={() => ringNow(p.id)} className="btn-lime">
                <Icon name="phone" size={14} />{ringFailed ? "Couldn't ring, try again" : rang === p.id ? (p.call_channel === "phone" ? "Calling…" : "Ringing…") : "Ring now"}
              </button>
              <Link href={`/call/${p.id}`} className="inline-flex h-9 items-center rounded-full bg-white/10 px-4 text-[13px] font-semibold text-white transition-colors hover:bg-white/20">Their phone</Link>
            </div>
          </DayStrip>
        </motion.div>

        <motion.div variants={fadeUp} custom={2}><TodayMeds p={p} /></motion.div>

        <div className="grid min-h-[180px] flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_290px] short:gap-3">
          <motion.div variants={fadeUp} custom={3} className="min-h-0">
            <AdherenceChart days={timeline} badge={
              watch ? <Link href="/health" className="chip bg-amber-50 text-amber-700 transition-colors hover:bg-amber-100"><Icon name="alert" size={12} />{watch} to watch →</Link>
                : <span className="chip bg-brand-50 text-brand-700">✓ Steady</span>} />
          </motion.div>
          <motion.div variants={fadeUp} custom={4} className="min-h-0"><StockCard p={p} onEdit={() => edit(p)} /></motion.div>
        </div>
      </motion.section>
    </div>
  );
}

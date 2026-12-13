"use client";
// The doctor's pre-visit report: one A4 page (prints as-is) in the same lime-and-ink look as the dashboard.
// On screen, "Hear the month" reads the 30-day summary aloud, with the words lighting up as they are spoken.
import { AnimatePresence, motion } from "framer-motion";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import Icon from "@/components/Icon";
import ThemeToggle from "@/components/ThemeToggle";
import { REASON_LABEL } from "@/components/StatusBadge";
import { Logo } from "@/components/Sidebar";
import PetalVoice from "@/components/voice/PetalVoice";
import { getReport, getVoiceSummary, type Report } from "@/lib/api";
import { dashboardLanguages, langName, useLanguages } from "@/lib/languages";
import { VoiceIO } from "@/lib/audio";
import { wavMs } from "@/lib/wav";

const fmt = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
const human = (s: string) => s.replace(/_/g, " ");
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const TREND: Record<string, { label: string; cls: string }> = {
  rising: { label: "↑ rising", cls: "bg-red-50 text-red-700" },
  falling: { label: "↓ easing", cls: "bg-brand-50 text-brand-700" },
  stable: { label: "→ steady", cls: "bg-zinc-100 text-zinc-600" },
};
const tone = (pct: number) => (pct >= 90 ? "text-brand-700" : pct >= 75 ? "text-amber-600" : "text-red-600");

function Title({ icon, children, note }: { icon: string; children: React.ReactNode; note?: React.ReactNode }) {
  return (
    <div className="mb-2.5 flex items-center gap-2">
      <Image src={`/3d/${icon}.png`} alt="" width={20} height={20} />
      <h2 className="text-[14px] font-extrabold tracking-tight">{children}</h2>
      {note && <span className="ml-auto text-[11px] text-zinc-400">{note}</span>}
    </div>
  );
}

function Ring({ pct }: { pct: number }) {
  const r = 26, c = 2 * Math.PI * r;
  return (
    <svg viewBox="0 0 64 64" className="h-[64px] w-[64px] -rotate-90" aria-hidden>
      <circle cx="32" cy="32" r={r} stroke="rgb(var(--c-ink) / 0.12)" strokeWidth="7" fill="none" />
      <motion.circle cx="32" cy="32" r={r} stroke="rgb(var(--c-ink))" strokeWidth="7" fill="none" strokeLinecap="round" strokeDasharray={c}
        initial={{ strokeDashoffset: c }} animate={{ strokeDashoffset: c * (1 - pct / 100) }} transition={{ duration: 1.1, ease: [0.22, 1, 0.36, 1] }} />
    </svg>
  );
}

/** Reads the month aloud. Playback only, so it never asks for the microphone. */
function useListen(pid: number) {
  const [lang, setLang] = useState("en");
  const [state, setState] = useState<"idle" | "loading" | "speaking">("idle");
  const [text, setText] = useState("");
  const [spoken, setSpoken] = useState(0);
  const voice = useRef<VoiceIO | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const run = useRef(0);

  const stop = () => {
    run.current += 1;
    voice.current?.stopPlayback();
    if (timer.current) clearInterval(timer.current);
    setState("idle");
  };
  useEffect(() => () => { stop(); voice.current?.close(); voice.current = null; }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const play = async (l = lang) => {
    stop();
    const my = run.current;
    setState("loading");
    try {
      const out = await getVoiceSummary(pid, "month", l);
      if (run.current !== my) return;
      const words = out.reply.split(/\s+/).filter(Boolean).length;
      const dur = wavMs(out.audio_b64) ?? words * 390;
      setText(out.reply);
      setSpoken(0);
      setState("speaking");
      const t0 = performance.now();
      timer.current = setInterval(() => setSpoken(Math.min(words, Math.ceil(((performance.now() - t0) / dur) * words))), 70);
      await (voice.current ||= new VoiceIO()).play(out.audio_b64, out.reply, l, { bargeIn: false });
      if (run.current !== my) return;
      if (timer.current) clearInterval(timer.current);
      setSpoken(words);
      setState("idle");
    } catch {
      if (run.current === my) setState("idle");
    }
  };
  return { lang, setLang: (l: string) => { setLang(l); if (state !== "idle") play(l); }, state, text, spoken, play, stop };
}

export default function ReportPage({ params }: { params: { id: string } }) {
  const languages = useLanguages();
  const pid = Number(params.id);
  const [r, setR] = useState<Report | null>(null);
  const [failed, setFailed] = useState(false);
  const [today, setToday] = useState("");
  const listen = useListen(pid);
  useEffect(() => {
    getReport(pid).then(setR).catch(() => setFailed(true));
    setToday(new Date().toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" }));
  }, [pid]);

  if (!r) {
    return (
      <main className="grid min-h-screen place-items-center bg-paper">
        <div className="flex flex-col items-center gap-4 text-[13px] text-zinc-500">
          {failed ? <>Couldn&apos;t load the report. Is the backend running?</> : <><PetalVoice state="thinking" size={72} />Preparing the report…</>}
        </div>
      </main>
    );
  }

  const missed = r.adherence.reduce((a, b) => a + b.missed, 0);
  const reasons = Object.entries(r.missed_reasons).sort((a, b) => b[1] - a[1]);
  const topReason = reasons[0]?.[0];
  const maxReason = Math.max(1, ...reasons.map(([, v]) => v));
  const watch = r.insights.filter((i) => i.level === "watch").length;
  const words = listen.text.split(/\s+/).filter(Boolean);

  return (
    <div className="min-h-screen bg-paper pb-28 pt-5 print:bg-white print:p-0">
      {/* Toolbar */}
      <div className="no-print sticky top-3 z-20 mx-3 mb-5 flex max-w-[210mm] items-center gap-1.5 rounded-full bg-white/80 p-1.5 shadow-soft ring-1 ring-line backdrop-blur sm:mx-auto sm:gap-2">
        <Link href="/dashboard" aria-label="Back to dashboard" className="inline-flex h-10 items-center gap-1.5 rounded-full px-3 text-[13px] font-semibold text-zinc-500 transition-colors hover:bg-zinc-100 hover:text-ink sm:px-4">
          <Icon name="arrow-left" size={15} /> <span className="hidden sm:inline">Dashboard</span>
        </Link>
        <ThemeToggle className="ml-auto" />
        <div className="flex rounded-full bg-zinc-100 p-1 text-[12px] font-bold" role="group" aria-label="Language">
          {dashboardLanguages(languages).map(({ code: l, assistant }) => (
            <button key={l} onClick={() => listen.setLang(l)} className={`relative rounded-full px-3 py-1 ${listen.lang === l ? "text-white" : "text-zinc-500 hover:text-ink"}`}>
              {listen.lang === l && <motion.span layoutId="rep-lang" className="absolute inset-0 rounded-full bg-ink" />}
              <span className="relative">{assistant!.label}</span>
            </button>
          ))}
        </div>
        <button onClick={() => (listen.state === "idle" ? listen.play() : listen.stop())}
          className="group inline-flex h-10 items-center gap-2 rounded-full bg-ink pl-1.5 pr-4 text-[13px] font-bold text-white shadow-lift transition-transform hover:-translate-y-0.5">
          <PetalVoice state={listen.state === "speaking" ? "speaking" : listen.state === "loading" ? "thinking" : "idle"} size={32} />
          {listen.state === "idle" ? <><span className="sm:hidden">Hear</span><span className="hidden sm:inline">Hear the month</span></> : "Stop"}
        </button>
        <button onClick={() => window.print()} aria-label="Print or save as PDF" className="btn-lime h-10 px-3 sm:px-4">
          <Icon name="printer" size={15} /> <span className="hidden sm:inline">Print / PDF</span>
        </button>
      </div>

      <motion.main initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
        className="print-exact mx-3 max-w-[210mm] rounded-[30px] bg-white p-5 text-[12.5px] sm:mx-auto sm:p-8 leading-snug text-ink shadow-soft print:max-w-none print:rounded-none print:p-0 print:shadow-none">

        {/* Header band */}
        <header className="relative overflow-hidden rounded-[24px] bg-ink px-5 py-5 text-white sm:px-7 sm:py-6">
          <div aria-hidden className="pointer-events-none absolute -right-16 -top-24 h-64 w-64 rounded-full bg-brand/30 blur-3xl print:hidden" />
          <div aria-hidden className="pointer-events-none absolute inset-0 [background-image:radial-gradient(rgba(255,255,255,0.07)_1px,transparent_1px)] [background-size:18px_18px] print:hidden" />
          <div className="relative flex flex-col gap-4 sm:flex-row sm:items-start sm:gap-5">
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2 text-[10.5px] font-bold uppercase tracking-[0.18em] text-brand">
                <span className="grid h-6 w-6 place-items-center rounded-lg bg-brand text-ink"><Logo className="h-3.5 w-3.5" /></span>
                Anvaya · Pre-visit report
              </div>
              <h1 className="mt-3 text-[26px] font-extrabold sm:text-[30px] leading-none tracking-tight">{r.patient.name}<span className="text-white/40">, {r.patient.age}</span></h1>
              <div className="mt-1.5 text-[12.5px] text-white/60">{r.patient.city} · speaks {langName(languages, r.patient.language)} · cared for by {r.patient.caregivers.join(", ")}</div>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {r.patient.conditions.map((c) => <span key={c} className="rounded-full bg-white/10 px-2.5 py-0.5 text-[11.5px] font-semibold">{c}</span>)}
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-3 border-t border-white/10 pt-3 sm:flex-col sm:items-end sm:gap-2 sm:border-0 sm:pt-0 sm:text-right">
              <Image src="/3d/old_woman.png" alt="" width={58} height={58} className="h-10 w-10 drop-shadow-lg sm:h-[58px] sm:w-[58px]" />
              <div>
                <div className="text-[11px] text-white/50">Period</div>
                <div className="text-[13px] font-bold tabular-nums">{fmt(r.period.from)} – {fmt(r.period.to)}</div>
              </div>
            </div>
          </div>
        </header>
        {r.patient.notes && (
          <div className="mt-3 flex items-start gap-2.5 rounded-2xl bg-brand-50 px-4 py-2.5 text-[12px] text-brand-700">
            <Image src="/3d/stethoscope.png" alt="" width={18} height={18} className="mt-px shrink-0" />
            <span><b className="font-bold">Last instructions:</b> {r.patient.notes}</span>
          </div>
        )}

        {/* KPIs */}
        <section className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4 print:break-inside-avoid">
          <div className="flex items-center gap-2.5 rounded-[20px] bg-brand p-3.5 text-ink">
            <div className="relative grid place-items-center">
              <Ring pct={r.overall_pct} />
              <span className="absolute text-[14px] font-extrabold tabular-nums">{r.overall_pct}%</span>
            </div>
            <div className="min-w-0 leading-tight sm:whitespace-nowrap"><div className="text-[12.5px] font-bold">doses taken</div><div className="text-[10.5px] text-ink/60">self-reported</div></div>
          </div>
          {[
            { icon: "telephone_receiver", big: `${r.calls.completed}/${r.calls.scheduled}`, label: "calls answered", cls: "bg-paper" },
            { icon: "pill", big: String(missed), label: topReason ? `doses missed · mostly ${REASON_LABEL[topReason] || human(topReason)}` : "doses missed", cls: "bg-paper" },
            { icon: "bell", big: String(r.red_flags.length), label: r.red_flags.length === 1 ? "red-flag event" : "red-flag events", cls: r.red_flags.length ? "bg-red-50 text-red-800" : "bg-paper" },
          ].map((k) => (
            <div key={k.label} className={`rounded-[20px] p-3.5 ${k.cls}`}>
              <div className="flex items-start justify-between">
                <span className="text-[26px] font-extrabold leading-none tracking-tight tabular-nums">{k.big}</span>
                <Image src={`/3d/${k.icon}.png`} alt="" width={24} height={24} />
              </div>
              <div className="mt-1.5 text-[11.5px] font-medium leading-tight text-zinc-500">{k.label}</div>
            </div>
          ))}
        </section>

        {/* Adherence */}
        <section className="mt-6 print:break-inside-avoid">
          <Title icon="pill" note={<span className="flex items-center gap-3">
            {[["bg-brand-500", "taken"], ["bg-amber-400", "partial"], ["bg-red-500", "missed"], ["bg-zinc-300", "unclear"]].map(([c, t]) => (
              <span key={t} className="flex items-center gap-1"><span className={`h-2 w-2 rounded-full ${c}`} />{t}</span>
            ))}
          </span>}>Medicine adherence</Title>
          <div className="space-y-2">
            {r.adherence.map((a, i) => {
              const total = Math.max(1, a.taken + a.partial + a.missed + a.unclear);
              return (
                <div key={a.medicine_id} className="grid grid-cols-[minmax(0,1fr)_52px] items-center gap-x-4 gap-y-2 rounded-2xl px-3 py-2 ring-1 ring-zinc-100 sm:grid-cols-[250px_minmax(0,1fr)_52px]">
                  <div className="min-w-0">
                    <div className="truncate text-[13px] font-bold">{a.brand} <span className="font-semibold text-zinc-400">{a.dose}</span></div>
                    <div className="truncate text-[11px] text-zinc-500">for {a.purpose} · {a.taken} taken · {a.partial} partial · <span className={a.missed ? "font-semibold text-red-600" : ""}>{a.missed} missed</span>{a.unclear ? ` · ${a.unclear} unclear` : ""}</div>
                  </div>
                  <div className="col-span-2 row-start-2 flex h-3 overflow-hidden rounded-full bg-zinc-100 sm:col-span-1 sm:row-start-auto">
                    {[[a.taken, "bg-brand-500"], [a.partial, "bg-amber-400"], [a.missed, "bg-red-500"], [a.unclear, "bg-zinc-300"]].map(([n, c], j) => (
                      <motion.div key={j} className={`h-full ${c}`} initial={{ width: 0 }} animate={{ width: `${((n as number) / total) * 100}%` }}
                        transition={{ duration: 0.9, delay: 0.2 + i * 0.1, ease: [0.22, 1, 0.36, 1] }} />
                    ))}
                  </div>
                  <div className={`text-right text-[16px] font-extrabold tabular-nums ${tone(a.pct)}`}>{a.pct}%</div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Patterns */}
        {r.insights.length > 0 && (
          <section className="mt-6 print:break-inside-avoid">
            <Title icon="brain" note={watch ? `${watch} to review · last 14 days` : "last 14 days"}>Patterns for review</Title>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {r.insights.map((i) => (
                <div key={`${i.kind}-${i.medicine_id ?? ""}-${i.title}`}
                  className={`rounded-2xl p-3 ${i.level === "watch" ? "bg-amber-50/70 ring-1 ring-amber-100" : "bg-paper"}`}>
                  <div className="flex items-start gap-2">
                    <span className={`mt-1 h-2 w-2 shrink-0 rounded-full ${i.level === "watch" ? "bg-amber-500" : "bg-zinc-300"}`} />
                    <div>
                      <div className="text-[12.5px] font-bold leading-snug">{i.title}</div>
                      <div className="mt-0.5 text-[11.5px] leading-snug text-zinc-500">{i.detail}</div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        <div className="mt-6 grid grid-cols-1 gap-6 sm:grid-cols-2 print:break-inside-avoid">
          <section>
            <Title icon="spiral_calendar">Why doses were missed</Title>
            {reasons.length === 0 ? <p className="text-zinc-500">No reasons recorded.</p> : (
              <div className="space-y-1.5">
                {reasons.map(([k, v], i) => (
                  <div key={k} className="grid grid-cols-[92px_minmax(0,1fr)_28px] items-center gap-2.5">
                    <span className="text-zinc-600">{cap(REASON_LABEL[k] || human(k))}</span>
                    <div className="h-2.5 rounded-full bg-zinc-100">
                      <motion.div className={`h-full rounded-full ${i === 0 ? "bg-ink" : "bg-zinc-400"}`} initial={{ width: 0 }} animate={{ width: `${(v / maxReason) * 100}%` }}
                        transition={{ duration: 0.8, delay: 0.3 + i * 0.08 }} />
                    </div>
                    <span className="text-right font-bold tabular-nums">{v}×</span>
                  </div>
                ))}
              </div>
            )}

            <div className="mt-5"><Title icon="green_heart">Well-being</Title></div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {[
                { icon: "sleeping_face", n: r.wellbeing.sleep_bad_days, t: "poor sleep" },
                { icon: "green_salad", n: r.wellbeing.appetite_bad_days, t: "low appetite" },
              ].map((w) => (
                <div key={w.t} className="flex items-center gap-2.5 rounded-2xl bg-paper p-2.5">
                  <Image src={`/3d/${w.icon}.png`} alt="" width={26} height={26} />
                  <div className="leading-tight"><b className="text-[15px] font-extrabold tabular-nums">{w.n}</b> <span className="text-zinc-500">day{w.n === 1 ? "" : "s"}</span><div className="text-[11px] text-zinc-500">{w.t}</div></div>
                </div>
              ))}
            </div>
          </section>

          <section>
            <Title icon="anatomical_heart">Symptom trends</Title>
            {r.symptoms.length === 0 ? <p className="text-zinc-500">None reported.</p> : (
              <div className="space-y-1.5">
                {r.symptoms.map((s) => (
                  <div key={s.name} className="flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 ring-1 ring-zinc-100">
                    <span className="font-bold">{cap(human(s.name))}</span>
                    <span className="font-extrabold tabular-nums">{s.count}×</span>
                    <span className="text-[11px] text-zinc-400 tabular-nums">{fmt(s.first)}–{fmt(s.last)}</span>
                    <span className={`ml-auto rounded-full px-2 py-0.5 text-[11px] font-bold ${TREND[s.trend]?.cls || "bg-zinc-100 text-zinc-600"}`}>{TREND[s.trend]?.label || s.trend}</span>
                  </div>
                ))}
              </div>
            )}

            <div className="mt-5"><Title icon="pill" note="gap > 2 highlighted">Pill counts vs reported doses</Title></div>
            {r.pill_counts.length === 0 ? <p className="text-zinc-500">No counts taken in this period.</p> : (
              <table className="w-full tabular-nums">
                <thead className="text-left text-[10.5px] font-bold uppercase tracking-wider text-zinc-400">
                  <tr><th className="pb-1">Date</th><th className="pb-1">Medicine</th><th className="pb-1 text-right">Expected</th><th className="pb-1 text-right">Counted</th></tr>
                </thead>
                <tbody>
                  {r.pill_counts.map((c, i) => (
                    <tr key={i} className="border-t border-zinc-100">
                      <td className="py-1">{fmt(c.date)}</td><td className="font-semibold">{c.brand}</td>
                      <td className="text-right">{c.expected}</td>
                      <td className="text-right">
                        <span className={c.mismatch ? "rounded-full bg-amber-100 px-2 py-0.5 font-bold text-amber-800" : ""}>{c.reported}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </div>

        {/* Red flags */}
        <section className="mt-6 print:break-inside-avoid">
          <Title icon="bell">Red-flag events</Title>
          {r.red_flags.length === 0 ? (
            <div className="flex items-center gap-2.5 rounded-2xl bg-brand-50 px-4 py-2.5 text-brand-700">
              <Image src="/3d/shield.png" alt="" width={20} height={20} />None in this period.
            </div>
          ) : (
            <div className="space-y-1.5">
              {r.red_flags.map((f, i) => (
                <div key={i} className="flex items-start gap-3 rounded-2xl bg-red-50 px-4 py-2.5 ring-1 ring-red-100">
                  <span className="shrink-0 rounded-full bg-red-500 px-2 py-0.5 text-[11px] font-bold text-white tabular-nums">{fmt(f.date)}</span>
                  <span className="text-red-900">
                    {f.message}
                    {f.acknowledged_minutes !== null && <span className="text-red-700/70"> Family acknowledged in <b className="tabular-nums">{f.acknowledged_minutes}</b> min.</span>}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Quotes */}
        {r.concerns.length > 0 && (
          <section className="mt-6 print:break-inside-avoid">
            <Title icon="speaking_head">In the patient&apos;s words</Title>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              {r.concerns.map((c, i) => (
                <figure key={i} className="relative rounded-[20px] rounded-tl-md bg-paper px-4 pb-3 pt-4">
                  <span aria-hidden className="absolute -top-1 left-3 font-serif text-[40px] leading-none text-brand-500">&ldquo;</span>
                  <blockquote className="text-[13px] font-semibold leading-snug">{c.quote_en || c.quote}</blockquote>
                  <figcaption className="mt-1.5 text-[11px] text-zinc-500">
                    {c.quote_en && c.quote && c.quote !== c.quote_en ? <>Said: <i>{c.quote}</i> · </> : !c.quote_en ? <>(translation unavailable) · </> : null}
                    <span className="tabular-nums">{fmt(c.date)}</span>
                  </figcaption>
                </figure>
              ))}
            </div>
          </section>
        )}

        <footer className="mt-7 flex items-start gap-3 border-t border-zinc-100 pt-3 text-[10.5px] leading-relaxed text-zinc-500">
          <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-brand text-white"><Logo className="h-4 w-4" /></span>
          <p>
            Self-reported by the patient during short daily voice calls with Anvaya{today && <>, prepared {today}</>}. Not a diagnosis.
            Anvaya never changes doses. Pill counts are cross-checked against reported doses; please also confirm against clinic readings.
          </p>
        </footer>
      </motion.main>

      {/* Live caption while the month is read aloud */}
      <AnimatePresence>
        {listen.state !== "idle" && (
          <motion.div initial={{ opacity: 0, y: 30 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 30 }} transition={{ type: "spring", stiffness: 260, damping: 26 }}
            className="no-print fixed inset-x-0 bottom-5 z-30 mx-auto flex w-[min(760px,calc(100%-24px))] items-center gap-4 rounded-[26px] bg-ink px-4 py-3.5 text-white shadow-2xl ring-1 ring-white/10">
            <PetalVoice state={listen.state === "speaking" ? "speaking" : "thinking"} size={56} />
            <p className="min-w-0 flex-1 text-[14px] font-semibold leading-snug">
              {listen.state === "loading" ? <span className="text-white/50">Getting the month ready…</span>
                : words.map((w, i) => <span key={i} className={`transition-colors duration-200 ${i < listen.spoken ? "text-white" : "text-white/30"}`}>{w} </span>)}
            </p>
            <button onClick={listen.stop} aria-label="Stop" className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-white/10 transition hover:bg-white/20">
              <Icon name="x" size={16} />
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

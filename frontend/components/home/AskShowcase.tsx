"use client";
// Home: "For the family, just ask". A scripted, auto-playing preview of Ask Anvaya (the real one opens from
// the button, or ⌘K): a spoken weekly summary, then two changes that only happen after a "haan".
import { AnimatePresence, motion, useInView } from "framer-motion";
import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import Icon from "@/components/Icon";
import { Logo } from "@/components/Sidebar";
import PetalVoice from "@/components/voice/PetalVoice";
import type { OrbState } from "@/components/voice/Orb";
import { useApp } from "@/lib/store";

type Scene = {
  said: string; reply: string;
  card?: { title: string; icon: string; before: string; after: string }; confirm?: string;
};
const SCENES: Scene[] = [
  { said: "How was Maa this week?",
    reply: "This week, Kamla took 80% of doses. Amlodipine was missed 4 times, mostly because of a side effect. For anything medical, please check with the doctor." },
  { said: "Shaam ka call 9 baje kar do",
    reply: "Main yeh badlav karungi: shaam ka call 9:00 PM. Kar doon?",
    card: { title: "Evening call", icon: "telephone_receiver", before: "8:00 PM", after: "9:00 PM" }, confirm: "Haan" },
  { said: "Set Amlodipine stock to 30",
    reply: "I'll change: Amlodipine stock to 30 tablets. Shall I go ahead?",
    card: { title: "Amlodipine stock", icon: "pill", before: "4 tablets", after: "30 tablets" }, confirm: "Yes" },
];
const LEN = 8400;                       // ms per scene
const SPEAK: [number, number] = [1600, 4600];
const CONFIRM = 5300, SAVED = 6000;

function stateAt(t: number, s: Scene): OrbState {
  if (t < 900) return "listening";
  if (t < SPEAK[0]) return "thinking";
  if (t < SPEAK[1]) return "speaking";
  if (s.confirm && t >= CONFIRM - 500 && t < CONFIRM + 200) return "listening";
  if (s.confirm && t >= CONFIRM + 200 && t < SAVED) return "thinking";
  return "idle";
}

const PROMISES = [
  { icon: "speaking_head", t: "Hear the day in 20 seconds", d: "Doses, symptoms, alerts and stock, spoken from what was recorded." },
  { icon: "pill", t: "Change the plan by voice", d: "Stock, call times, medicine times, doses, alert limits, or ring now." },
  { icon: "shield", t: "Nothing changes until you say yes", d: "Every change shows before → after, and can be undone." },
];

export default function AskShowcase() {
  const { ask } = useApp();
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { margin: "-120px" });
  const [n, setN] = useState(0);
  const [t, setT] = useState(0);
  const [run, setRun] = useState(0); // bumped to restart the current example

  useEffect(() => {
    if (!inView) return;
    const start = performance.now() - t;
    const id = setInterval(() => {
      const el = performance.now() - start;
      if (el >= LEN) { setN((x) => (x + 1) % SCENES.length); setT(0); clearInterval(id); return; }
      setT(el);
    }, 80);
    return () => clearInterval(id);
  }, [inView, n, run]); // eslint-disable-line react-hooks/exhaustive-deps

  const s = SCENES[n];
  const st = stateAt(t, s);
  const words = s.reply.split(" ");
  const spoken = Math.ceil(Math.min(1, Math.max(0, (t - SPEAK[0]) / (SPEAK[1] - SPEAK[0]))) * words.length);
  const level = st === "listening" ? 0.45 + 0.35 * Math.sin(t / 70) : 0;
  const saved = !!s.card && t >= SAVED;

  return (
    <section ref={ref} className="relative overflow-hidden rounded-[36px] bg-ink p-7 text-white shadow-lift lg:p-10">
      <div aria-hidden className="pointer-events-none absolute -right-32 -top-32 h-[420px] w-[420px] animate-drift rounded-full bg-brand/20 blur-[100px]" />
      <div aria-hidden className="pointer-events-none absolute inset-0 [background-image:radial-gradient(rgba(255,255,255,0.07)_1px,transparent_1px)] [background-size:22px_22px] [mask-image:radial-gradient(ellipse_60%_60%_at_70%_50%,black,transparent)]" />

      <div className="relative grid items-center gap-10 lg:grid-cols-[0.9fr_1.1fr]">
        <div>
          <span className="chip bg-white/[0.07] py-1.5 pl-1.5 text-[12px] text-white/80 ring-1 ring-white/10">
            <span className="rounded-full bg-brand px-2 py-0.5 text-[10.5px] font-bold text-ink">New</span> For the family
          </span>
          <h2 className="mt-4 text-[32px] font-extrabold leading-[1.1] tracking-tight lg:text-[40px]">
            Don&apos;t read the dashboard.<br /><span className="text-brand">Just ask Anvaya.</span>
          </h2>
          <p className="mt-3 max-w-md text-[14.5px] leading-relaxed text-white/60">
            The patient talks to Anvaya on the phone. Now the family can talk to it too, in English or Hinglish.
          </p>
          <div className="mt-6 space-y-3">
            {PROMISES.map((p, i) => (
              <motion.div key={p.t} initial={{ opacity: 0, x: -12 }} whileInView={{ opacity: 1, x: 0 }} viewport={{ once: true }} transition={{ delay: 0.1 + i * 0.1 }}
                className="flex items-start gap-3">
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-white/[0.07] ring-1 ring-white/10"><Image src={`/3d/${p.icon}.png`} alt="" width={24} height={24} /></span>
                <div><div className="text-[14.5px] font-bold">{p.t}</div><div className="text-[12.5px] text-white/50">{p.d}</div></div>
              </motion.div>
            ))}
          </div>
          <button onClick={() => ask()} className="btn-lime relative mt-7 h-12 overflow-hidden px-6 text-[14px]">
            <span aria-hidden className="pointer-events-none absolute inset-y-0 left-0 w-1/3 animate-shine bg-gradient-to-r from-transparent via-white/60 to-transparent" />
            <span className="relative flex items-center gap-2">Try Ask Anvaya <kbd className="rounded-md bg-ink/10 px-1.5 py-0.5 font-sans text-[11px]">⌘K</kbd></span>
          </button>
        </div>

        {/* the preview window */}
        <div className="relative rounded-[28px] bg-white/[0.05] p-5 ring-1 ring-white/10 backdrop-blur">
          <div className="flex items-center gap-2.5">
            <span className="grid h-8 w-8 place-items-center rounded-xl bg-gradient-to-b from-brand-300 to-brand-500 text-white"><Logo className="h-4 w-4" /></span>
            <div className="text-[13.5px] font-bold">Ask Anvaya</div>
            <span className="ml-auto flex items-center gap-1.5 rounded-full bg-white/[0.07] py-0.5 pl-0.5 pr-2.5 text-[11.5px] font-semibold text-white/70">
              <Image src="/3d/old_woman.png" alt="" width={20} height={20} /> Kamla
            </span>
          </div>

          <div className="mt-4 grid min-h-[300px] gap-5 sm:grid-cols-[150px_minmax(0,1fr)]">
            <div className="flex flex-col items-center text-center">
              <PetalVoice state={st} level={level} size={136} />
              <div className="mt-2 text-[12.5px] font-bold text-white/80">
                {{ idle: "Tap to talk", listening: "Listening…", thinking: "Thinking…", speaking: "Speaking…" }[st]}
              </div>
            </div>

            <div className="min-w-0">
              <AnimatePresence mode="wait">
                <motion.div key={n} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.35 }}>
                  <div className="ml-auto w-fit max-w-[90%] rounded-[18px] rounded-br-md bg-brand px-3.5 py-2 text-[13.5px] font-semibold text-ink">
                    <span className="mr-1.5 text-[10px] font-bold uppercase tracking-[0.14em] text-ink/50">Rohan</span>“{s.said}”
                  </div>

                  {t >= SPEAK[0] && (
                    <p className="mt-4 text-[17px] font-bold leading-snug">
                      {words.map((w, i) => <span key={i} className={`transition-colors duration-200 ${i < spoken ? "text-white" : "text-white/25"}`}>{w} </span>)}
                    </p>
                  )}

                  {!s.card && t >= 3000 && (
                    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="mt-4 flex items-center gap-4">
                      <svg viewBox="0 0 60 60" className="h-16 w-16 -rotate-90" aria-hidden>
                        <circle cx="30" cy="30" r="24" stroke="rgba(255,255,255,0.1)" strokeWidth="6" fill="none" />
                        <motion.circle cx="30" cy="30" r="24" stroke="#8fd14f" strokeWidth="6" fill="none" strokeLinecap="round" strokeDasharray={150.8}
                          initial={{ strokeDashoffset: 150.8 }} animate={{ strokeDashoffset: 150.8 * 0.2 }} transition={{ duration: 1, ease: [0.22, 1, 0.36, 1] }} />
                      </svg>
                      <div className="flex flex-wrap gap-1.5">
                        <span className="chip bg-red-400/15 py-1 text-[11.5px] text-red-200">Amlodipine missed 4×</span>
                        <span className="chip bg-amber-300/15 py-1 text-[11.5px] text-amber-200">Dizziness 3×</span>
                        <span className="chip bg-brand/15 py-1 text-[11.5px] text-brand">80% this week</span>
                      </div>
                    </motion.div>
                  )}

                  {s.card && t >= 3000 && (
                    <motion.div initial={{ opacity: 0, y: 10, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }}
                      className="relative mt-4 overflow-hidden rounded-[20px] bg-white/[0.06] p-4 ring-1 ring-white/10">
                      {saved && <motion.div initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: 0.6 }} className="absolute inset-0 origin-left bg-gradient-to-r from-brand/25 to-brand/5" />}
                      <div className="relative flex items-center gap-2 text-[10.5px] font-bold uppercase tracking-[0.14em] text-white/50">
                        <Image src={`/3d/${s.card.icon}.png`} alt="" width={16} height={16} />{s.card.title}
                        {saved && <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} className="ml-auto grid h-5 w-5 place-items-center rounded-full bg-brand text-ink"><Icon name="check" size={11} /></motion.span>}
                      </div>
                      <div className="relative mt-1.5 flex items-center gap-3 text-[19px] font-extrabold">
                        <span className="text-white/35 line-through">{s.card.before}</span><span className="text-brand">→</span><span className="text-brand">{s.card.after}</span>
                      </div>
                    </motion.div>
                  )}

                  {s.confirm && t >= CONFIRM && (
                    <motion.div initial={{ opacity: 0, y: 8, scale: 0.9 }} animate={{ opacity: 1, y: 0, scale: 1 }}
                      className="ml-auto mt-3 w-fit rounded-[18px] rounded-br-md bg-brand px-3.5 py-1.5 text-[13.5px] font-bold text-ink">“{s.confirm}”</motion.div>
                  )}
                  {saved && <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="mt-2 text-[12px] font-semibold text-brand">Saved · Undo</motion.div>}
                </motion.div>
              </AnimatePresence>
            </div>
          </div>

          <div className="mt-3 flex gap-1.5">
            {SCENES.map((_, i) => (
              <button key={i} onClick={() => { setN(i); setT(0); setRun((r) => r + 1); }} aria-label={`Example ${i + 1}`} className="h-1.5 flex-1 overflow-hidden rounded-full bg-white/10">
                <span className="block h-full rounded-full bg-brand" style={{ width: i < n ? "100%" : i === n ? `${(t / LEN) * 100}%` : "0%" }} />
              </button>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

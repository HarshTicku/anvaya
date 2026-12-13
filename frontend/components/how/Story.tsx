"use client";
// "How it works" as a short film: one answer ("Nahi li… chakkar aata hai") travels from Kamla ji's phone
// to her son, her dashboard and her doctor; then her son asks Anvaya back, by voice. Scenes run on a single timeline, so it can be paused and
// scrubbed like a video. Everything is drawn on a fixed 1000×540 canvas and scaled to fit.
import { AnimatePresence, motion } from "framer-motion";
import Image from "next/image";
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import Icon from "@/components/Icon";
import { Logo } from "@/components/Sidebar";
import { Emoji, Waveform } from "@/components/home/fx";
import PetalVoice from "@/components/voice/PetalVoice";
import type { OrbState } from "@/components/voice/Orb";

const W = 1000, H = 540;
const EASE = [0.22, 1, 0.36, 1] as const;
const clamp = (x: number) => Math.min(1, Math.max(0, x));
/** Progress of `p` between a and b, 0..1. */
const seg = (p: number, a: number, b: number) => clamp((p - a) / (b - a));

type SceneId = "ring" | "talk" | "listen" | "safety" | "understand" | "reply" | "share" | "ask" | "end";
const SCENES: { id: SceneId; dur: number; chapter: string; icon: string; title: string; sub: string }[] = [
  { id: "ring", dur: 4800, chapter: "Call", icon: "telephone_receiver", title: "8:00 AM. Kamla ji's phone rings.", sub: "Anvaya calls at the time her family chose. Any phone works. No app." },
  { id: "talk", dur: 5000, chapter: "Talk", icon: "speaking_head", title: "She just talks.", sub: "In Hindi, Tamil, Marathi or English, however she likes to speak." },
  { id: "listen", dur: 5000, chapter: "Listen", icon: "ear", title: "Anvaya listens, and writes it down.", sub: "It waits until she has finished, then turns her voice into text." },
  { id: "safety", dur: 5200, chapter: "Safety", icon: "shield", title: "Safety comes first.", sub: "Fixed rules listen for danger signs. They work even if AI is down." },
  { id: "understand", dur: 5200, chapter: "Understand", icon: "brain", title: "Then it understands the answer.", sub: "AI turns her words into a simple note. It never talks to her on its own." },
  { id: "reply", dur: 5400, chapter: "Reply", icon: "pill", title: "The script picks what to say next.", sub: "Every line is written in advance, so Anvaya never diagnoses or changes a dose." },
  { id: "share", dur: 6200, chapter: "Share", icon: "green_heart", title: "Everyone who cares, knows.", sub: "Her son on WhatsApp, the family dashboard, and the doctor's report." },
  { id: "ask", dur: 7600, chapter: "Ask", icon: "ear", title: "Later, Rohan just asks.", sub: "Anvaya answers out loud from the diary, and changes the plan only after he says yes." },
  { id: "end", dur: 5000, chapter: "Recap", icon: "folded_hands", title: "", sub: "" },
];
const STARTS = SCENES.reduce<number[]>((a, _, i) => [...a, i ? a[i - 1] + SCENES[i - 1].dur : 0], []);
const TOTAL = STARTS[STARTS.length - 1] + SCENES[SCENES.length - 1].dur;
const CHAPTERS = SCENES.slice(0, -1);

const mmss = (ms: number) => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;

/* ───────────────────────── small pieces ───────────────────────── */

function Appear({ show, children, className = "", from = 14 }: { show: boolean; children: ReactNode; className?: string; from?: number }) {
  return (
    <AnimatePresence>
      {show && (
        <motion.div initial={{ opacity: 0, y: from, scale: 0.96 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0 }}
          transition={{ type: "spring", stiffness: 260, damping: 22 }} className={className}>
          {children}
        </motion.div>
      )}
    </AnimatePresence>
  );
}

/** A straight connector with a light running along it. */
function Beam({ active, w = 120 }: { active: boolean; w?: number }) {
  return (
    <div className="relative h-[3px] shrink-0 overflow-hidden rounded-full bg-white/10" style={{ width: w }}>
      {active && <span className="absolute inset-y-0 left-0 w-1/4 animate-beam rounded-full bg-gradient-to-r from-transparent via-brand to-transparent" />}
    </div>
  );
}

function Panel({ children, className = "", light = false }: { children: ReactNode; className?: string; light?: boolean }) {
  return <div className={`rounded-[26px] ${light ? "bg-white text-ink shadow-2xl" : "bg-white/[0.06] text-white ring-1 ring-white/10"} ${className}`}>{children}</div>;
}
const Label = ({ children, dark = false }: { children: ReactNode; dark?: boolean }) =>
  <div className={`text-[11px] font-bold uppercase tracking-[0.16em] ${dark ? "text-zinc-400" : "text-white/40"}`}>{children}</div>;

function MiniPhone({ answered }: { answered: boolean }) {
  return (
    <div className="relative">
      {!answered && [0, 0.6, 1.2].map((d) => (
        <span key={d} className="absolute inset-0 animate-ping2 rounded-[34px] border-2 border-brand/60" style={{ animationDelay: `${d}s` }} />
      ))}
      <div className={`relative h-[270px] w-[146px] rounded-[34px] bg-[#0b100d] p-[7px] shadow-2xl ring-1 ring-white/15 ${answered ? "" : "animate-[wiggle_1.2s_ease-in-out_infinite]"}`}>
        <div className="flex h-full flex-col items-center rounded-[28px] bg-gradient-to-b from-[#2f4133] to-[#0f1611] pt-9 text-white">
          <span className="grid h-14 w-14 place-items-center rounded-full bg-gradient-to-b from-brand-300 to-brand-500 shadow-glow"><Logo /></span>
          <div className="mt-2 text-[15px] font-bold">Anvaya</div>
          <div className="text-[10.5px] text-white/55">{answered ? "Connected" : "calling…"}</div>
          <div className="mb-6 mt-auto flex gap-6">
            {!answered && <span className="grid h-10 w-10 place-items-center rounded-full bg-red-500"><Icon name="phone-off" size={16} /></span>}
            <motion.span layout className={`grid h-10 w-10 place-items-center rounded-full bg-brand text-ink ${answered ? "shadow-glow" : "animate-bounce"}`}>
              <Icon name="phone" size={16} />
            </motion.span>
          </div>
        </div>
      </div>
    </div>
  );
}

/* ───────────────────────── scenes ───────────────────────── */

function Ring({ p }: { p: number }) {
  const rise = seg(p, 0, 0.45);
  return (
    <div className="flex h-full items-center justify-center gap-20">
      <div className="flex w-[180px] flex-col items-center" style={{ transform: `translateY(${(1 - rise) * 40}px)`, opacity: 0.2 + rise * 0.8 }}>
        <Emoji name="sun" size={96} eager />
        <div className="mt-2 text-[46px] font-extrabold tabular-nums leading-none text-white">8:00</div>
        <div className="mt-1 text-[13px] font-semibold uppercase tracking-[0.2em] text-white/45">every morning</div>
      </div>
      <MiniPhone answered={p > 0.72} />
      <div className="flex w-[180px] flex-col items-center text-white">
        <div className="relative grid h-[104px] w-[104px] place-items-center rounded-full bg-white/[0.08] ring-1 ring-white/10">
          <Emoji name="old_woman" size={78} eager />
        </div>
        <div className="mt-3 text-[18px] font-bold">Kamla Sharma</div>
        <div className="text-[13px] text-white/50">68 · Indore · speaks Hindi</div>
        <Appear show={p > 0.74} className="mt-3"><span className="chip bg-brand py-1 text-[12px] text-ink"><Icon name="check" size={12} /> Picked up</span></Appear>
      </div>
    </div>
  );
}

const SAID = ["Nahi", "li…", "chakkar", "aata", "hai", "isse."];
function Talk({ p }: { p: number }) {
  return (
    <div className="flex h-full items-center justify-center gap-14">
      <div className="relative grid h-[190px] w-[190px] place-items-center">
        {p < 0.62 && [0, 0.7].map((d) => <span key={d} className="absolute inset-3 animate-ping2 rounded-full bg-brand/25" style={{ animationDelay: `${d}s` }} />)}
        <div className="relative grid h-[170px] w-[170px] place-items-center rounded-full bg-white/[0.08] ring-1 ring-white/10"><Emoji name="old_woman" size={120} eager /></div>
      </div>
      <div className="w-[470px]">
        <div className="rounded-[30px] rounded-bl-md bg-brand px-8 py-6 text-ink shadow-glow">
          <div className="flex flex-wrap gap-x-3 text-[38px] font-extrabold leading-tight tracking-tight">
            {SAID.map((w, k) => (
              <motion.span key={w} initial={false} animate={{ opacity: p >= 0.06 + k * 0.09 ? 1 : 0.12, y: p >= 0.06 + k * 0.09 ? 0 : 6 }} transition={{ duration: 0.3 }}>{w}</motion.span>
            ))}
          </div>
        </div>
        <Appear show={p > 0.62} className="mt-3 pl-3 text-[17px] text-white/60">“No… it makes me dizzy.”</Appear>
        <div className="mt-5 origin-left scale-[1.6]"><Waveform active={p < 0.62} bars={30} className="!justify-start" /></div>
      </div>
    </div>
  );
}

const HEARD = "nahi li, chakkar aata hai isse";
function Listen({ p }: { p: number }) {
  const n = Math.round(seg(p, 0.42, 0.85) * HEARD.length);
  return (
    <div className="flex h-full items-center justify-center gap-6">
      <Panel className="w-[230px] p-5">
        <Label>Her voice</Label>
        <div className="mt-4 origin-left scale-125"><Waveform active={p < 0.3} bars={22} className="!justify-start" /></div>
        <Appear show={p > 0.28} className="mt-5"><span className="chip bg-brand/15 py-1 text-[12px] text-brand"><Icon name="check" size={12} /> She has finished</span></Appear>
      </Panel>
      <Beam active={p > 0.25 && p < 0.9} w={70} />
      <div className="grid h-[120px] w-[120px] shrink-0 place-items-center rounded-full bg-white/[0.08] ring-1 ring-white/10"><Emoji name="ear" size={78} eager /></div>
      <Beam active={p > 0.35 && p < 0.9} w={70} />
      <Panel light className="w-[360px] p-6">
        <Label dark>Written down</Label>
        <div className="mt-3 min-h-[76px] text-[28px] font-extrabold leading-tight tracking-tight">
          {HEARD.slice(0, n)}
          {n < HEARD.length && p > 0.4 && <span className="ml-0.5 inline-block h-7 w-[3px] translate-y-1 animate-pulse bg-brand-500" />}
        </div>
        <Appear show={p > 0.86} className="mt-3"><span className="chip bg-brand-50 py-1 text-[11.5px] text-brand-700">Speech-to-text built for Indian languages</span></Appear>
      </Panel>
    </div>
  );
}

const SIGNS = ["Chest pain", "Can't breathe", "Fainting", "Confusion", "Blood in cough", "Sugar or BP too high"];
function Safety({ p }: { p: number }) {
  const scan = seg(p, 0.08, 0.72);
  const done = p > 0.76;
  return (
    <div className="flex h-full items-center justify-center gap-14">
      <div className="flex flex-col items-center">
        <div className="relative">
          <motion.div animate={{ scale: done ? 1.06 : 1 }}><Image src="/3d/shield.png" alt="" width={130} height={130} className="drop-shadow-2xl" /></motion.div>
          <Appear show={done} className="absolute -bottom-1 -right-1"><span className="grid h-11 w-11 place-items-center rounded-full bg-brand text-ink shadow-glow"><Icon name="check" size={20} /></span></Appear>
        </div>
        <div className="mt-4 text-[12px] font-bold uppercase tracking-[0.2em] text-white/45">Fixed rules · no AI</div>
      </div>
      <div className="w-[470px]">
        <Panel className="relative overflow-hidden p-5">
          <Label>Danger signs it listens for</Label>
          <div className="mt-3 grid grid-cols-2 gap-2">
            {SIGNS.map((s, k) => {
              const checked = scan * SIGNS.length > k + 0.6;
              return (
                <div key={s} className={`flex items-center justify-between rounded-2xl px-3.5 py-2.5 text-[15px] font-semibold transition-colors duration-300 ${checked ? "bg-white/[0.03] text-white/40" : "bg-white/10 text-white"}`}>
                  {s}
                  {checked && <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} className="text-[11px] font-bold text-brand">not heard</motion.span>}
                </div>
              );
            })}
          </div>
          {!done && p > 0.06 && (
            <div className="pointer-events-none absolute inset-x-3 h-[3px] rounded-full bg-brand shadow-[0_0_18px_4px_rgba(143,209,79,0.55)]" style={{ top: `${22 + scan * 70}%` }} />
          )}
        </Panel>
        <Appear show={done} className="mt-3 flex items-center gap-3">
          <span className="chip bg-brand py-1.5 text-[13px] text-ink">No danger signs. Carry on.</span>
          <span className="text-[12.5px] text-white/45">If one is heard, the family gets a call at once.</span>
        </Appear>
      </div>
    </div>
  );
}

function Understand({ p }: { p: number }) {
  const parts = [
    { w: "nahi li", at: 0.12, hl: "bg-red-400/90 text-white" },
    { w: "chakkar aata hai", at: 0.24, hl: "bg-amber-300 text-ink" },
    { w: "isse", at: 0.34, hl: "bg-white/25 text-white" },
  ];
  const rows = [
    { k: "Medicine", v: <b>Amlodipine</b>, at: 0.46 },
    { k: "Status", v: <span className="chip bg-red-50 py-0.5 text-[12px] text-red-600">Missed</span>, at: 0.56 },
    { k: "Why", v: <span className="chip bg-amber-50 py-0.5 text-[12px] text-amber-700">Side effect · dizziness</span>, at: 0.66 },
  ];
  return (
    <div className="flex h-full items-center justify-center gap-6">
      <Panel className="w-[300px] p-5">
        <Label>What she said</Label>
        <div className="mt-3 flex flex-wrap gap-1.5 text-[24px] font-extrabold leading-snug text-white">
          {parts.map((x) => (
            <span key={x.w} className={`rounded-lg px-1.5 transition-colors duration-500 ${p > x.at ? x.hl : ""}`}>{x.w}</span>
          ))}
        </div>
      </Panel>
      <Beam active={p > 0.1 && p < 0.8} w={60} />
      <div className="relative grid h-[130px] w-[130px] shrink-0 place-items-center rounded-full bg-white/[0.08] ring-1 ring-white/10">
        {p > 0.1 && p < 0.75 && <span className="absolute inset-0 animate-ping2 rounded-full bg-brand/20" />}
        <Emoji name="brain" size={86} eager />
      </div>
      <Beam active={p > 0.4 && p < 0.85} w={60} />
      <Panel light className="w-[310px] p-5">
        <Label dark>Today&apos;s note</Label>
        <div className="mt-3 space-y-2.5">
          {rows.map((r) => (
            <div key={r.k} className="flex h-8 items-center gap-3 text-[15px]">
              <span className="w-20 text-[12px] font-semibold uppercase tracking-wider text-zinc-400">{r.k}</span>
              <Appear show={p > r.at} from={8}>{r.v}</Appear>
            </div>
          ))}
        </div>
        <Appear show={p > 0.8} className="mt-3 rounded-xl bg-zinc-50 px-3 py-2 text-[12px] text-zinc-500">Not sure? It asks again, and never guesses.</Appear>
      </Panel>
    </div>
  );
}

const SCRIPT = [
  "Namaste! Do minute baat karein?",
  "Metformin, safed gol goli, le li?",
  "Amlodipine, chhoti safed goli, le li?",
  "Achha, chakkar aata hai. Kab se?",
  "Raat ko neend kaisi aayi?",
];
const REPLY = "Achha, chakkar aata hai. Main aapke bete ko bata dungi. Kab se?";
function Reply({ p }: { p: number }) {
  const at = p < 0.22 ? 2 : 3;
  const n = Math.round(seg(p, 0.45, 0.85) * REPLY.length);
  return (
    <div className="flex h-full items-center justify-center gap-6">
      <Panel className="w-[400px] p-5">
        <Label>Anvaya&apos;s script · written in advance</Label>
        <div className="mt-3 space-y-1.5">
          {SCRIPT.map((l, k) => (
            <div key={l} className="relative rounded-xl px-3 py-2 text-[14.5px] font-semibold">
              {k === at && <motion.span layoutId="script-line" className="absolute inset-0 rounded-xl bg-brand" transition={{ type: "spring", stiffness: 300, damping: 30 }} />}
              <span className={`relative flex items-center gap-2 ${k === at ? "text-ink" : k < at ? "text-white/35" : "text-white/70"}`}>
                <span className="w-4 text-[11px]">{k < at ? "✓" : k === at ? "▶" : ""}</span>{l}
              </span>
            </div>
          ))}
        </div>
      </Panel>
      <Beam active={p > 0.35 && p < 0.9} w={90} />
      <div className="w-[330px]">
        <div className="flex items-center gap-3">
          <span className="relative grid h-14 w-14 place-items-center rounded-full bg-gradient-to-b from-brand-300 to-brand-500 text-white shadow-glow">
            {p > 0.45 && p < 0.88 && <span className="absolute inset-0 animate-ping2 rounded-full bg-brand/40" />}
            <Logo />
          </span>
          <div>
            <div className="text-[15px] font-bold text-white">Anvaya speaks</div>
            <div className="text-[12px] text-white/45">in a warm Hindi voice</div>
          </div>
        </div>
        <Appear show={p > 0.42} className="mt-4">
          <div className="rounded-[24px] rounded-tl-md bg-white px-5 py-4 text-[19px] font-bold leading-snug text-ink shadow-2xl">
            {REPLY.slice(0, n)}<span className="opacity-0">{REPLY.slice(n)}</span>
          </div>
        </Appear>
        <Appear show={p > 0.86} className="mt-2 pl-2 text-[14px] text-white/55">“I see. I&apos;ll tell your son. Since when?”</Appear>
        <div className="mt-3 origin-left scale-125"><Waveform active={p > 0.45 && p < 0.88} bars={24} color="bg-white" className="!justify-start" /></div>
      </div>
    </div>
  );
}

const TARGETS = [
  { y: 52, at: 0.08 }, { y: 150, at: 0.3 }, { y: 248, at: 0.52 },
];
function Share({ p }: { p: number }) {
  const sx = 360, sy = 150, tx = 640;
  return (
    <div className="relative h-full">
      <svg className="absolute inset-0" width={W} height={300} viewBox={`0 0 ${W} 300`} aria-hidden>
        <defs>
          <linearGradient id="beam-g" x1="0" x2="1" y1="0" y2="0">
            <stop offset="0" stopColor="#8fd14f" stopOpacity="0" />
            <stop offset="0.5" stopColor="#b4e26f" />
            <stop offset="1" stopColor="#8fd14f" stopOpacity="0" />
          </linearGradient>
        </defs>
        {TARGETS.map((t, j) => {
          const d = `M${sx} ${sy} C ${sx + 140} ${sy}, ${tx - 140} ${t.y}, ${tx} ${t.y}`;
          const f = seg(p, t.at, t.at + 0.16);
          return (
            <g key={j}>
              <path d={d} stroke="rgba(255,255,255,0.10)" strokeWidth={2} fill="none" />
              {f >= 1 && <path d={d} stroke="rgba(143,209,79,0.55)" strokeWidth={2} fill="none" strokeDasharray="6 6" className="animate-dash" />}
              {f > 0 && f < 1 && (
                <path d={d} pathLength={1} stroke="url(#beam-g)" strokeWidth={5} strokeLinecap="round" fill="none"
                  strokeDasharray="0.28 1" strokeDashoffset={0.28 - f * 1.28} />
              )}
            </g>
          );
        })}
      </svg>

      {/* source */}
      <div className="absolute flex flex-col items-center" style={{ left: sx - 150, top: sy - 62, width: 150 }}>
        <div className="relative grid h-[110px] w-[110px] place-items-center rounded-full bg-gradient-to-b from-brand-300 to-brand-500 text-white shadow-glow">
          {p < 0.75 && <span className="absolute inset-0 animate-ping2 rounded-full bg-brand/40" />}
          <Logo className="h-12 w-12" />
        </div>
        <div className="mt-2 text-[14px] font-bold text-white">Anvaya</div>
      </div>

      {/* targets */}
      <div className="absolute" style={{ left: tx + 10, top: TARGETS[0].y - 40 }}>
        <Appear show={p > TARGETS[0].at + 0.16} from={0}>
          <div className="flex w-[300px] items-center gap-3 rounded-[22px] bg-brand p-3 pr-4 text-ink shadow-2xl">
            <Emoji name="green_heart" size={44} eager />
            <div className="min-w-0">
              <div className="text-[13px] font-extrabold">WhatsApp · Rohan (son)</div>
              <div className="text-[12.5px] leading-snug text-ink/75">Maa skipped Amlodipine. Says it makes her dizzy.</div>
            </div>
          </div>
        </Appear>
      </div>
      <div className="absolute" style={{ left: tx + 10, top: TARGETS[1].y - 36 }}>
        <Appear show={p > TARGETS[1].at + 0.16} from={0}>
          <div className="flex w-[300px] items-center gap-3 rounded-[22px] bg-white p-3 pr-4 text-ink shadow-2xl">
            <span className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-brand-50"><Image src="/3d/man.png" alt="" width={30} height={30} /></span>
            <div className="min-w-0 flex-1">
              <div className="text-[13px] font-extrabold">Family dashboard</div>
              <div className="mt-1 flex gap-1.5">
                <span className="chip bg-red-50 py-0.5 text-[11px] text-red-600">Amlodipine · missed</span>
                <span className="chip bg-amber-50 py-0.5 text-[11px] text-amber-700">Dizzy</span>
              </div>
            </div>
          </div>
        </Appear>
      </div>
      <div className="absolute" style={{ left: tx + 10, top: TARGETS[2].y - 36 }}>
        <Appear show={p > TARGETS[2].at + 0.16} from={0}>
          <div className="flex w-[300px] items-center gap-3 rounded-[22px] bg-white p-3 pr-4 text-ink shadow-2xl">
            <span className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-brand-50"><Image src="/3d/stethoscope.png" alt="" width={30} height={30} /></span>
            <div className="min-w-0 flex-1">
              <div className="text-[13px] font-extrabold">Doctor&apos;s report</div>
              <div className="mt-1.5 flex h-5 items-end gap-1">
                {[1, 1, 0.5, 1, 1, 1, 0.3, 1, 1, 0.5, 1, 1].map((v, k) => (
                  <span key={k} className={`flex-1 rounded-sm ${v === 1 ? "bg-brand" : v > 0.4 ? "bg-amber-300" : "bg-red-300"}`} style={{ height: `${Math.max(v, 0.25) * 100}%` }} />
                ))}
              </div>
            </div>
          </div>
        </Appear>
      </div>
    </div>
  );
}

/* Rohan asks Anvaya: a spoken weekly summary, then a change that waits for his "haan". */
const ASK_SUM = "This week Maa took 80% of doses. Amlodipine was missed 4 times, mostly because of a side effect.";
const ASK_CHANGE = "I'll move the evening call to 9:00 PM. Shall I go ahead?";
function askState(p: number): OrbState {
  if (p < 0.08) return "listening";
  if (p < 0.13) return "thinking";
  if (p < 0.4) return "speaking";
  if (p >= 0.46 && p < 0.53) return "listening";
  if (p >= 0.53 && p < 0.58) return "thinking";
  if (p >= 0.58 && p < 0.76) return "speaking";
  if (p >= 0.8 && p < 0.85) return "listening";
  if (p >= 0.85 && p < 0.89) return "thinking";
  return "idle";
}
function Ask({ p }: { p: number }) {
  const second = p >= 0.44;
  const reply = second ? ASK_CHANGE : ASK_SUM;
  const words = reply.split(" ");
  const shown = Math.ceil((second ? seg(p, 0.58, 0.74) : seg(p, 0.13, 0.38)) * words.length);
  const st = askState(p);
  const saved = p >= 0.89;
  const bubble = (text: string, key: string) => (
    <motion.div key={key} initial={{ opacity: 0, x: -14, scale: 0.95 }} animate={{ opacity: 1, x: 0, scale: 1 }} exit={{ opacity: 0, y: -10 }}
      transition={{ type: "spring", stiffness: 260, damping: 22 }}
      className="w-fit max-w-[250px] rounded-[20px] rounded-tl-md bg-brand px-4 py-2.5 text-[16px] font-bold leading-snug text-ink shadow-2xl">“{text}”</motion.div>
  );
  return (
    <div className="flex h-full items-center justify-center gap-10">
      <div className="flex w-[270px] flex-col gap-3">
        <div className="flex items-center gap-3">
          <span className="grid h-14 w-14 place-items-center rounded-2xl bg-white shadow-2xl"><Image src="/3d/man.png" alt="" width={38} height={38} /></span>
          <div>
            <div className="text-[15px] font-bold text-white">Rohan · son</div>
            <div className="text-[12px] text-white/45">on the family dashboard</div>
          </div>
        </div>
        <AnimatePresence mode="popLayout">
          {p > 0.01 && !second && bubble("How was Maa this week?", "q1")}
          {second && bubble("Shaam ka call 9 baje kar do", "q2")}
          {p >= 0.8 && bubble("Haan", "yes")}
        </AnimatePresence>
      </div>

      <div className="flex flex-col items-center">
        <PetalVoice state={st} level={st === "listening" ? 0.5 + 0.3 * Math.sin(p * 90) : 0} size={170} />
        <div className="mt-1 text-[12px] font-bold uppercase tracking-[0.16em] text-white/40">Ask Anvaya</div>
      </div>

      <div className="w-[340px]">
        <AnimatePresence mode="wait">
          <motion.div key={second ? "b" : "a"} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }} transition={{ duration: 0.4 }}>
            {(second ? p >= 0.58 : p >= 0.13) && (
              <p className="text-[21px] font-bold leading-snug">
                {words.map((w, j) => <span key={j} className={`transition-colors duration-200 ${j < shown ? "text-white" : "text-white/20"}`}>{w} </span>)}
              </p>
            )}
            {!second && p >= 0.24 && (
              <Appear show className="mt-4 flex items-center gap-3">
                <svg viewBox="0 0 60 60" className="h-16 w-16 -rotate-90" aria-hidden>
                  <circle cx="30" cy="30" r="24" stroke="rgba(255,255,255,0.1)" strokeWidth="6" fill="none" />
                  <circle cx="30" cy="30" r="24" stroke="#8fd14f" strokeWidth="6" fill="none" strokeLinecap="round" strokeDasharray={150.8}
                    strokeDashoffset={150.8 * (1 - 0.8 * seg(p, 0.24, 0.34))} />
                </svg>
                <div className="flex flex-wrap gap-1.5">
                  <span className="chip bg-red-400/15 py-1 text-[12px] text-red-200">Amlodipine missed 4×</span>
                  <span className="chip bg-amber-300/15 py-1 text-[12px] text-amber-200">Dizziness 3×</span>
                </div>
              </Appear>
            )}
            {second && p >= 0.64 && (
              <Appear show className="relative mt-4 overflow-hidden rounded-[22px] bg-white/[0.07] p-4 ring-1 ring-white/10">
                {saved && <motion.div initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: 0.6 }} className="absolute inset-0 origin-left bg-gradient-to-r from-brand/30 to-brand/5" />}
                <div className="relative flex items-center gap-2 text-[11px] font-bold uppercase tracking-[0.14em] text-white/50">
                  <Image src="/3d/telephone_receiver.png" alt="" width={18} height={18} />Evening call
                  {saved && <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} className="ml-auto grid h-6 w-6 place-items-center rounded-full bg-brand text-ink"><Icon name="check" size={13} /></motion.span>}
                </div>
                <div className="relative mt-1.5 flex items-center gap-3 text-[24px] font-extrabold">
                  <span className="text-white/35 line-through">8:00 PM</span><span className="text-brand">→</span><span className="text-brand">9:00 PM</span>
                </div>
                <div className="relative mt-1 text-[12.5px] text-white/50">{saved ? "Saved. He can undo it any time." : "Waiting for his yes…"}</div>
              </Appear>
            )}
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  );
}

function End({ p, onReplay, onDiagram }: { p: number; onReplay: () => void; onDiagram: () => void }) {
  const lines = ["Three minutes.", "No app.", "Everyone knows."];
  return (
    <div className="flex h-full items-center justify-center gap-14">
      <div className="relative grid h-[200px] w-[200px] place-items-center">
        <span className="absolute inset-0 animate-ping2 rounded-full bg-brand/20" />
        <div className="grid h-[170px] w-[170px] place-items-center rounded-full bg-white/[0.08] ring-1 ring-white/10"><Emoji name="folded_hands" size={110} eager /></div>
      </div>
      <div>
        {lines.map((l, k) => (
          <motion.div key={l} initial={{ opacity: 0, y: 20, filter: "blur(8px)" }} animate={p > 0.05 + k * 0.14 ? { opacity: 1, y: 0, filter: "blur(0px)" } : {}}
            transition={{ duration: 0.6, ease: EASE }}
            className={`text-[54px] font-extrabold leading-[1.08] tracking-tight ${k === 2 ? "text-brand" : "text-white"}`}>{l}</motion.div>
        ))}
        <Appear show={p > 0.5} className="mt-6 flex gap-3">
          <button onClick={onReplay} className="btn-lime h-11 px-5 text-[14px]"><Icon name="refresh" size={15} /> Watch again</button>
          <button onClick={onDiagram} className="inline-flex h-11 items-center gap-2 rounded-full bg-white/10 px-5 text-[14px] font-semibold text-white ring-1 ring-white/15 hover:bg-white/15">
            See the system diagram <Icon name="arrow-right" size={15} />
          </button>
        </Appear>
      </div>
    </div>
  );
}

/* ───────────────────────── the player ───────────────────────── */

export default function Story({ onDiagram }: { onDiagram: () => void }) {
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);

  // Autoplay, unless the viewer prefers less motion.
  useEffect(() => { if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) setPlaying(true); }, []);

  useEffect(() => {
    if (!playing) return;
    let raf = 0, last = performance.now();
    const tick = (now: number) => {
      const dt = Math.min(now - last, 100); last = now;
      setT((x) => Math.min(TOTAL, x + dt));
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing]);
  useEffect(() => { if (t >= TOTAL) setPlaying(false); }, [t]);

  let i = 0;
  while (i < SCENES.length - 1 && t >= STARTS[i + 1]) i++;
  const scene = SCENES[i];
  const p = clamp((t - STARTS[i]) / scene.dur);

  const seek = useCallback((k: number) => { setT(STARTS[Math.max(0, Math.min(SCENES.length - 1, k))] + 1); setPlaying(true); }, []);
  const toggle = useCallback(() => {
    setPlaying((on) => { if (!on && t >= TOTAL) setT(0); return !on; });
  }, [t]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.closest("input,textarea,select")) return;
      if (e.key === " ") { e.preventDefault(); toggle(); }
      else if (e.key === "ArrowRight") seek(i + 1);
      else if (e.key === "ArrowLeft") seek(p < 0.15 ? i - 1 : i);
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [toggle, seek, i, p]);

  // Scale the 1000×540 canvas to fit the stage, like a video.
  const box = useRef<HTMLDivElement>(null);
  const [k, setK] = useState(1);
  useLayoutEffect(() => {
    const el = box.current!;
    const fit = () => setK(Math.min(el.clientWidth / W, el.clientHeight / H));
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const secs = Math.floor((t / 1000) * 4.4); // 40 seconds of film ≈ 3 minutes of call
  const clock = `08:${String(Math.floor(secs / 60)).padStart(2, "0")}:${String(secs % 60).padStart(2, "0")}`;

  const body = (() => {
    switch (scene.id) {
      case "ring": return <Ring p={p} />;
      case "talk": return <Talk p={p} />;
      case "listen": return <Listen p={p} />;
      case "safety": return <Safety p={p} />;
      case "understand": return <Understand p={p} />;
      case "reply": return <Reply p={p} />;
      case "share": return <Share p={p} />;
      case "ask": return <Ask p={p} />;
      default: return <End p={p} onReplay={() => seek(0)} onDiagram={onDiagram} />;
    }
  })();

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      {/* Stage */}
      <div ref={box} onClick={(e) => { if (!(e.target as HTMLElement).closest("button")) toggle(); }}
        className="group relative min-h-[320px] flex-1 cursor-pointer overflow-hidden rounded-[30px] bg-ink shadow-lift">
        <div aria-hidden className="pointer-events-none absolute -left-40 -top-40 h-[520px] w-[520px] animate-drift rounded-full bg-brand/20 blur-[110px]" />
        <div aria-hidden className="pointer-events-none absolute -bottom-48 -right-20 h-[520px] w-[520px] animate-drift-slow rounded-full bg-emerald-400/10 blur-[120px]" />
        <div aria-hidden className="pointer-events-none absolute inset-0 [background-image:radial-gradient(rgba(255,255,255,0.07)_1px,transparent_1px)] [background-size:24px_24px] [mask-image:radial-gradient(ellipse_75%_65%_at_50%_45%,black,transparent)]" />

        <div className="absolute left-1/2 top-1/2" style={{ width: W, height: H, transform: `translate(-50%, -50%) scale(${k})` }}>
          {/* Chapter rail */}
          <div className="absolute left-1/2 top-6 flex -translate-x-1/2 items-start">
            {CHAPTERS.map((c, j) => {
              const done = j < i, now = j === i;
              return (
                <div key={c.id} className="flex items-start">
                  <button onClick={() => seek(j)} className="flex w-[66px] flex-col items-center" aria-label={`Jump to ${c.chapter}`}>
                    <motion.span animate={{ scale: now ? 1.14 : 1 }} transition={{ type: "spring", stiffness: 300, damping: 20 }}
                      className={`relative grid h-11 w-11 place-items-center rounded-full transition-colors duration-500 ${now ? "bg-white shadow-glow" : done ? "bg-brand" : "bg-white/[0.07]"}`}>
                      {now && <span className="absolute inset-0 animate-ping2 rounded-full bg-white/25" />}
                      <Image src={`/3d/${c.icon}.png`} alt="" width={24} height={24} className={`relative transition ${j > i ? "opacity-35 grayscale" : ""}`} />
                    </motion.span>
                    <span className={`mt-1.5 text-[10.5px] font-bold uppercase tracking-[0.12em] transition-colors ${now ? "text-white" : done ? "text-brand" : "text-white/30"}`}>{c.chapter}</span>
                  </button>
                  {j < CHAPTERS.length - 1 && (
                    <div className="mt-[21px] h-[2px] w-[30px] overflow-hidden rounded-full bg-white/10">
                      <div className="h-full bg-brand" style={{ width: `${done ? 100 : now ? p * 100 : 0}%` }} />
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* Scene */}
          <div className="absolute inset-x-0 top-[100px] h-[300px]">
            <AnimatePresence initial={false}>
              <motion.div key={scene.id} className="absolute inset-0"
                initial={{ opacity: 0, scale: 0.94, filter: "blur(10px)" }} animate={{ opacity: 1, scale: 1, filter: "blur(0px)" }}
                exit={{ opacity: 0, scale: 1.04, filter: "blur(10px)" }} transition={{ duration: 0.6, ease: EASE }}>
                {body}
              </motion.div>
            </AnimatePresence>
          </div>

          {/* Caption */}
          <div className="absolute bottom-7 left-11 right-[230px]">
            <AnimatePresence mode="wait">
              {scene.title && (
                <motion.div key={scene.id} initial={{ opacity: 0, y: 14, filter: "blur(6px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                  exit={{ opacity: 0, y: -8, filter: "blur(6px)" }} transition={{ duration: 0.5, ease: EASE }}>
                  <div className="text-[30px] font-extrabold tracking-tight text-white">{scene.title}</div>
                  <div className="mt-1 text-[15.5px] text-white/55">{scene.sub}</div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
          <div className="absolute bottom-8 right-11 text-right">
            <div className="flex items-center justify-end gap-2 text-[14px] font-semibold tabular-nums text-white/65">
              <span className="h-2 w-2 animate-pulse rounded-full bg-red-500" />{clock}
            </div>
            <div className="mt-1 text-[12px] font-bold tracking-[0.25em] text-white/30">
              {i < CHAPTERS.length ? `${String(i + 1).padStart(2, "0")} / ${String(CHAPTERS.length).padStart(2, "0")}` : "THE END"}
            </div>
          </div>
        </div>

        {/* Film grain + vignette */}
        <div aria-hidden className="pointer-events-none absolute inset-0 opacity-[0.07] mix-blend-overlay"
          style={{ backgroundImage: "url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='160' height='160'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='2' stitchTiles='stitch'/></filter><rect width='100%' height='100%' filter='url(%23n)'/></svg>\")" }} />
        <div aria-hidden className="pointer-events-none absolute inset-0 shadow-[inset_0_0_120px_rgba(0,0,0,0.45)]" />

        {/* Paused overlay */}
        <AnimatePresence>
          {!playing && t < TOTAL && (
            <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
              className="pointer-events-none absolute inset-0 grid place-items-center bg-ink/30 backdrop-blur-[2px]">
              <span className="grid h-20 w-20 place-items-center rounded-full bg-brand text-ink shadow-glow">
                <svg viewBox="0 0 24 24" width={30} height={30} fill="currentColor" aria-hidden><path d="M8 5.5v13l11-6.5z" /></svg>
              </span>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Player bar */}
      <div className="flex items-center gap-3 rounded-full bg-white px-2 py-2 pr-5 shadow-soft">
        <button onClick={toggle} aria-label={playing ? "Pause" : "Play"}
          className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-ink text-brand transition hover:scale-105">
          {playing
            ? <svg viewBox="0 0 24 24" width={16} height={16} fill="currentColor" aria-hidden><rect x="6" y="5" width="4" height="14" rx="1" /><rect x="14" y="5" width="4" height="14" rx="1" /></svg>
            : <svg viewBox="0 0 24 24" width={16} height={16} fill="currentColor" aria-hidden><path d="M8 5.5v13l11-6.5z" /></svg>}
        </button>
        <button onClick={() => seek(0)} aria-label="Restart" className="grid h-8 w-8 shrink-0 place-items-center rounded-full text-zinc-400 hover:bg-zinc-100 hover:text-ink">
          <Icon name="refresh" size={15} />
        </button>
        <div className="flex min-w-0 flex-1 gap-1.5">
          {SCENES.map((s, j) => (
            <button key={s.id} onClick={() => seek(j)} className="group min-w-0 flex-1 text-left" style={{ flexGrow: s.dur }}>
              <div className="h-1.5 overflow-hidden rounded-full bg-zinc-200 transition-all group-hover:h-2">
                <div className="h-full rounded-full bg-brand-500" style={{ width: `${j < i ? 100 : j === i ? p * 100 : 0}%` }} />
              </div>
              <div className={`mt-1 truncate text-[10.5px] font-semibold ${j === i ? "text-ink" : "text-zinc-400 group-hover:text-zinc-600"}`}>{s.chapter}</div>
            </button>
          ))}
        </div>
        <span className="shrink-0 text-[12px] font-semibold tabular-nums text-zinc-500">{mmss(t)} / {mmss(TOTAL)}</span>
      </div>
    </div>
  );
}

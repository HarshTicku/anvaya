"use client";
// The hero's phone: a scripted morning call plays on a loop, and what Anvaya records pops out beside the phone
// as each answer lands (dose taken, dose missed with the reason, the family's WhatsApp).
import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";
import Icon from "@/components/Icon";
import { Logo } from "@/components/Sidebar";
import { Emoji, Waveform } from "./fx";

type Line = { who: "anvaya" | "patient"; text: string; en: string };
// The brief's own demo conversation (Hindi), with English below each line.
const CALL: Line[] = [
  { who: "anvaya", text: "Namaste Sharma ji, main Anvaya. Subah ki dawai ka samay ho gaya. Do minute baat karein?", en: "Good morning, it's time for your medicines. Two minutes?" },
  { who: "patient", text: "Haan bolo.", en: "Yes, go on." },
  { who: "anvaya", text: "Metformin, safed gol goli, le li?", en: "Metformin, the round white tablet — taken?" },
  { who: "patient", text: "Haan le li.", en: "Yes, took it." },
  { who: "anvaya", text: "Amlodipine, chhoti safed goli, le li?", en: "Amlodipine, the small white one — taken?" },
  { who: "patient", text: "Nahi li… chakkar aata hai isse.", en: "No… it makes me dizzy." },
  { who: "anvaya", text: "Achha, chakkar aata hai. Main aapke bete ko bata dungi. Kab se?", en: "I see. I'll tell your son. Since when?" },
];
const STEP_MS = 2600;

/** What Anvaya writes down, shown once line `at` has been spoken. */
const EVENTS = [
  { at: 3, side: "right", top: "20%", tone: "ok", title: "Metformin · taken", sub: "8:01 AM · saved to diary" },
  { at: 5, side: "left", top: "46%", tone: "bad", title: "Amlodipine · missed", sub: "Reason: “chakkar aata hai”" },
  { at: 6, side: "right", top: "70%", tone: "family", title: "WhatsApp to Rohan", sub: "Maa skipped Amlodipine. Says it makes her dizzy." },
] as const;

function Typed({ text, speed = 22 }: { text: string; speed?: number }) {
  const [n, setN] = useState(0);
  useEffect(() => {
    let i = 0;
    setN(0);
    const t = setInterval(() => { i += 1; setN(i); if (i >= text.length) clearInterval(t); }, speed);
    return () => clearInterval(t);
  }, [text, speed]);
  return <>{text.slice(0, n)}<span className="opacity-0">{text.slice(n)}</span></>;
}

export default function PhoneCall() {
  const [n, setN] = useState(1); // lines shown
  const [secs, setSecs] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setN((x) => (x > CALL.length ? 1 : x + 1)), STEP_MS); // one extra beat of rest before looping
    const c = setInterval(() => setSecs((s) => s + 1), 1000);
    return () => { clearInterval(t); clearInterval(c); };
  }, []);
  useEffect(() => { if (n === 1) setSecs(0); }, [n]);

  const shown = CALL.slice(0, Math.min(n, CALL.length));
  const last = shown[shown.length - 1];
  const speaking = n <= CALL.length ? last.who : null;
  const time = `${String(Math.floor(secs / 60)).padStart(2, "0")}:${String(secs % 60).padStart(2, "0")}`;

  return (
    <div className="relative mx-auto w-full max-w-[540px]">
      {/* The phone */}
      <motion.div initial={{ opacity: 0, y: 30, rotate: -2 }} animate={{ opacity: 1, y: 0, rotate: 0 }} transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1], delay: 0.2 }}
        className="relative mx-auto h-[540px] w-[272px] rounded-[46px] bg-[#0b100d] p-[9px] shadow-[0_50px_100px_-30px_rgba(0,0,0,0.75)] ring-1 ring-white/15 short:h-[500px] short:w-[252px]">
        <div className="relative h-full overflow-hidden rounded-[38px] bg-gradient-to-b from-[#2b3b2f] via-[#18221b] to-[#0f1611]">
          <div className="absolute left-1/2 top-2.5 z-20 h-[22px] w-[86px] -translate-x-1/2 rounded-full bg-black" />
          <div className="flex items-center justify-between px-6 pt-3 text-[10.5px] font-semibold text-white/70">
            <span>8:00</span>
            <span className="flex items-center gap-1">
              <span className="flex items-end gap-[2px]">{[3, 5, 7, 9].map((h) => <span key={h} className="w-[2.5px] rounded-sm bg-white/70" style={{ height: h }} />)}</span>
              <span className="ml-1 h-[9px] w-[18px] rounded-[3px] border border-white/60 p-[1px]"><span className="block h-full w-3/4 rounded-[1px] bg-brand" /></span>
            </span>
          </div>

          {/* Caller */}
          <div className="mt-4 flex flex-col items-center text-white">
            <div className="relative grid h-[58px] w-[58px] place-items-center">
              {speaking === "anvaya" && <>
                <span className="absolute inset-0 animate-ping2 rounded-full bg-brand/40" />
                <span className="absolute inset-0 animate-ping2 rounded-full bg-brand/30 [animation-delay:0.6s]" />
              </>}
              <span className="relative grid h-[58px] w-[58px] place-items-center rounded-full bg-gradient-to-b from-brand-300 to-brand-500 text-white shadow-glow"><Logo /></span>
            </div>
            <div className="mt-2 text-[16px] font-bold tracking-tight">Anvaya</div>
            <div className="text-[11px] text-white/55">Morning medicine call · <span className="tabular-nums">{time}</span></div>
          </div>

          {/* Transcript */}
          <div className="absolute inset-x-3 bottom-[142px] top-[150px] flex flex-col justify-end gap-2 overflow-hidden [mask-image:linear-gradient(to_bottom,transparent,black_28%)]">
            <AnimatePresence initial={false}>
              {shown.map((l, idx) => ({ l, idx })).slice(-3).map(({ l, idx }) => (
                <motion.div key={idx} layout initial={{ opacity: 0, y: 14, scale: 0.95 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0 }}
                  transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
                  className={`max-w-[88%] rounded-2xl px-3 py-2 ${l.who === "anvaya" ? "self-start rounded-bl-md bg-white/[0.09] text-white ring-1 ring-white/10" : "self-end rounded-br-md bg-brand text-ink"}`}>
                  <div className="text-[12px] font-semibold leading-snug">{l.who === "anvaya" && idx === shown.length - 1 ? <Typed text={l.text} /> : l.text}</div>
                  <div className="mt-0.5 text-[10px] leading-snug opacity-60">{l.en}</div>
                </motion.div>
              ))}
            </AnimatePresence>
          </div>

          {/* Voice + buttons */}
          <div className="absolute inset-x-0 bottom-0 px-5 pb-5">
            <Waveform active={!!speaking} bars={26} color={speaking === "patient" ? "bg-brand" : "bg-white"} />
            <div className="mt-1 text-center text-[9.5px] font-semibold uppercase tracking-[0.14em] text-white/40">
              {speaking === "patient" ? "Kamla ji is speaking" : speaking === "anvaya" ? "Anvaya is speaking" : "Call saved"}
            </div>
            <div className="mt-3 flex items-center justify-center gap-5">
              <span className="grid h-10 w-10 place-items-center rounded-full bg-white/10 text-white/80"><Icon name="mic" size={16} /></span>
              <span className="grid h-12 w-12 place-items-center rounded-full bg-red-500 text-white shadow-lg shadow-red-500/30"><Icon name="phone-off" size={18} /></span>
              <span className="grid h-10 w-10 place-items-center rounded-full bg-white/10 text-white/80"><Icon name="volume" size={16} /></span>
            </div>
          </div>
        </div>
      </motion.div>

      {/* What gets written down */}
      <AnimatePresence>
        {EVENTS.filter((e) => n > e.at && n <= CALL.length + 1).map((e) => (
          <motion.div key={e.title} initial={{ opacity: 0, scale: 0.6, x: e.side === "left" ? 40 : -40 }} animate={{ opacity: 1, scale: 1, x: 0 }}
            exit={{ opacity: 0, scale: 0.9, transition: { duration: 0.25 } }} transition={{ type: "spring", stiffness: 260, damping: 20 }}
            style={{ top: e.top }}
            className={`absolute z-20 hidden w-[176px] rounded-2xl p-2.5 shadow-[0_20px_40px_-12px_rgba(0,0,0,0.5)] sm:block ${e.side === "left" ? "-left-5" : "-right-5"} ${e.tone === "family" ? "bg-brand text-ink" : "bg-white text-ink"}`}>
            <div className="flex items-start gap-2.5">
              {e.tone === "family" ? <Emoji name="green_heart" size={30} eager className="-mt-0.5 shrink-0" />
                : <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-full ${e.tone === "ok" ? "bg-brand-100 text-brand-700" : "bg-red-50 text-red-600"}`}>
                    <Icon name={e.tone === "ok" ? "check" : "alert"} size={14} />
                  </span>}
              <div className="min-w-0">
                <div className="text-[12.5px] font-bold leading-tight">{e.title}</div>
                <div className={`mt-0.5 text-[11px] leading-snug ${e.tone === "family" ? "text-ink/70" : "text-zinc-500"}`}>{e.sub}</div>
              </div>
            </div>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}

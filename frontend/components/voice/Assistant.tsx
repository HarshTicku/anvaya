"use client";
// "Ask Anvaya": the family's voice assistant. Talk (or type) to hear how they're doing, or to change the plan:
// stock, call times, medicine times, doses, alert limits, add / stop a medicine, ring now. Every change is shown
// as a before → after card and only happens after a yes (spoken or tapped), with Undo afterwards.
import { AnimatePresence, motion } from "framer-motion";
import Image from "next/image";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import Icon from "@/components/Icon";
import { Logo } from "@/components/Sidebar";
import Orb, { type OrbState } from "./Orb";
import {
  applyAssistant, askAssistant, getProviders, getVoiceSummary,
  type AskOut, type CareAction, type CareCard, type CareSummary, type Patient,
} from "@/lib/api";
import { VoiceIO } from "@/lib/audio";
import { browserSttAvailable, recognizeOnce } from "@/lib/browserSpeech";
import { pretty } from "@/lib/body";

type Lang = "en" | "hi";
type Period = "today" | "week" | "month";
type CardsState = "proposed" | "applying" | "done" | "undone" | "cancelled";
export type AssistantRequest = { period?: Period; prompt?: string };

const LANG_KEY = "anvaya.assistantLang";
const KIND_ICON: Record<CareAction["kind"], string> = {
  set_stock: "pill", add_stock: "pill", set_dose: "pill", set_med_times: "sun", add_medicine: "sparkles",
  remove_medicine: "pill", restore_medicine: "pill", set_call_time: "telephone_receiver", ring_now: "telephone_receiver",
  set_limit: "drop_of_blood",
};
const SAY = {
  en: { nothing: "There's nothing waiting to confirm.", cancelled: "Okay, I won't change anything.", undone: "Undone." },
  hi: { nothing: "Abhi koi badlav baaki nahi hai.", cancelled: "Theek hai, kuch nahi badla.", undone: "Pehle jaisa kar diya." },
};

/** Length of a base64 WAV in ms (from its header), so the words can light up in time with the voice. */
function wavMs(b64: string | null): number | null {
  if (!b64) return null;
  try {
    const head = atob(b64.slice(0, 64));
    const rate = head.charCodeAt(24) | (head.charCodeAt(25) << 8) | (head.charCodeAt(26) << 16) | (head.charCodeAt(27) << 24);
    const byteRate = head.charCodeAt(28) | (head.charCodeAt(29) << 8) | (head.charCodeAt(30) << 16) | (head.charCodeAt(31) << 24);
    const bytes = (b64.length * 3) / 4 - 44;
    return rate > 0 && byteRate > 0 ? (bytes / byteRate) * 1000 : null;
  } catch { return null; }
}

function suggestions(p: Patient, lang: Lang): string[] {
  const first = p.name.split(" ")[0];
  const low = p.forecast.find((f) => f.low)?.brand || p.medicines[0]?.brand || "Metformin";
  return lang === "hi"
    ? [`${p.honorific} ka hafta kaisa raha?`, "Aaj ka haal batao", `${low} ka stock 30 kar do`, "Shaam ka call 9 baje kar do", "Abhi call karo", "Atorvastatin 10 mg raat ko add karo"]
    : [`How was ${first} this week?`, `How's ${first} today?`, `Set ${low} stock to 30`, "Move the evening call to 9 pm", `Call ${first} now`, "Add Atorvastatin 10 mg at night"];
}

/* ───────────────────────── pieces ───────────────────────── */

function Karaoke({ text, spoken }: { text: string; spoken: number }) {
  const words = text.split(/\s+/).filter(Boolean);
  return (
    <p className="text-[22px] font-bold leading-snug tracking-tight">
      {words.map((w, i) => (
        <span key={i} className={`transition-colors duration-200 ${i < spoken ? "text-white" : "text-white/30"}`}>{w} </span>
      ))}
    </p>
  );
}

function ChangeCard({ c, state, i }: { c: CareCard; state: CardsState; i: number }) {
  const done = state === "done";
  return (
    <motion.div layout initial={{ opacity: 0, y: 14, scale: 0.97 }} animate={{ opacity: state === "cancelled" ? 0.4 : 1, y: 0, scale: 1 }}
      transition={{ delay: i * 0.08, type: "spring", stiffness: 260, damping: 24 }}
      className="relative overflow-hidden rounded-[22px] bg-white/[0.06] p-4 ring-1 ring-white/10">
      {done && <motion.div initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
        className="absolute inset-0 origin-left bg-gradient-to-r from-brand/25 to-brand/5" />}
      <div className="relative flex items-center gap-2 text-[11px] font-bold uppercase tracking-[0.14em] text-white/50">
        <Image src={`/3d/${KIND_ICON[c.action.kind]}.png`} alt="" width={18} height={18} className={c.action.kind === "remove_medicine" ? "grayscale" : ""} />
        <span className="truncate">{c.title}</span>
        <span className="ml-auto">
          {done && <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} className="grid h-5 w-5 place-items-center rounded-full bg-brand text-ink"><Icon name="check" size={11} /></motion.span>}
          {state === "undone" && <span className="text-[10px] text-white/40">undone</span>}
        </span>
      </div>
      <div className="relative mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[18px] font-extrabold">
        <span className="text-white/35 line-through decoration-white/25">{c.before}</span>
        <motion.span animate={state === "proposed" ? { x: [0, 4, 0] } : {}} transition={{ repeat: Infinity, duration: 1.4 }} className="text-brand">→</motion.span>
        <span className={state === "undone" ? "text-white/40" : "text-brand"}>{c.after}</span>
      </div>
      {c.warn && state === "proposed" && (
        <div className="relative mt-2 flex items-start gap-1.5 text-[11.5px] leading-snug text-amber-300/90"><Icon name="alert" size={12} className="mt-0.5 shrink-0" />{c.warn}</div>
      )}
    </motion.div>
  );
}

function Donut({ value, label, sub }: { value: number; label: string; sub: string }) {
  const r = 52, c = 2 * Math.PI * r;
  return (
    <div className="relative grid h-[136px] w-[136px] place-items-center">
      <svg viewBox="0 0 120 120" className="absolute inset-0 -rotate-90">
        <circle cx="60" cy="60" r={r} stroke="rgba(255,255,255,0.08)" strokeWidth="10" fill="none" />
        <motion.circle cx="60" cy="60" r={r} stroke="#8fd14f" strokeWidth="10" fill="none" strokeLinecap="round" strokeDasharray={c}
          initial={{ strokeDashoffset: c }} animate={{ strokeDashoffset: c * (1 - Math.max(0, Math.min(1, value))) }} transition={{ duration: 1.2, ease: [0.22, 1, 0.36, 1] }} />
      </svg>
      <div className="text-center">
        <div className="text-[28px] font-extrabold leading-none tabular-nums">{label}</div>
        <div className="mt-1 text-[10.5px] font-semibold uppercase tracking-wider text-white/45">{sub}</div>
      </div>
    </div>
  );
}

function SummaryView({ s, period, onPeriod }: { s: CareSummary; period: Period; onPeriod: (p: Period) => void }) {
  const f = s.facts;
  const ring = f.period === "today"
    ? { value: f.total ? (f.taken || 0) / f.total : 0, label: `${f.taken ?? 0}/${f.total ?? 0}`, sub: "doses today" }
    : { value: (f.pct ?? 0) / 100, label: `${f.pct ?? 0}%`, sub: f.period === "week" ? "this week" : "this month" };
  const chips: { tone: string; text: string }[] = [
    ...(f.missed || []).map((m) => ({ tone: "bg-red-400/15 text-red-200", text: `${m.brand} missed${m.count ? ` ${m.count}×` : ""}${m.reason ? ` · ${pretty(m.reason)}` : ""}` })),
    ...(f.symptoms || []).map((x) => ({ tone: "bg-amber-300/15 text-amber-200", text: `${pretty(x.name)} ${x.count}×` })),
    ...(f.alerts_open ? [{ tone: "bg-white/10 text-white", text: `${f.alerts_open} alert${f.alerts_open > 1 ? "s" : ""} waiting` }] : []),
    ...(f.low_stock || []).map((l) => ({ tone: "bg-amber-300/15 text-amber-200", text: `${l.brand} · ${Math.floor(l.days_left)} days left` })),
    ...(f.next_call ? [{ tone: "bg-brand/15 text-brand", text: `Next call · ${new Date(f.next_call.at).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" })}` }] : []),
  ];
  return (
    <div className="mt-5 flex flex-col gap-4 sm:flex-row sm:items-center">
      <Donut {...ring} />
      <div className="min-w-0 flex-1">
        <div className="mb-2.5 inline-flex rounded-full bg-white/[0.06] p-1 ring-1 ring-white/10">
          {(["today", "week", "month"] as Period[]).map((x) => (
            <button key={x} onClick={() => onPeriod(x)} className={`relative rounded-full px-3 py-1 text-[12px] font-semibold capitalize ${period === x ? "text-ink" : "text-white/55 hover:text-white"}`}>
              {period === x && <motion.span layoutId="sum-period" className="absolute inset-0 rounded-full bg-brand" />}
              <span className="relative">{x}</span>
            </button>
          ))}
        </div>
        <div className="flex flex-wrap gap-1.5">
          {chips.map((c, i) => (
            <motion.span key={c.text} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15 + i * 0.06 }}
              className={`chip py-1 text-[12px] ${c.tone}`}>{c.text}</motion.span>
          ))}
          {!chips.length && <span className="text-[13px] text-white/45">Nothing that needs you right now.</span>}
        </div>
      </div>
    </div>
  );
}

/* ───────────────────────── the assistant ───────────────────────── */

export default function Assistant({ request, patient, patients, onPatient, onClose, onChanged }: {
  request: AssistantRequest; patient: Patient; patients: Patient[]; onPatient: (id: number) => void;
  onClose: () => void; onChanged: () => void;
}) {
  const [lang, setLangState] = useState<Lang>("en");
  const [orb, setOrb] = useState<OrbState>("idle");
  const [level, setLevel] = useState(0);
  const [heard, setHeard] = useState("");
  const [reply, setReply] = useState("");
  const [spoken, setSpoken] = useState(0);
  const [cards, setCards] = useState<CareCard[]>([]);
  const [cardsState, setCardsState] = useState<CardsState>("proposed");
  const [undo, setUndo] = useState<CareAction[]>([]);
  const [summary, setSummary] = useState<CareSummary | null>(null);
  const [period, setPeriod] = useState<Period>("today");
  const [note, setNote] = useState<string | null>(null);
  const [typed, setTyped] = useState("");

  const voice = useRef<VoiceIO | null>(null);
  const mic = useRef(false);
  const serverStt = useRef<boolean | null>(null);
  const gen = useRef(0);
  const karaoke = useRef<ReturnType<typeof setInterval> | null>(null);
  const pending = useRef<{ cards: CareCard[]; state: CardsState }>({ cards: [], state: "cancelled" });
  pending.current = { cards, state: cardsState };
  const pid = patient.id;

  useEffect(() => {
    const saved = localStorage.getItem(LANG_KEY);
    if (saved === "hi" || saved === "en") setLangState(saved);
    getProviders().then((p) => { serverStt.current = p.stt.length > 0; }).catch(() => { serverStt.current = false; });
  }, []);
  const setLang = (l: Lang) => { setLangState(l); localStorage.setItem(LANG_KEY, l); };

  const stopAll = useCallback(() => {
    gen.current += 1;
    voice.current?.stopPlayback();
    voice.current?.cancelListen();
    if (karaoke.current) clearInterval(karaoke.current);
    setOrb("idle");
  }, []);
  useEffect(() => () => {
    stopAll();
    voice.current?.close();
    voice.current = null; // a closed VoiceIO has no mic or audio context left; make a fresh one if we re-mount
    mic.current = false;
  }, [stopAll]);

  const player = () => (voice.current ||= new VoiceIO());
  const withMic = async () => {
    const v = player();
    if (!mic.current) { await v.init(); v.onLevel(setLevel); mic.current = true; }
    return v;
  };

  const speak = useCallback(async (text: string, audio: string | null, my: number) => {
    if (!text) return;
    setReply(text);
    const words = text.split(/\s+/).filter(Boolean).length;
    const dur = wavMs(audio) ?? words * 390;
    const start = performance.now();
    setSpoken(0);
    if (karaoke.current) clearInterval(karaoke.current);
    karaoke.current = setInterval(() => setSpoken(Math.min(words, Math.ceil(((performance.now() - start) / dur) * words))), 70);
    setOrb("speaking");
    await player().play(audio, text, lang, { bargeIn: false });
    if (karaoke.current) clearInterval(karaoke.current);
    if (gen.current !== my) return;
    setSpoken(words);
    setOrb("idle");
  }, [lang]); // eslint-disable-line react-hooks/exhaustive-deps

  const confirm = useCallback(async (my: number) => {
    const { cards: cs } = pending.current;
    setCardsState("applying");
    setOrb("thinking");
    try {
      const out = await applyAssistant(pid, cs.map((c) => c.action), lang);
      if (gen.current !== my) return;
      setCardsState("done");
      setUndo(out.undo);
      onChanged();
      await speak(out.reply, out.audio_b64, my);
    } catch {
      setCardsState("proposed");
      setOrb("idle");
      setNote("Couldn't save that. Please try again.");
    }
  }, [pid, lang, onChanged, speak]);

  const handle = useCallback(async (out: AskOut, viaVoice: boolean, my: number, listenAgain: () => void) => {
    setHeard(out.heard);
    if (out.intent === "confirm" || out.intent === "cancel") {
      if (pending.current.state !== "proposed" || !pending.current.cards.length) { await speak(SAY[lang].nothing, null, my); return; }
      if (out.intent === "confirm") { await confirm(my); return; }
      setCardsState("cancelled");
      await speak(SAY[lang].cancelled, null, my);
      return;
    }
    if (out.intent === "change") {
      setSummary(null);
      setUndo([]);
      setCards(out.proposals);
      setCardsState("proposed");
      pending.current = { cards: out.proposals, state: "proposed" };
      await speak(out.reply, out.audio_b64, my);
      if (viaVoice && gen.current === my) listenAgain(); // hands-free: wait for "haan" / "nahi"
      return;
    }
    if (out.intent === "summary" && out.summary) {
      setCards([]);
      setSummary(out.summary);
      setPeriod(out.summary.facts.period);
    }
    await speak(out.reply, out.audio_b64, my);
  }, [lang, speak, confirm]);

  const converse = useCallback(async (followUp = false): Promise<void> => {
    const my = ++gen.current;
    setNote(null);
    let v: VoiceIO;
    try { v = await withMic(); } catch { setNote("Microphone permission is needed. You can type below instead."); return; }
    setOrb("listening");
    let said: { audio?: Blob; text?: string } | null = null;
    if (serverStt.current !== false) {
      const r = await v.listen();
      if (gen.current !== my) return;
      if (r.kind === "speech") said = { audio: r.wav };
    } else if (browserSttAvailable()) {
      const r = await recognizeOnce("en", 9000); // en-IN writes Hinglish in Roman script, which the rules read
      if (gen.current !== my) return;
      if (r.kind === "speech") said = { text: r.text };
    } else {
      setOrb("idle");
      setNote("Speech recognition isn't available here. Please type instead.");
      return;
    }
    if (!said) {
      setOrb("idle");
      setNote(followUp ? "No answer heard. Tap Yes or Cancel." : "I didn't hear anything. Tap the orb and speak.");
      return;
    }
    setOrb("thinking");
    try {
      const out = await askAssistant(pid, { ...said, lang });
      if (gen.current !== my) return;
      await handle(out, true, my, () => { converse(true); });
    } catch (e) {
      if (gen.current !== my) return;
      if ((e as { status?: number }).status === 424 && browserSttAvailable()) {
        serverStt.current = false;
        setOrb("idle");
        setNote("Using the browser's speech recognition. Please say that again.");
        return;
      }
      setOrb("idle");
      setNote("Couldn't reach Anvaya. Is the backend running?");
    }
  }, [pid, lang, handle]); // eslint-disable-line react-hooks/exhaustive-deps

  const ask = useCallback(async (text: string) => {
    if (!text.trim()) return;
    stopAll();
    const my = gen.current;
    setNote(null);
    setHeard(text);
    setOrb("thinking");
    try {
      const out = await askAssistant(pid, { text, lang });
      if (gen.current !== my) return;
      await handle(out, false, my, () => {});
    } catch { setOrb("idle"); setNote("Couldn't reach Anvaya. Is the backend running?"); }
  }, [pid, lang, handle, stopAll]);

  const hear = useCallback(async (p: Period) => {
    stopAll();
    const my = gen.current;
    setNote(null);
    setHeard("");
    setCards([]);
    setPeriod(p);
    setOrb("thinking");
    try {
      const out = await getVoiceSummary(pid, p, lang);
      if (gen.current !== my) return;
      setSummary(out.summary);
      await speak(out.reply, out.audio_b64, my);
    } catch { setOrb("idle"); setNote("Couldn't reach Anvaya. Is the backend running?"); }
  }, [pid, lang, speak, stopAll]);

  const doUndo = async () => {
    stopAll();
    const my = gen.current;
    setOrb("thinking");
    try {
      const out = await applyAssistant(pid, undo, lang);
      if (gen.current !== my) return;
      setCardsState("undone");
      setUndo([]);
      onChanged();
      await speak(SAY[lang].undone, null, my);
    } catch { setOrb("idle"); setNote("Couldn't undo. Please change it in the editor."); }
  };

  // First request (from "Hear today", a suggestion, or ⌘K). Runs on mount only; in dev Strict Mode the
  // mount runs twice and the cleanup above cancels the first run, so the second one is the one that plays.
  useEffect(() => {
    if (request.period) hear(request.period);
    else if (request.prompt) ask(request.prompt);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [onClose]);

  const toggleTalk = () => {
    if (orb === "listening" || orb === "speaking" || orb === "thinking") { stopAll(); return; }
    converse();
  };
  const submit = (e: FormEvent) => { e.preventDefault(); const t = typed; setTyped(""); ask(t); };

  const first = patient.name.split(" ")[0];
  const STATE: Record<OrbState, string> = { idle: "Tap to talk", listening: "Listening…", thinking: "Thinking…", speaking: "Speaking… tap to stop" };
  const empty = !reply && !cards.length && !summary;

  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
      onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}
      className="fixed inset-0 z-[70] grid place-items-center bg-ink/55 p-3 backdrop-blur-md sm:p-6">
      <motion.div initial={{ opacity: 0, y: 24, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 16, scale: 0.98 }}
        transition={{ type: "spring", stiffness: 240, damping: 26 }} role="dialog" aria-modal aria-label="Ask Anvaya"
        className="relative flex max-h-full w-full max-w-[960px] flex-col overflow-hidden rounded-[34px] lg:h-[600px] bg-ink text-white shadow-2xl ring-1 ring-white/10">
        <div aria-hidden className="pointer-events-none absolute -left-32 -top-40 h-[420px] w-[420px] animate-drift rounded-full bg-brand/20 blur-[100px]" />
        <div aria-hidden className="pointer-events-none absolute -bottom-40 right-0 h-[420px] w-[420px] animate-drift-slow rounded-full bg-emerald-400/10 blur-[110px]" />
        <div aria-hidden className="pointer-events-none absolute inset-0 [background-image:radial-gradient(rgba(255,255,255,0.06)_1px,transparent_1px)] [background-size:22px_22px] [mask-image:radial-gradient(ellipse_70%_60%_at_30%_40%,black,transparent)]" />

        {/* Header */}
        <header className="relative flex flex-wrap items-center gap-3 px-6 pt-5">
          <span className="grid h-10 w-10 place-items-center rounded-2xl bg-gradient-to-b from-brand-300 to-brand-500 text-white shadow-glow"><Logo className="h-5 w-5" /></span>
          <div className="mr-auto">
            <div className="text-[15px] font-extrabold tracking-tight">Ask Anvaya</div>
            <div className="text-[11.5px] text-white/45">Hear how {first} is doing, or change the plan by voice</div>
          </div>
          {patients.length > 1 && (
            <div className="flex rounded-full bg-white/[0.06] p-1 ring-1 ring-white/10">
              {patients.map((x) => (
                <button key={x.id} onClick={() => { stopAll(); setReply(""); setCards([]); setSummary(null); setHeard(""); onPatient(x.id); }}
                  className={`relative flex items-center gap-1.5 rounded-full py-1 pl-1 pr-3 text-[12px] font-semibold ${x.id === pid ? "text-ink" : "text-white/55 hover:text-white"}`}>
                  {x.id === pid && <motion.span layoutId="asst-patient" className="absolute inset-0 rounded-full bg-brand" />}
                  <Image src="/3d/old_woman.png" alt="" width={20} height={20} className="relative" />
                  <span className="relative">{x.name.split(" ")[0]}</span>
                </button>
              ))}
            </div>
          )}
          <div className="flex rounded-full bg-white/[0.06] p-1 text-[12px] font-bold ring-1 ring-white/10" role="group" aria-label="Language">
            {([["en", "EN"], ["hi", "हिंदी"]] as const).map(([l, t]) => (
              <button key={l} onClick={() => setLang(l)} className={`relative rounded-full px-3 py-1 ${lang === l ? "text-ink" : "text-white/55 hover:text-white"}`}>
                {lang === l && <motion.span layoutId="asst-lang" className="absolute inset-0 rounded-full bg-white" />}
                <span className="relative">{t}</span>
              </button>
            ))}
          </div>
          <button onClick={onClose} aria-label="Close" className="grid h-9 w-9 place-items-center rounded-full text-white/50 transition hover:rotate-90 hover:bg-white/10 hover:text-white">
            <Icon name="x" size={18} />
          </button>
        </header>

        {/* Body */}
        <div className="relative grid min-h-0 flex-1 gap-6 overflow-y-auto px-6 py-5 scroll-thin lg:grid-cols-[290px_minmax(0,1fr)]">
          <div className="flex flex-col items-center text-center">
            <button onClick={toggleTalk} aria-label={orb === "idle" ? "Talk to Anvaya" : "Stop"} className="rounded-full outline-none focus-visible:ring-4 focus-visible:ring-brand/40">
              <Orb state={orb} level={level} size={168}>
                <span className="drop-shadow">
                  {orb === "listening" ? <Icon name="mic" size={34} /> : orb === "thinking" ? <span className="flex gap-1.5">{[0, 1, 2].map((d) => <motion.span key={d} animate={{ y: [0, -6, 0] }} transition={{ repeat: Infinity, duration: 0.8, delay: d * 0.15 }} className="h-2.5 w-2.5 rounded-full bg-white" />)}</span>
                    : orb === "speaking" ? <Icon name="volume" size={34} /> : <Icon name="mic" size={34} />}
                </span>
              </Orb>
            </button>
            <div className="mt-5 text-[15px] font-bold">{STATE[orb]}</div>
            <div className="mt-1 max-w-[260px] text-[12.5px] leading-relaxed text-white/45">
              {orb === "listening" ? "Speak naturally. I stop when you pause."
                : cards.length && cardsState === "proposed" ? "Say “haan” to go ahead, or “nahi” to cancel."
                : `Try: “${suggestions(patient, lang)[0]}”`}
            </div>
            <AnimatePresence mode="wait">
              {heard && (
                <motion.div key={heard} initial={{ opacity: 0, y: 10, scale: 0.96 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0 }}
                  className="mt-5 max-w-full self-stretch rounded-[22px] rounded-br-md bg-brand px-4 py-3 text-left text-ink shadow-glow">
                  <div className="text-[10px] font-bold uppercase tracking-[0.16em] text-ink/50">You said</div>
                  <div className="mt-0.5 text-[14.5px] font-semibold leading-snug">“{heard}”</div>
                </motion.div>
              )}
            </AnimatePresence>
            {note && <div className="mt-3 rounded-xl bg-amber-300/10 px-3 py-2 text-[12px] text-amber-200">{note}</div>}
          </div>

          <div className="min-w-0">
            {empty ? (
              <div>
                <div className="text-[11px] font-bold uppercase tracking-[0.18em] text-brand">Namaste</div>
                <h3 className="mt-1 text-[26px] font-extrabold leading-tight tracking-tight">What would you like to know<br />or change for {first}?</h3>
                <div className="mt-5 grid gap-2.5 sm:grid-cols-3">
                  {[
                    { icon: "speaking_head", t: "Hear the day", d: "A spoken summary of doses, symptoms and alerts.", go: () => hear("today") },
                    { icon: "pill", t: "Change medicines", d: "Stock, dose, times — add or stop one.", go: () => ask(suggestions(patient, lang)[2]) },
                    { icon: "telephone_receiver", t: "Calls", d: "Move a call time, or ring them right now.", go: () => ask(suggestions(patient, lang)[3]) },
                  ].map((x, i) => (
                    <motion.button key={x.t} onClick={x.go} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 + i * 0.08 }}
                      className="group rounded-[22px] bg-white/[0.05] p-4 text-left ring-1 ring-white/10 transition hover:-translate-y-0.5 hover:bg-white/[0.09]">
                      <Image src={`/3d/${x.icon}.png`} alt="" width={34} height={34} className="transition-transform group-hover:-rotate-6 group-hover:scale-110" />
                      <div className="mt-3 text-[14px] font-bold">{x.t}</div>
                      <div className="mt-0.5 text-[12px] leading-snug text-white/45">{x.d}</div>
                    </motion.button>
                  ))}
                </div>
                <p className="mt-5 text-[12px] leading-relaxed text-white/35">Nothing changes until you say yes. Anvaya never gives medical advice — for that, please ask the doctor.</p>
              </div>
            ) : (
              <div>
                {reply && <Karaoke text={reply} spoken={spoken} />}
                {cards.length > 0 && (
                  <>
                    <div className="mt-5 grid gap-2.5 sm:grid-cols-2">
                      {cards.map((c, i) => <ChangeCard key={`${c.title}-${i}`} c={c} state={cardsState} i={i} />)}
                    </div>
                    <div className="mt-4 flex flex-wrap items-center gap-3">
                      {cardsState === "proposed" && <>
                        <button onClick={() => { stopAll(); confirm(gen.current); }} className="btn-lime h-11 px-5 text-[14px]"><Icon name="check" size={15} /> Yes, do it</button>
                        <button onClick={() => { stopAll(); setCardsState("cancelled"); }} className="inline-flex h-11 items-center rounded-full px-5 text-[14px] font-semibold text-white/70 ring-1 ring-white/15 hover:bg-white/10">Cancel</button>
                        <span className="text-[12px] text-white/40">or just say “haan” / “yes”</span>
                      </>}
                      {cardsState === "applying" && <span className="text-[13px] text-white/60">Saving…</span>}
                      {cardsState === "done" && <>
                        <span className="chip bg-brand py-1.5 text-[13px] text-ink"><Icon name="check" size={13} /> Saved</span>
                        {undo.length > 0 && <button onClick={doUndo} className="inline-flex h-9 items-center gap-1.5 rounded-full px-4 text-[13px] font-semibold text-white/70 ring-1 ring-white/15 hover:bg-white/10"><Icon name="refresh" size={13} /> Undo</button>}
                      </>}
                      {cardsState === "cancelled" && <span className="text-[13px] text-white/45">Nothing changed.</span>}
                      {cardsState === "undone" && <span className="text-[13px] text-white/45">Back to how it was.</span>}
                    </div>
                  </>
                )}
                {summary && <SummaryView s={summary} period={period} onPeriod={hear} />}
              </div>
            )}
          </div>
        </div>

        {/* Footer: suggestions + type instead */}
        <footer className="relative border-t border-white/10 px-6 pb-5 pt-3.5">
          <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-3 scroll-thin">
            {suggestions(patient, lang).map((s) => (
              <button key={s} onClick={() => ask(s)} className="shrink-0 rounded-full bg-white/[0.06] px-3.5 py-1.5 text-[12.5px] font-medium text-white/70 ring-1 ring-white/10 transition hover:bg-brand hover:text-ink">
                {s}
              </button>
            ))}
          </div>
          <form onSubmit={submit} className="flex items-center gap-2">
            <button type="button" onClick={toggleTalk} aria-label="Talk" className={`grid h-12 w-12 shrink-0 place-items-center rounded-full transition ${orb === "listening" ? "bg-brand text-ink" : "bg-white/10 text-white hover:bg-white/15"}`}>
              <Icon name="mic" size={18} />
            </button>
            <input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={lang === "hi" ? "Ya likhiye: Amlodipine ka stock 30 kar do" : "Or type: set Amlodipine stock to 30"}
              className="h-12 min-w-0 flex-1 rounded-full bg-white/[0.06] px-5 text-[14px] text-white ring-1 ring-white/10 placeholder:text-white/30 focus:outline-none focus:ring-2 focus:ring-brand/50" />
            <button type="submit" disabled={!typed.trim()} aria-label="Send" className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-brand text-ink transition enabled:hover:scale-105 disabled:opacity-40">
              <Icon name="arrow-right" size={18} />
            </button>
          </form>
        </footer>
      </motion.div>
    </motion.div>
  );
}

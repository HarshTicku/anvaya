"use client";
import { AnimatePresence, motion } from "framer-motion";
import Image from "next/image";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  acceptCall, declineCall, endCall, getAcks, getIncoming, getPatient, getProviders, LANG_NAME, sendTurn, startCall,
  type Ack, type Patient, type Turn,
} from "@/lib/api";
import { VoiceIO } from "@/lib/audio";
import { LiveVoiceCall, type LiveMsg, type LiveStart } from "@/lib/liveVoice";
import { browserSttAvailable, recognizeOnce } from "@/lib/browserSpeech";
import Icon from "@/components/Icon";
import { Logo } from "@/components/Sidebar";
import Orb, { type OrbState } from "@/components/voice/Orb";
import PetalVoice from "@/components/voice/PetalVoice";

type Phase = "idle" | "ringing" | "connecting" | "in_call" | "ended";
type Mode = "speaking" | "listening" | "thinking";
type Line = { speaker: "anvaya" | "patient"; text: string; text_en?: string | null; provider?: string | null };

const MODE_LABEL: Record<Mode, string> = {
  listening: "Listening… please speak",
  speaking: "Anvaya is speaking. You can interrupt.",
  thinking: "Understanding…",
};

export default function CallPage({ params }: { params: { id: string } }) {
  const pid = Number(params.id);
  const [patient, setPatient] = useState<Patient | null>(null);
  const [phase, setPhase] = useState<Phase>("idle");
  const [mode, setMode] = useState<Mode>("thinking");
  const [current, setCurrent] = useState<Turn | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [incoming, setIncoming] = useState<{ id: number; slot: string } | null>(null);
  const [level, setLevel] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const voice = useRef<VoiceIO | null>(null);
  const active = useRef(false);
  const gen = useRef(0); // each call gets a generation; stale loops exit
  const callId = useRef<number | null>(null);
  const serverStt = useRef(true);
  const log = useRef<HTMLDivElement>(null); // the transcript box
  // Voice to voice (Gemini Live) is a backup mode: used only when the backend has GEMINI_LIVE_API_KEY set and
  // reports voice_live. Otherwise (the default) the STT -> LLM -> TTS loop below runs, unchanged.
  const liveMode = useRef(false);
  const liveCall = useRef<LiveVoiceCall | null>(null);
  const [liveModel, setLiveModel] = useState<string | null>(null);
  const [hearing, setHearing] = useState("");

  useEffect(() => {
    getPatient(pid).then(setPatient).catch(() => setError("Patient not found"));
    getProviders().then((p) => {
      serverStt.current = p.stt.length > 0;
      liveMode.current = !!p.voice_live;
      setLiveModel(p.voice_live ? p.voice_live_model || "gemini-live" : null);
    }).catch(() => {});
  }, [pid]);

  // Poll for an incoming (caregiver-triggered or scheduled) call while idle.
  useEffect(() => {
    if (phase !== "idle" && phase !== "ended") return;
    const t = setInterval(() => {
      getIncoming(pid).then((c) => { if (c) { setIncoming(c); setPhase("ringing"); } }).catch(() => {});
    }, 3000);
    return () => clearInterval(t);
  }, [phase, pid]);

  // Scroll the transcript box only (scrollIntoView would also scroll the page and hide Anvaya's question).
  useEffect(() => { const el = log.current; if (el) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" }); }, [lines]);
  useEffect(() => () => { active.current = false; voice.current?.close(); liveCall.current?.close(); }, []);

  const ensureVoice = async () => {
    if (!voice.current) {
      const v = new VoiceIO();
      await v.init();
      v.onLevel(setLevel);
      voice.current = v;
    }
    return voice.current;
  };

  const loop = useCallback(async (first: Turn) => {
    const v = voice.current!;
    const myGen = gen.current;
    const alive = () => active.current && gen.current === myGen;
    const lang = first.language;
    let turn: Turn = first;
    // A short "Achha." the instant the patient stops talking, while the server works on the reply.
    const acksP = getAcks(lang);
    let ackN = 0;
    const ackThen = async <T,>(work: Promise<T>, spokeMs = 1000): Promise<T> => {
      const acks = await Promise.race([acksP, Promise.resolve([] as Ack[])]);
      // no "Achha." for a short blip (cough, click) that may turn out to have no words
      const a = acks.length && spokeMs >= 600 ? acks[ackN++ % acks.length] : null;
      const playing = a ? v.play(a.audio_b64, a.text, lang, { bargeIn: false }).catch(() => undefined) : Promise.resolve(undefined);
      try { return await work; } finally { await playing; }
    };
    while (alive()) {
      // Empty line = the server heard no words (noise): say nothing, just keep listening.
      let bargedIn = false;
      if (turn.line) {
        setCurrent(turn);
        setLines((l) => [...l, { speaker: "anvaya", text: turn.line, text_en: turn.line_en, provider: turn.tts_provider }]);
        setMode("speaking");
        ({ bargedIn } = await v.play(turn.audio_b64, turn.line, lang));
      }
      if (!alive()) return;
      if (turn.ended) { setPhase("ended"); active.current = false; return; }
      setMode("listening");
      let next: Turn | null = null;
      try {
        if (serverStt.current) {
          const r = await v.listen();
          if (!alive()) return;
          setMode("thinking");
          if (r.kind === "speech") {
            try {
              // Keep listening while Anvaya prepares her reply: if the patient was only pausing and carries
              // on, drop that reply and send the whole sentence again (the server undoes the first half).
              let rr = r;
              let amend = false;
              for (;;) {
                const sent = sendTurn(callId.current!, { audio: rr.wav, speechScore: rr.score, amend });
                sent.catch(() => {});
                const watch = v.watchResume();
                const replyP = ackThen(sent, rr.ms);
                replyP.catch(() => {});
                const out = await Promise.race([replyP.then((t) => ({ t })), watch.resumed.then(() => ({ t: null as Turn | null }))]);
                if (!watch.didResume()) { watch.stop(); next = out.t; break; }
                v.stopPlayback();
                setMode("listening");
                const more = await v.listen();
                if (!alive()) return;
                await sent.catch(() => null);   // the first half must be on the server before we amend it
                setMode("thinking");
                if (more.kind !== "speech") { next = await replyP; break; }
                rr = more;
                amend = true;
              }
            } catch (e: any) {
              if (e?.status === 424 && browserSttAvailable()) serverStt.current = false; // re-listen with browser STT
              else throw e;
            }
          } else {
            next = await sendTurn(callId.current!, { event: r.kind });
          }
        }
        if (!next && !serverStt.current) {
          if (bargedIn) v.cancelListen();
          setMode("listening");
          const r = await recognizeOnce(lang);
          if (!alive()) return;
          setMode("thinking");
          next = r.kind === "speech"
            ? await ackThen(sendTurn(callId.current!, { text: r.text, sttProvider: "browser" }))
            : await sendTurn(callId.current!, { event: "silence" });
        }
      } catch (e) {
        if (!alive()) return;
        setError("Connection problem — please try again.");
        active.current = false;
        setPhase("ended");
        return;
      }
      if (!next) continue;
      if (next.patient_text !== null && next.patient_text !== undefined) {
        setLines((l) => [...l, { speaker: "patient", text: next!.patient_text || "…", provider: next!.stt_provider }]);
      }
      turn = next;
    }
  }, []);

  const beginLive = async (start: LiveStart) => {
    setError(null);
    setLines([]);
    setHearing("");
    setCurrent(null);
    setPhase("connecting");
    const lc = new LiveVoiceCall((m: LiveMsg) => {
      if (liveCall.current !== lc) return;
      switch (m.type) {
        case "call":
          callId.current = m.call_id;
          setPhase("in_call");
          setMode("thinking");
          break;
        case "line":
          if (m.speaker === "patient") setHearing("");
          else setCurrent({ line: m.text, line_en: m.text_en || "" } as Turn);
          setLines((l) => [...l, { speaker: m.speaker, text: m.text, text_en: m.text_en, provider: m.provider }]);
          break;
        case "state":
          setMode(m.mode);
          break;
        case "hearing":
          setHearing(m.text);
          break;
        case "interrupted":
          setMode("listening");
          break;
        case "ended":
        case "closed": {
          // let her hear the goodbye to the end before the screen changes
          setTimeout(() => { if (liveCall.current === lc) { lc.close(); liveCall.current = null; setPhase("ended"); } },
            lc.pendingMs() + 300);
          break;
        }
        case "error":
          setError(m.error === "gemini_live_failed"
            ? `Gemini Live couldn't connect${m.detail ? `: ${m.detail}` : ""}. Check GEMINI_API_KEY in .env.`
            : "Couldn't connect the call.");
          lc.close();
          liveCall.current = null;
          setPhase((ph) => (ph === "connecting" ? "idle" : "ended"));
          break;
      }
    }, setLevel);
    liveCall.current = lc;
    try {
      await lc.start(start);
    } catch {
      lc.close();
      liveCall.current = null;
      setError("Microphone permission is needed for the call.");
      setPhase("idle");
    }
  };

  const begin = async (fn: () => Promise<{ call_id: number; turn: Turn }>, live?: LiveStart) => {
    if (live && liveMode.current) return beginLive(live);
    setError(null);
    setLines([]);
    setPhase("connecting");
    try {
      await ensureVoice();
    } catch {
      setError("Microphone permission is needed for the call.");
      setPhase("idle");
      return;
    }
    try {
      const { call_id, turn } = await fn();
      callId.current = call_id;
      gen.current += 1;
      active.current = true;
      setPhase("in_call");
      loop(turn);
    } catch {
      setError("Couldn't connect the call.");
      setPhase("idle");
    }
  };

  const hangUp = async () => {
    if (liveCall.current) {
      liveCall.current.hangUp();
      liveCall.current = null;
      setPhase("ended");
      return;
    }
    active.current = false;
    gen.current += 1;
    voice.current?.stopPlayback();
    voice.current?.cancelListen();
    if (callId.current) await endCall(callId.current).catch(() => {});
    setPhase("ended");
  };

  const lang = patient?.language || "hi";

  const orb: OrbState = mode === "listening" ? "listening" : mode === "speaking" ? "speaking" : "thinking";
  const first = patient?.name.split(" ")[0];

  return (
    <main className="relative flex min-h-screen flex-col overflow-hidden bg-[#141c16] text-white [color-scheme:dark]">
      {/* backdrop: lime aura + dot grid, as in Ask Anvaya */}
      <div aria-hidden className="pointer-events-none absolute -left-40 -top-40 h-[520px] w-[520px] animate-drift rounded-full bg-brand/20 blur-[120px]" />
      <div aria-hidden className="pointer-events-none absolute -bottom-48 -right-24 h-[520px] w-[520px] animate-drift-slow rounded-full bg-emerald-400/10 blur-[130px]" />
      <div aria-hidden className="pointer-events-none absolute inset-0 [background-image:radial-gradient(rgba(255,255,255,0.05)_1px,transparent_1px)] [background-size:24px_24px] [mask-image:radial-gradient(ellipse_70%_60%_at_50%_40%,black,transparent)]" />

      <header className="no-print relative grid grid-cols-[1fr_auto_1fr] items-center gap-3 px-5 py-4 text-[13px]">
        <Link href="/home" className="flex items-center gap-2 justify-self-start rounded-full py-1 pl-1 pr-3 font-semibold text-white/60 transition-colors hover:bg-white/10 hover:text-white">
          <span className="grid h-8 w-8 place-items-center rounded-full bg-brand text-white"><Logo className="h-4 w-4" /></span> Anvaya
        </Link>
        {patient ? (
          <span className="flex items-center gap-2 rounded-full bg-white/[0.06] py-1 pl-1 pr-4 ring-1 ring-white/10">
            <Image src="/3d/old_woman.png" alt="" width={26} height={26} />
            <span className="truncate font-semibold">{first}&apos;s phone</span>
            <span className="hidden text-white/40 sm:inline">· {patient.city} · {LANG_NAME[lang]}</span>
          </span>
        ) : <span />}
        <span className="flex items-center gap-2 justify-self-end text-[12px] text-white/35">
          {liveModel && <span title="Voice to voice: Gemini hears and speaks, Anvaya's engine picks every line" className="rounded-full bg-brand/15 px-2.5 py-0.5 font-semibold text-brand ring-1 ring-brand/25">{liveModel}</span>}
          {phase === "in_call" ? <span className="flex items-center gap-1.5"><span className="h-2 w-2 animate-pulse rounded-full bg-red-500" />On call</span> : ""}
        </span>
      </header>

      <AnimatePresence>
        {error && (
          <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
            className="relative mx-auto mt-2 flex items-center gap-2 rounded-full bg-red-500/15 px-5 py-2.5 text-[15px] text-red-100 ring-1 ring-red-400/30">
            <Icon name="alert" size={16} /> {error}
          </motion.div>
        )}
      </AnimatePresence>

      {(phase === "idle" || phase === "ended") && (
        <section className="relative flex flex-1 flex-col items-center justify-center gap-10 px-6 pb-10 text-center">
          {phase === "ended" && current && (
            <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}
              className="max-w-2xl rounded-[28px] bg-white/[0.05] px-8 py-6 ring-1 ring-white/10">
              <div className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-[12px] font-bold uppercase tracking-[0.14em] text-white/60">
                <Icon name="phone-off" size={13} />Call ended
              </div>
              <div lang={lang} className="mt-4 text-[28px] font-bold leading-snug">{current.line}</div>
              {current.line_en && current.line_en !== current.line && <div className="mt-2 text-[17px] text-white/45">{current.line_en}</div>}
            </motion.div>
          )}
          <button onClick={() => begin(() => startCall(pid, "inbound"), { patientId: pid, direction: "inbound" })}
            className="group flex flex-col items-center gap-6 rounded-full outline-none focus-visible:ring-4 focus-visible:ring-brand/40">
            <span className="transition-transform duration-300 group-hover:scale-105 group-active:scale-95">
              <Orb state="idle" size={190}><Icon name="phone" size={64} strokeWidth={1.5} /></Orb>
            </span>
            <span className="text-[34px] font-extrabold tracking-tight">Call Anvaya</span>
          </button>
          <p className="max-w-sm text-[18px] leading-relaxed text-white/50">Press to talk to Anvaya any time. Anvaya will also ring this phone at medicine time.</p>
        </section>
      )}

      {phase === "ringing" && incoming && (
        <section className="relative flex flex-1 flex-col items-center justify-between gap-12 px-6 pb-16 pt-14 text-center">
          <div className="flex flex-col items-center">
            <div className="relative grid h-48 w-48 place-items-center">
              {[0, 0.6, 1.2].map((d) => (
                <span key={d} aria-hidden className="absolute inset-0 animate-ping2 rounded-full border-2 border-brand/50" style={{ animationDelay: `${d}s` }} />
              ))}
              <motion.span animate={{ rotate: [0, -8, 8, -8, 8, 0] }} transition={{ repeat: Infinity, duration: 1.2, repeatDelay: 0.8 }}
                className="grid h-36 w-36 place-items-center rounded-full bg-gradient-to-b from-brand-300 to-brand-500 text-white shadow-glow">
                <Logo className="h-16 w-16" />
              </motion.span>
            </div>
            <div className="mt-8 text-[44px] font-extrabold leading-tight tracking-tight sm:text-[56px]">Anvaya is calling…</div>
            <div className="mt-4 flex items-center gap-2.5 rounded-full bg-white/[0.07] px-5 py-2 text-[20px] text-white/75 ring-1 ring-white/10">
              <Image src={incoming.slot === "evening" ? "/3d/spiral_calendar.png" : "/3d/sun.png"} alt="" width={26} height={26} />
              {incoming.slot === "evening" ? "Evening" : "Morning"} medicine check
            </div>
          </div>
          <div className="flex gap-20 sm:gap-32">
            <button onClick={() => { declineCall(incoming.id).catch(() => {}); setIncoming(null); setPhase("idle"); }}
              className="group flex flex-col items-center gap-3 rounded-full outline-none focus-visible:ring-4 focus-visible:ring-red-400/40">
              <span className="grid h-24 w-24 place-items-center rounded-full bg-red-500 text-white shadow-lg transition-transform group-hover:scale-105 group-active:scale-95">
                <Icon name="phone-off" size={40} strokeWidth={1.6} />
              </span>
              <span className="text-[22px] font-semibold text-white/80">Decline</span>
            </button>
            <button onClick={() => { const id = incoming.id; setIncoming(null); begin(() => acceptCall(id), { callId: id }); }}
              className="group flex flex-col items-center gap-3 rounded-full outline-none focus-visible:ring-4 focus-visible:ring-brand/40">
              <span className="relative grid h-24 w-24 place-items-center rounded-full bg-brand text-ink shadow-glow transition-transform group-hover:scale-105 group-active:scale-95">
                <span aria-hidden className="absolute inset-0 animate-ping2 rounded-full bg-brand/40" />
                <motion.span animate={{ rotate: [0, -14, 14, -14, 0] }} transition={{ repeat: Infinity, duration: 0.9, repeatDelay: 0.9 }} className="relative">
                  <Icon name="phone" size={40} strokeWidth={1.8} />
                </motion.span>
              </span>
              <span className="text-[22px] font-semibold text-white">Accept</span>
            </button>
          </div>
        </section>
      )}

      {phase === "connecting" && (
        <section className="relative flex flex-1 flex-col items-center justify-center gap-6">
          <PetalVoice state="thinking" size={150} />
          <span className="text-[30px] font-bold text-white/80">Connecting…</span>
        </section>
      )}

      {phase === "in_call" && (
        <section className="relative flex flex-1 flex-col">
          <div className="flex flex-1 flex-col items-center justify-center px-6 py-6 text-center">
            <AnimatePresence mode="wait">
              <motion.div key={current?.line || "…"} initial={{ opacity: 0, y: 14, filter: "blur(6px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                exit={{ opacity: 0, y: -10 }} transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }} className="max-w-4xl">
                <div lang={lang} className="text-[36px] font-extrabold leading-[1.18] tracking-tight sm:text-[44px] md:text-[50px] md:leading-[1.14]">
                  {current?.line}
                </div>
                {current?.line_en && current.line_en !== current.line && (
                  <div className="mx-auto mt-4 max-w-3xl text-[18px] leading-relaxed text-white/45">{current.line_en}</div>
                )}
              </motion.div>
            </AnimatePresence>

            <div className="mt-8 flex flex-col items-center gap-4">
              <PetalVoice state={orb} level={level} size={150} />
              <div className={`rounded-full px-5 py-2 text-[19px] font-semibold ${mode === "listening" ? "bg-brand text-ink" : "bg-white/[0.07] text-white/80"}`}>{MODE_LABEL[mode]}</div>
            </div>
          </div>

          <div className="mx-auto mb-6 w-full max-w-3xl px-4">
            <div ref={log} className="max-h-40 space-y-2 overflow-y-auto rounded-[26px] bg-white/[0.04] p-4 ring-1 ring-white/[0.08] scroll-thin">
              {lines.map((l, i) => (
                <motion.div key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
                  className={`flex items-end gap-2 ${l.speaker === "patient" ? "justify-end" : ""}`}>
                  {l.speaker === "anvaya" && (
                    <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-brand text-white"><Logo className="h-3.5 w-3.5" /></span>
                  )}
                  <span className={`max-w-[80%] px-4 py-2 text-[16px] leading-snug ${l.speaker === "anvaya"
                    ? "rounded-[20px] rounded-bl-md bg-white/[0.08] text-white/85"
                    : "rounded-[20px] rounded-br-md bg-brand font-semibold text-ink"}`}>
                    {l.text}
                  </span>
                  {l.speaker === "patient" && <Image src="/3d/old_woman.png" alt="" width={28} height={28} className="shrink-0" />}
                </motion.div>
              ))}
              {hearing && (
                <div className="flex justify-end"><span className="max-w-[80%] rounded-[20px] rounded-br-md bg-brand/25 px-4 py-2 text-[16px] italic text-white/80">{hearing}…</span></div>
              )}
              {lines.length === 0 && !hearing && <div className="py-1.5 text-center text-[15px] text-white/35">What you and Anvaya say will appear here.</div>}
            </div>
          </div>

          <div className="flex justify-center pb-8">
            <button onClick={hangUp}
              className="inline-flex h-[72px] items-center gap-3 rounded-full bg-red-500 px-14 text-[30px] font-bold text-white shadow-lg transition-transform hover:scale-[1.03] active:scale-95">
              <Icon name="phone-off" size={30} strokeWidth={1.75} />
              End call
            </button>
          </div>
        </section>
      )}
    </main>
  );
}

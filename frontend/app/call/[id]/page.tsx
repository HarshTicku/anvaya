"use client";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  acceptCall, declineCall, endCall, getAcks, getIncoming, getPatient, getProviders, LANG_NAME, sendTurn, startCall,
  type Ack, type Patient, type Turn,
} from "@/lib/api";
import { VoiceIO } from "@/lib/audio";
import { browserSttAvailable, recognizeOnce } from "@/lib/browserSpeech";
import Icon from "@/components/Icon";

type Phase = "idle" | "ringing" | "connecting" | "in_call" | "ended";
type Mode = "speaking" | "listening" | "thinking";
type Line = { speaker: "anvaya" | "patient"; text: string; text_en?: string | null; provider?: string | null };

const MODE_LABEL: Record<Mode, string> = {
  listening: "Listening — please speak",
  speaking: "Anvaya is speaking (you can interrupt)",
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
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    getPatient(pid).then(setPatient).catch(() => setError("Patient not found"));
    getProviders().then((p) => { serverStt.current = p.stt.length > 0; }).catch(() => {});
  }, [pid]);

  // Poll for an incoming (caregiver-triggered or scheduled) call while idle.
  useEffect(() => {
    if (phase !== "idle" && phase !== "ended") return;
    const t = setInterval(() => {
      getIncoming(pid).then((c) => { if (c) { setIncoming(c); setPhase("ringing"); } }).catch(() => {});
    }, 3000);
    return () => clearInterval(t);
  }, [phase, pid]);

  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [lines]);
  useEffect(() => () => { active.current = false; voice.current?.close(); }, []);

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
          const r = await v.listen(turn.pause_ms);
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
                const more = await v.listen(turn.pause_ms);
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

  const begin = async (fn: () => Promise<{ call_id: number; turn: Turn }>) => {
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
    active.current = false;
    gen.current += 1;
    voice.current?.stopPlayback();
    voice.current?.cancelListen();
    if (callId.current) await endCall(callId.current).catch(() => {});
    setPhase("ended");
  };

  const lang = patient?.language || "hi";

  return (
    <main className="flex min-h-screen flex-col bg-zinc-950 text-zinc-50 [color-scheme:dark]">
      <header className="no-print grid grid-cols-[1fr_auto_1fr] items-center gap-3 border-b border-white/[0.06] px-5 py-3 text-[13px] text-zinc-400">
        <Link href="/" className="flex items-center gap-1.5 justify-self-start hover:text-white">
          <Icon name="arrow-left" size={15} /> Anvaya
        </Link>
        <span className="truncate text-center text-zinc-300">
          {patient ? <>{`${patient.name}'s phone`} <span className="text-zinc-500">· {patient.city} · {LANG_NAME[lang]}</span></> : ""}
        </span>
        <span />
      </header>

      {error && (
        <div className="mx-auto mt-4 flex items-center gap-2 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-2 text-sm text-red-200">
          <Icon name="alert" size={15} /> {error}
        </div>
      )}

      {(phase === "idle" || phase === "ended") && (
        <section className="flex flex-1 flex-col items-center justify-center gap-12 px-6 text-center">
          {phase === "ended" && current && (
            <div className="max-w-2xl">
              <div className="inline-flex items-center gap-2 text-xs font-medium uppercase tracking-[0.14em] text-zinc-500">
                <span className="h-1.5 w-1.5 rounded-full bg-zinc-500" />Call ended
              </div>
              <div lang={lang} className="mt-4 text-3xl font-medium leading-snug text-zinc-100">{current.line}</div>
              <div className="mt-3 text-base text-zinc-500">{current.line_en}</div>
            </div>
          )}
          <button onClick={() => begin(() => startCall(pid, "inbound"))}
            className="group flex flex-col items-center gap-5 rounded-2xl p-2 focus-visible:ring-offset-zinc-950">
            <span className="grid h-40 w-40 place-items-center rounded-full bg-emerald-600 text-white ring-1 ring-inset ring-white/10 transition-colors group-hover:bg-emerald-500 group-active:bg-emerald-700">
              <Icon name="phone" size={64} strokeWidth={1.5} />
            </span>
            <span className="text-3xl font-semibold tracking-tight">Call Anvaya</span>
          </button>
          <p className="max-w-sm text-base leading-relaxed text-zinc-500">Press to talk to Anvaya any time. Anvaya will also ring this phone at medicine time.</p>
        </section>
      )}

      {phase === "ringing" && incoming && (
        <section className="flex flex-1 flex-col items-center justify-between gap-12 px-6 pb-16 pt-20 text-center">
          <div className="flex flex-col items-center">
            <div className="grid h-36 w-36 place-items-center rounded-full border border-white/[0.06]">
              <div className="grid h-28 w-28 place-items-center rounded-full bg-zinc-800 text-5xl font-medium text-zinc-100 ring-1 ring-white/10">A</div>
            </div>
            <div className="mt-8 text-4xl font-semibold tracking-tight sm:text-5xl">Anvaya is calling…</div>
            <div className="mt-3 flex items-center gap-2 text-xl text-zinc-400">
              <Icon name="pill" size={20} className="text-zinc-500" />
              {incoming.slot === "evening" ? "Evening" : "Morning"} medicine check
            </div>
          </div>
          <div className="flex gap-20 sm:gap-28">
            <button onClick={() => { declineCall(incoming.id).catch(() => {}); setIncoming(null); setPhase("idle"); }}
              className="group flex flex-col items-center gap-3 rounded-2xl p-1 focus-visible:ring-offset-zinc-950">
              <span className="grid h-24 w-24 place-items-center rounded-full bg-red-600 text-white transition-colors group-hover:bg-red-500 group-active:bg-red-700">
                <Icon name="phone-off" size={40} strokeWidth={1.6} />
              </span>
              <span className="text-xl font-medium text-zinc-200">Decline</span>
            </button>
            <button onClick={() => { const id = incoming.id; setIncoming(null); begin(() => acceptCall(id)); }}
              className="group flex flex-col items-center gap-3 rounded-2xl p-1 focus-visible:ring-offset-zinc-950">
              <span className="grid h-24 w-24 place-items-center rounded-full bg-emerald-600 text-white transition-colors group-hover:bg-emerald-500 group-active:bg-emerald-700">
                <Icon name="phone" size={40} strokeWidth={1.6} />
              </span>
              <span className="text-xl font-medium text-zinc-200">Accept</span>
            </button>
          </div>
        </section>
      )}

      {phase === "connecting" && (
        <section className="flex flex-1 flex-col items-center justify-center gap-4 text-zinc-400">
          <Icon name="phone" size={28} className="text-zinc-600" />
          <span className="text-3xl font-medium">Connecting…</span>
        </section>
      )}

      {phase === "in_call" && (
        <section className="flex flex-1 flex-col">
          <div className="flex flex-1 flex-col items-center justify-center px-6 py-10 text-center">
            <div className="text-xs font-medium uppercase tracking-[0.16em] text-zinc-500">Anvaya</div>
            <div lang={lang} className="mt-5 max-w-4xl text-[40px] font-semibold leading-[1.18] tracking-tight text-white sm:text-5xl md:text-6xl md:leading-[1.15]">
              {current?.line}
            </div>
            <div className="mt-5 max-w-3xl text-lg leading-relaxed text-zinc-400">{current?.line_en}</div>

            <div className="mt-12 flex flex-col items-center gap-4">
              <div className="relative grid h-24 w-24 place-items-center">
                <div className={`absolute inset-0 rounded-full border ${mode === "listening" ? "border-emerald-400/50 bg-emerald-400/10" : mode === "speaking" ? "border-indigo-300/30 bg-indigo-300/[0.06]" : "border-white/10"}`}
                  style={{ transform: `scale(${1 + (mode === "listening" ? level * 0.8 : 0)})`, transition: "transform 80ms linear" }} />
                <div className={`relative grid h-16 w-16 place-items-center rounded-full ${mode === "listening" ? "bg-emerald-500 text-white" : mode === "speaking" ? "bg-indigo-400 text-white" : "bg-zinc-800 text-zinc-300"}`}>
                  <Icon name={mode === "listening" ? "mic" : mode === "speaking" ? "volume" : "dots"} size={26} strokeWidth={mode === "thinking" ? 3 : 1.75} />
                </div>
              </div>
              <div className="text-lg text-zinc-300">{MODE_LABEL[mode]}</div>
            </div>
          </div>

          <div className="mx-auto mb-6 w-full max-w-3xl px-4">
            <div className="max-h-56 overflow-y-auto rounded-xl border border-white/[0.07] bg-white/[0.02] px-4 py-3 text-left text-[15px]">
              {lines.map((l, i) => (
                <div key={i} className="grid grid-cols-[4.5rem_1fr] gap-3 py-1.5">
                  <span className={`pt-0.5 text-[11px] font-medium uppercase tracking-[0.08em] ${l.speaker === "anvaya" ? "text-indigo-300/80" : "text-zinc-500"}`}>
                    {l.speaker === "anvaya" ? "Anvaya" : "Patient"}
                  </span>
                  <span className={l.speaker === "anvaya" ? "text-zinc-300" : "text-white"}>
                    {l.text}
                  </span>
                </div>
              ))}
              {lines.length === 0 && <div className="py-1.5 text-zinc-600">Transcript will appear here.</div>}
              <div ref={bottom} />
            </div>
          </div>

          <div className="flex justify-center pb-10">
            <button onClick={hangUp}
              className="inline-flex h-20 items-center gap-3 rounded-full bg-red-600 px-14 text-3xl font-semibold text-white transition-colors hover:bg-red-500 active:bg-red-700 focus-visible:ring-offset-zinc-950">
              <Icon name="phone-off" size={30} strokeWidth={1.75} />
              End call
            </button>
          </div>
        </section>
      )}
    </main>
  );
}

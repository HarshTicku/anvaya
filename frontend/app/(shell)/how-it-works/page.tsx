"use client";
import "@xyflow/react/dist/style.css";
import { AnimatePresence, motion } from "framer-motion";
import Image from "next/image";
import { useEffect, useMemo, useState } from "react";
import {
  Background, BackgroundVariant, ConnectionMode, Controls, Handle, MarkerType, Position, ReactFlow,
  type Edge, type Node, type NodeProps,
} from "@xyflow/react";
import Icon from "@/components/Icon";

type Step = {
  title: string; sub: string; icon: string; tech: string; file: string; detail: string; dark?: boolean;
};
type StepNode = Node<Step & { active?: boolean; picked?: boolean }, "step">;
type LaneNode = Node<{ title: string; w: number; h: number }, "lane">;

const STEPS: Record<string, Step & { x: number; y: number }> = {
  scheduler: { x: 0, y: 30, title: "Scheduler", sub: "Rings at their call times", icon: "spiral_calendar", tech: "FastAPI background loop, every 15 s",
    file: "services/scheduler_loop.py", detail: "Places each day's morning and evening call with no browser open. Unanswered → retry at +15 and +30 minutes; after 3 misses the family is told." },
  phone: { x: 0, y: 200, title: "Patient's phone", sub: "Any phone, no app", icon: "mobile_phone", tech: "A normal voice call",
    file: "—", detail: "The patient only speaks. No smartphone, no typing, no app to learn." },
  browser: { x: 0, y: 370, title: "Browser phone", sub: "Same call, in Chrome", icon: "mobile_phone", tech: "Next.js · Silero VAD in the browser",
    file: "frontend/app/call/[id]", detail: "A backup channel for demos: the browser listens, detects speech and sends each answer as a WAV file." },
  twilio: { x: 270, y: 200, title: "Twilio", sub: "Real call, audio both ways", icon: "telephone_receiver", tech: "Media Streams · 8 kHz μ-law over WebSocket",
    file: "routers/twilio_stream.py", detail: "Dials the patient and streams the call's audio to Anvaya and back, live." },
  listener: { x: 530, y: 200, title: "Listener", sub: "Knows when they've finished", icon: "speaking_head", tech: "Silero VAD · barge-in · pause handling",
    file: "services/listener.py", detail: "Tells speech from fans and coughs, waits 1.5 s of quiet before answering, stops talking if the patient interrupts, and joins a sentence back together if they paused mid-thought." },
  stt: { x: 790, y: 200, title: "Speech → text", sub: "Indian languages", icon: "speaking_head", tech: "Sarvam saaras · OpenAI and Gemini as fallback",
    file: "providers/speech.py", detail: "Turns the answer into text, given the patient's own medicine names as hints so “Metformin” isn't misheard." },
  rules: { x: 530, y: 390, title: "Safety rules", sub: "Never depends on AI", icon: "shield", tech: "Fixed keyword + number rules",
    file: "engine/keywords.py", detail: "Chest pain, breathlessness, fainting, confusion, blood in cough, or a sugar/BP reading outside limits → the call ends with a safety line and the family is alerted." },
  nlu: { x: 790, y: 390, title: "Understanding", sub: "Answer → strict JSON", icon: "brain", tech: "OpenAI → Gemini → offline keyword classifier",
    file: "engine/nlu.py", detail: "Reads one answer into {intent, status, reason, symptoms, value, confidence}. Unsure (< 0.6) means ask again, then “unclear” — never a guess." },
  engine: { x: 1050, y: 295, title: "Call engine", sub: "Picks every question", icon: "pill", tech: "Deterministic script (state machine)", dark: true,
    file: "engine/call_engine.py", detail: "The heart of Anvaya: greeting → each medicine → why missed → since when → sleep → appetite → pill count. Every line is pre-written, so Anvaya can never diagnose or change a dose." },
  tts: { x: 1050, y: 60, title: "Anvaya's voice", sub: "Warm, Indian voices", icon: "speaking_head", tech: "Sarvam bulbul · cached per line",
    file: "providers/speech.py", detail: "Speaks the engine's line in the patient's language. Common lines are made in advance so there's no wait." },
  db: { x: 1310, y: 295, title: "Health diary", sub: "Doses · symptoms · alerts", icon: "spiral_calendar", tech: "Postgres",
    file: "models.py", detail: "Every dose, missed-dose reason, symptom (with the patient's own words) and alert is saved here." },
  notify: { x: 1570, y: 110, title: "Family alerts", sub: "WhatsApp + urgent call", icon: "bell", tech: "Twilio WhatsApp & voice",
    file: "services/notify.py", detail: "Every alert goes to the family on WhatsApp. A red flag also rings their phone with Anvaya's urgent message." },
  dash: { x: 1570, y: 295, title: "Family dashboard", sub: "Today, trends, patterns", icon: "man", tech: "Next.js · refreshes every 5 s",
    file: "frontend/app/(shell)/dashboard", detail: "Today's doses, the body map, stock forecast, patterns to watch and the alerts inbox." },
  report: { x: 1570, y: 480, title: "Doctor report", sub: "One printable page", icon: "stethoscope", tech: "30-day summary",
    file: "services/report.py", detail: "Adherence per medicine, reasons for misses, symptom trends, red flags and the patient's concerns in translation." },
};

const LANES: { id: string; title: string; x: number; y: number; w: number; h: number }[] = [
  { id: "lane-patient", title: "Patient", x: -25, y: -40, w: 250, h: 550 },
  { id: "lane-anvaya", title: "Anvaya", x: 245, y: -40, w: 1290, h: 550 },
  { id: "lane-family", title: "Family & doctor", x: 1545, y: -40, w: 250, h: 640 },
];

const LINKS: [string, string, string, string, string?][] = [
  ["scheduler", "twilio", "r", "t", "dials"],
  ["phone", "twilio", "r", "l", "call audio"],
  ["twilio", "listener", "r", "l"],
  ["listener", "stt", "r", "l", "answer"],
  ["browser", "stt", "r", "b", "WAV"],
  ["stt", "rules", "b", "t"],
  ["stt", "nlu", "b", "t", "text"],
  ["rules", "engine", "r", "b"],
  ["nlu", "engine", "r", "l", "JSON"],
  ["engine", "tts", "t", "b", "next line"],
  ["tts", "twilio", "l", "t", "voice"],
  ["engine", "db", "r", "l", "save"],
  ["db", "notify", "r", "l"],
  ["db", "dash", "r", "l"],
  ["db", "report", "r", "l"],
];

// One answer travelling through the system ("Nahi li, chakkar aata hai").
const PATH = ["phone", "twilio", "listener", "stt", "rules", "nlu", "engine", "db", "notify", "tts", "phone"];
const PATH_TEXT: Record<string, string> = {
  phone: "Kamla says: “Nahi li… chakkar aata hai isse.”",
  twilio: "Her voice streams over the phone line.",
  listener: "1.5 s of quiet — she's finished.",
  stt: "Sarvam writes it down: nahi li chakkar aata hai isse",
  rules: "Red-flag check: dizziness alone isn't an emergency.",
  nlu: "{ status: missed, reason: side_effect, symptoms: [dizziness] }",
  engine: "Amlodipine → missed. Next question: “Kab se?”",
  db: "Dose, reason and her words are saved.",
  notify: "Rohan gets a WhatsApp: Amlodipine missed — dizziness.",
};

function StepCard({ data }: NodeProps<StepNode>) {
  const s = data;
  return (
    <motion.div animate={{ scale: s.active ? 1.06 : 1 }} transition={{ type: "spring", stiffness: 400, damping: 24 }}
      className={`relative w-[200px] cursor-pointer rounded-[22px] border px-3.5 py-3 shadow-soft transition-colors ${
        s.dark ? "border-ink bg-ink text-white" : "border-white bg-white"} ${s.active ? "shadow-glow ring-2 ring-brand" : s.picked ? "ring-2 ring-ink/20" : ""}`}>
      {(["l", "r", "t", "b"] as const).map((h) => (
        <Handle key={h} id={h} type="source" isConnectable={false}
          position={{ l: Position.Left, r: Position.Right, t: Position.Top, b: Position.Bottom }[h]}
          className="!h-2 !w-2 !border-0 !bg-zinc-300" />
      ))}
      <div className="flex items-center gap-3">
        <span className={`grid h-11 w-11 shrink-0 place-items-center rounded-2xl ${s.dark ? "bg-white/10" : "bg-brand-50"}`}>
          <Image src={`/3d/${s.icon}.png`} alt="" width={30} height={30} />
        </span>
        <div className="min-w-0">
          <div className="truncate text-[14px] font-bold">{s.title}</div>
          <div className={`truncate text-[11.5px] ${s.dark ? "text-white/60" : "text-zinc-500"}`}>{s.sub}</div>
        </div>
      </div>
    </motion.div>
  );
}

function Lane({ data }: NodeProps<LaneNode>) {
  return (
    <div style={{ width: data.w, height: data.h }} className="rounded-[28px] border-2 border-dashed border-zinc-200 bg-white/40">
      <div className="px-5 pt-3 text-[13px] font-bold uppercase tracking-label text-zinc-400">{data.title}</div>
    </div>
  );
}

const nodeTypes = { step: StepCard, lane: Lane };

export default function HowItWorks() {
  const [picked, setPicked] = useState("engine");
  const [playing, setPlaying] = useState(-1);

  useEffect(() => {
    if (playing < 0) return;
    if (playing >= PATH.length) { const t = setTimeout(() => setPlaying(-1), 1200); return () => clearTimeout(t); }
    const t = setTimeout(() => setPlaying((i) => i + 1), 1100);
    return () => clearTimeout(t);
  }, [playing]);

  const activeId = playing >= 0 && playing < PATH.length ? PATH[playing] : null;
  const trail = useMemo(() => {
    const s = new Set<string>();
    for (let i = 1; i <= Math.min(playing, PATH.length - 1); i++) s.add(`${PATH[i - 1]}>${PATH[i]}`);
    return s;
  }, [playing]);

  const nodes: (StepNode | LaneNode)[] = useMemo(() => [
    ...LANES.map((l): LaneNode => ({ id: l.id, type: "lane", position: { x: l.x, y: l.y }, data: { title: l.title, w: l.w, h: l.h },
      draggable: false, selectable: false, zIndex: -1 })),
    ...Object.entries(STEPS).map(([id, s]): StepNode => ({ id, type: "step", position: { x: s.x, y: s.y },
      data: { ...s, active: activeId === id, picked: picked === id } })),
  ], [activeId, picked]);

  const edges: Edge[] = useMemo(() => LINKS.map(([a, b, sh, th, label]) => {
    const lit = trail.has(`${a}>${b}`) || trail.has(`${b}>${a}`);
    return {
      id: `${a}-${b}`, source: a, target: b, sourceHandle: sh, targetHandle: th, type: "smoothstep", label,
      animated: lit || playing < 0,
      style: { stroke: lit ? "#76bd34" : "#c9cfc6", strokeWidth: lit ? 3 : 1.75 },
      labelStyle: { fontSize: 10.5, fontWeight: 600, fill: "#6b746c" },
      labelBgStyle: { fill: "#f6f7f4" }, labelBgPadding: [6, 3] as [number, number], labelBgBorderRadius: 8,
      markerEnd: { type: MarkerType.ArrowClosed, color: lit ? "#76bd34" : "#c9cfc6", width: 16, height: 16 },
    };
  }), [trail, playing]);

  const s = STEPS[activeId ?? picked];

  return (
    <div className="flex h-full min-h-screen flex-col px-5 py-6 lg:px-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[12px] font-semibold uppercase tracking-label text-zinc-400">How it works</div>
          <h1 className="text-[26px] font-extrabold tracking-tight">From “haan le li” to the family&apos;s phone</h1>
          <p className="mt-1 max-w-2xl text-[13.5px] text-zinc-500">The engine decides every question; AI only reads the answers. Tap any box to see what it does, or play one answer through the system.</p>
        </div>
        <button onClick={() => setPlaying(0)} disabled={playing >= 0} className="btn-primary h-11 px-5 text-[14px]">
          <span className="grid h-5 w-5 place-items-center rounded-full bg-brand text-ink">▶</span>
          {playing >= 0 ? "Playing…" : "Play a turn"}
        </button>
      </header>

      <div className="mt-5 space-y-5">
        <div className="card relative h-[560px] overflow-hidden !bg-[#f6f7f4]">
          <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} connectionMode={ConnectionMode.Loose}
            onNodeClick={(_, n) => { if (n.type === "step") setPicked(n.id); }}
            fitView fitViewOptions={{ padding: 0.04 }} minZoom={0.3} maxZoom={1.6}
            nodesConnectable={false} proOptions={{ hideAttribution: true }}>
            <Background variant={BackgroundVariant.Dots} gap={22} size={1.4} color="#d5dad2" />
            <Controls showInteractive={false} position="bottom-left" />
          </ReactFlow>
          <AnimatePresence>
            {activeId && PATH_TEXT[activeId] && (
              <motion.div key={activeId} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }}
                className="pointer-events-none absolute bottom-4 left-1/2 max-w-[90%] -translate-x-1/2 rounded-2xl bg-ink px-4 py-2.5 text-[13px] font-semibold text-white shadow-lift">
                <span className="mr-2 text-brand">{playing + 1}/{PATH.length - 1}</span>{PATH_TEXT[activeId]}
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        <AnimatePresence mode="wait">
          <motion.aside key={activeId ?? picked} initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -8 }} transition={{ duration: 0.22 }}
            className={`grid items-start gap-6 rounded-3xl p-6 shadow-soft md:grid-cols-[auto_minmax(0,1.4fr)_minmax(0,1fr)] ${s.dark ? "bg-ink text-white" : "bg-white"}`}>
            <span className={`grid h-16 w-16 place-items-center rounded-2xl ${s.dark ? "bg-white/10" : "bg-brand-50"}`}>
              <Image src={`/3d/${s.icon}.png`} alt="" width={42} height={42} className="animate-float" />
            </span>
            <div>
              <h2 className="text-[22px] font-extrabold tracking-tight">{s.title}</h2>
              <p className={`text-[13px] ${s.dark ? "text-white/60" : "text-zinc-500"}`}>{s.sub}</p>
              <p className={`mt-3 text-[14px] leading-relaxed ${s.dark ? "text-white/85" : "text-zinc-700"}`}>{s.detail}</p>
            </div>
            <div>
              <dl className="space-y-3 text-[12.5px]">
                <div>
                  <dt className={`label ${s.dark ? "!text-white/45" : ""}`}>Built with</dt>
                  <dd className="mt-0.5 font-semibold">{s.tech}</dd>
                </div>
                <div>
                  <dt className={`label ${s.dark ? "!text-white/45" : ""}`}>In the code</dt>
                  <dd className={`mt-1 inline-block rounded-lg px-2 py-1 font-mono text-[11.5px] ${s.dark ? "bg-white/10" : "bg-zinc-100"}`}>{s.file}</dd>
                </div>
              </dl>
              <div className={`mt-4 flex items-start gap-2 rounded-2xl p-3 text-[12px] ${s.dark ? "bg-white/10 text-white/80" : "bg-brand-50 text-ink-700"}`}>
                <Icon name="check" size={14} className="mt-0.5 shrink-0" />
                Anvaya never diagnoses, changes a dose, or tells a patient a symptom is fine.
              </div>
            </div>
          </motion.aside>
        </AnimatePresence>
      </div>
    </div>
  );
}

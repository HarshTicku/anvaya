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
import { useTheme } from "@/lib/theme";

type Step = { title: string; sub: string; icon: string; tech: string; file: string; detail: string; dark?: boolean };
type StepNode = Node<Step & { active?: boolean; picked?: boolean }, "step">;
type BandNode = Node<{ title: string; w: number; h: number }, "band">;

// Three columns, read top to bottom: the patient speaks → Anvaya understands and decides → the family and doctor see it.
const C = [0, 250, 500];
const R = (i: number) => i * 112;

const STEPS: Record<string, Step & { x: number; y: number }> = {
  scheduler: { x: C[0], y: R(0), title: "Scheduler", sub: "Rings at their call times", icon: "spiral_calendar", tech: "Background loop, every 15 s",
    file: "services/scheduler_loop.py", detail: "Places the morning and evening call with no browser open. Unanswered → retry at +15 and +30 minutes; after 3 misses the family is told." },
  phone: { x: C[1], y: R(0), title: "Patient's phone", sub: "Real call · browser backup", icon: "mobile_phone", tech: "Any phone via Twilio, or Chrome",
    file: "frontend/app/call/[id]", detail: "The patient only speaks. No smartphone, no typing, no app. On stage, the browser phone is the backup for the real call." },
  listener: { x: C[1], y: R(1), title: "Phone line & listener", sub: "Knows when they've finished", icon: "telephone_receiver", tech: "Twilio Media Streams · Silero VAD",
    file: "services/listener.py", detail: "Streams the call's audio live, tells speech from fans and coughs, waits 1 s of quiet, stops talking if the patient interrupts, and joins a sentence back together if they paused mid-thought." },
  stt: { x: C[1], y: R(2), title: "Speech → text", sub: "Built for Indian languages", icon: "speaking_head", tech: "Sarvam saaras (OpenAI, Gemini as backup)",
    file: "providers/speech.py", detail: "Writes the answer down, with the patient's own medicine names as hints so “Metformin” isn't misheard." },
  rules: { x: C[0], y: R(3), title: "Safety rules", sub: "Never depends on AI", icon: "shield", tech: "Fixed keyword + number rules",
    file: "engine/keywords.py", detail: "Chest pain, breathlessness, fainting, confusion, blood in cough, or a sugar/BP reading outside limits → a safety line, the call ends, the family is alerted." },
  nlu: { x: C[1], y: R(3), title: "Understanding", sub: "Answer → strict JSON", icon: "brain", tech: "OpenAI → Gemini → offline keywords",
    file: "engine/nlu.py", detail: "Reads one answer into {intent, status, reason, symptoms, value, confidence}. Unsure (< 0.6) means ask again, then “unclear” — never a guess." },
  engine: { x: C[1], y: R(4), title: "Call engine", sub: "Picks every question", icon: "pill", tech: "Deterministic script (state machine)", dark: true,
    file: "engine/call_engine.py", detail: "The heart of Anvaya: greeting → each medicine → why missed → since when → sleep → appetite → pill count. Every line is pre-written, so Anvaya can never diagnose or change a dose." },
  tts: { x: C[2], y: R(2), title: "Anvaya's voice", sub: "Warm Indian voices", icon: "speaking_head", tech: "Sarvam bulbul · cached per line",
    file: "providers/speech.py", detail: "Speaks the engine's next line in the patient's language. Common lines are made in advance, so there's no wait." },
  ask: { x: C[2], y: R(5), title: "Ask Anvaya", sub: "The family asks by voice", icon: "ear", tech: "Same voices · rules or AI → checked changes",
    file: "services/assistant.py", detail: "The family talks to Anvaya too. “How was Maa this week?” gets a spoken summary built only from the diary, ending with “check with the doctor”. “Move the evening call to 9” becomes a before → after card that changes nothing until they say yes, and can be undone." },
  db: { x: C[1], y: R(5), title: "Health diary", sub: "Doses · symptoms · alerts", icon: "spiral_calendar", tech: "Postgres",
    file: "models.py", detail: "Every dose, missed-dose reason, symptom (in the patient's own words) and alert is saved here." },
  notify: { x: C[0], y: R(6) + 20, title: "Family alerts", sub: "WhatsApp + urgent call", icon: "bell", tech: "Twilio WhatsApp & voice",
    file: "services/notify.py", detail: "Every alert reaches the family on WhatsApp. A red flag also rings their phone with Anvaya's urgent message." },
  dash: { x: C[1], y: R(6) + 20, title: "Family dashboard", sub: "Today, trends, patterns", icon: "man", tech: "Next.js · refreshes every 5 s",
    file: "frontend/app/(shell)/dashboard", detail: "Today's doses, the body map, stock forecast, patterns to watch and the alerts inbox. “Hear today” and ⌘K open Ask Anvaya." },
  report: { x: C[2], y: R(6) + 20, title: "Doctor report", sub: "One printable page", icon: "stethoscope", tech: "30-day summary",
    file: "services/report.py", detail: "Adherence per medicine, reasons for misses, symptom trends, red flags and the patient's concerns in translation. On screen, “Hear the month” reads it aloud." },
};

const BANDS: { id: string; title: string; y: number; h: number }[] = [
  { id: "band-patient", title: "Patient", y: R(0) - 34, h: 104 },
  { id: "band-anvaya", title: "Anvaya", y: R(1) - 34, h: R(5) - R(1) + 104 },
  { id: "band-family", title: "Family & doctor", y: R(6) - 14, h: 104 },
];
const BAND_X = -24, BAND_W = C[2] + 200 + 48;

const LINKS: [string, string, string, string, string?][] = [
  ["scheduler", "phone", "r", "l", "rings"],
  ["phone", "listener", "b", "t", "voice"],
  ["listener", "stt", "b", "t"],
  ["stt", "nlu", "b", "t", "text"],
  ["stt", "rules", "l", "t"],
  ["rules", "engine", "b", "l"],
  ["nlu", "engine", "b", "t", "JSON"],
  ["engine", "tts", "r", "b", "next line"],
  ["tts", "phone", "t", "r", "speaks"],
  ["engine", "db", "b", "t", "save"],
  ["db", "notify", "b", "t"],
  ["db", "dash", "b", "t"],
  ["db", "report", "b", "t"],
  ["ask", "db", "l", "r"],
];

// One answer travelling through the system ("Nahi li, chakkar aata hai").
const PATH = ["phone", "listener", "stt", "rules", "nlu", "engine", "db", "notify", "tts", "phone"];
const PATH_TEXT: Record<string, string> = {
  phone: "Kamla says: “Nahi li… chakkar aata hai isse.”",
  listener: "Her voice streams in; 1 s of quiet — she's finished.",
  stt: "Sarvam writes it down: nahi li chakkar aata hai isse",
  rules: "Red-flag check: dizziness alone isn't an emergency.",
  nlu: "{ status: missed, reason: side_effect, symptoms: [dizziness] }",
  engine: "Amlodipine → missed. Next question: “Kab se?”",
  db: "Dose, reason and her words are saved.",
  notify: "Rohan gets a WhatsApp: Amlodipine missed — dizziness.",
  tts: "Anvaya asks, in Hindi: “Achha, chakkar aata hai. Kab se?”",
};

function StepCard({ data: s }: NodeProps<StepNode>) {
  return (
    <motion.div animate={{ scale: s.active ? 1.07 : 1 }} transition={{ type: "spring", stiffness: 400, damping: 24 }}
      className={`relative w-[200px] cursor-pointer rounded-[20px] border px-3 py-2.5 shadow-soft transition-colors ${
        s.dark ? "border-ink bg-ink text-white" : "border-white bg-white"} ${s.active ? "shadow-glow ring-2 ring-brand" : s.picked ? "ring-2 ring-ink/25" : ""}`}>
      {(["l", "r", "t", "b"] as const).map((h) => (
        <Handle key={h} id={h} type="source" isConnectable={false}
          position={{ l: Position.Left, r: Position.Right, t: Position.Top, b: Position.Bottom }[h]}
          className="!h-1.5 !w-1.5 !border-0 !bg-zinc-300" />
      ))}
      <div className="flex items-center gap-2.5">
        <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl ${s.dark ? "bg-white/10" : "bg-brand-50"}`}>
          <Image src={`/3d/${s.icon}.png`} alt="" width={26} height={26} />
        </span>
        <div className="min-w-0">
          <div className="truncate text-[13.5px] font-bold">{s.title}</div>
          <div className={`truncate text-[11px] ${s.dark ? "text-white/60" : "text-zinc-500"}`}>{s.sub}</div>
        </div>
      </div>
    </motion.div>
  );
}

function Band({ data }: NodeProps<BandNode>) {
  return (
    <div style={{ width: data.w, height: data.h }} className="rounded-[24px] border-2 border-dashed border-zinc-200 bg-white/40">
      <div className="px-4 pt-2 text-[10.5px] font-bold uppercase tracking-label text-zinc-400">{data.title}</div>
    </div>
  );
}

const nodeTypes = { step: StepCard, band: Band };

/** The interactive system diagram (React Flow): tap a box for details, or play one answer through it. */
// Edge and label colours per theme (React Flow builds arrow markers from these, so they must be plain hex).
const FLOW = {
  light: { edge: "#c4cbc0", label: "#6b746c", labelBg: "#f6f7f4", dots: "#d5dad2" },
  dark: { edge: "#3a473d", label: "#9aa69b", labelBg: "#0a0f0b", dots: "#1f2922" },
};

export default function Diagram() {
  const { theme } = useTheme();
  const c = FLOW[theme];
  const [picked, setPicked] = useState("engine");
  const [playing, setPlaying] = useState(-1);

  useEffect(() => {
    if (playing < 0) return;
    if (playing >= PATH.length) { const t = setTimeout(() => setPlaying(-1), 1200); return () => clearTimeout(t); }
    const t = setTimeout(() => setPlaying((i) => i + 1), 1300);
    return () => clearTimeout(t);
  }, [playing]);

  const activeId = playing >= 0 && playing < PATH.length ? PATH[playing] : null;
  const trail = useMemo(() => {
    const s = new Set<string>();
    for (let i = 1; i <= Math.min(playing, PATH.length - 1); i++) s.add(`${PATH[i - 1]}>${PATH[i]}`);
    return s;
  }, [playing]);

  const nodes: (StepNode | BandNode)[] = useMemo(() => [
    ...BANDS.map((b): BandNode => ({ id: b.id, type: "band", position: { x: BAND_X, y: b.y }, data: { title: b.title, w: BAND_W, h: b.h },
      draggable: false, selectable: false, zIndex: -1 })),
    ...Object.entries(STEPS).map(([id, s]): StepNode => ({ id, type: "step", position: { x: s.x, y: s.y },
      data: { ...s, active: activeId === id, picked: picked === id } })),
  ], [activeId, picked]);

  const edges: Edge[] = useMemo(() => LINKS.map(([a, b, sh, th, label]) => {
    const lit = trail.has(`${a}>${b}`) || trail.has(`${b}>${a}`);
    return {
      id: `${a}-${b}`, source: a, target: b, sourceHandle: sh, targetHandle: th, type: "smoothstep", label,
      animated: lit || playing < 0,
      style: { stroke: lit ? "#76bd34" : c.edge, strokeWidth: lit ? 3 : 1.6 },
      labelStyle: { fontSize: 10.5, fontWeight: 600, fill: c.label },
      labelBgStyle: { fill: c.labelBg }, labelBgPadding: [5, 2] as [number, number], labelBgBorderRadius: 8,
      markerEnd: { type: MarkerType.ArrowClosed, color: lit ? "#76bd34" : c.edge, width: 14, height: 14 },
    };
  }), [trail, playing, c]);

  const s = STEPS[activeId ?? picked];

  return (
    <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="card relative h-[640px] min-h-0 overflow-hidden !bg-paper lg:h-auto">
          <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} connectionMode={ConnectionMode.Loose} forceColorMode={theme}
            onNodeClick={(_, n) => { if (n.type === "step") setPicked(n.id); }}
            fitView fitViewOptions={{ padding: 0.06 }} minZoom={0.3} maxZoom={1.4}
            nodesConnectable={false} proOptions={{ hideAttribution: true }}>
            <Background variant={BackgroundVariant.Dots} gap={22} size={1.4} color={c.dots} />
            <Controls showInteractive={false} position="bottom-left" />
          </ReactFlow>
          <button onClick={() => setPlaying(0)} disabled={playing >= 0} className="btn-primary absolute right-4 top-4 z-10 h-10 px-5 text-[14px]">
            <span className="grid h-5 w-5 place-items-center rounded-full bg-brand text-[10px] text-ink">▶</span>
            {playing >= 0 ? "Playing…" : "Play a turn"}
          </button>
          <AnimatePresence>
            {activeId && PATH_TEXT[activeId] && (
              <motion.div key={`${playing}`} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }}
                className="pointer-events-none absolute bottom-4 left-1/2 w-max max-w-[92%] -translate-x-1/2 rounded-2xl bg-ink px-4 py-2.5 text-[13px] font-semibold text-white shadow-lift">
                <span className="mr-2 text-brand">{playing + 1}/{PATH.length}</span>{PATH_TEXT[activeId]}
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        <AnimatePresence mode="wait">
          <motion.aside key={activeId ?? picked} initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -8 }} transition={{ duration: 0.22 }}
            className={`scroll-thin flex min-h-0 flex-col overflow-y-auto rounded-3xl p-6 shadow-soft ${s.dark ? "bg-ink text-white" : "bg-white"}`}>
            <span className={`grid h-16 w-16 shrink-0 place-items-center rounded-2xl ${s.dark ? "bg-white/10" : "bg-brand-50"}`}>
              <Image src={`/3d/${s.icon}.png`} alt="" width={42} height={42} className="animate-float" />
            </span>
            <h2 className="mt-4 text-[22px] font-extrabold tracking-tight">{s.title}</h2>
            <p className={`text-[13px] ${s.dark ? "text-white/60" : "text-zinc-500"}`}>{s.sub}</p>
            <p className={`mt-4 text-[14px] leading-relaxed ${s.dark ? "text-white/85" : "text-zinc-700"}`}>{s.detail}</p>
            <dl className="mt-5 space-y-3 text-[12.5px]">
              <div>
                <dt className={`label ${s.dark ? "!text-white/45" : ""}`}>Built with</dt>
                <dd className="mt-0.5 font-semibold">{s.tech}</dd>
              </div>
              <div>
                <dt className={`label ${s.dark ? "!text-white/45" : ""}`}>In the code</dt>
                <dd className={`mt-1 inline-block rounded-lg px-2 py-1 font-mono text-[11.5px] ${s.dark ? "bg-white/10" : "bg-zinc-100"}`}>{s.file}</dd>
              </div>
            </dl>
            <div className="min-h-4 flex-1" />
            <div className={`mt-4 flex items-start gap-2 rounded-2xl p-3 text-[12px] ${s.dark ? "bg-white/10 text-white/80" : "bg-brand-50 text-ink-700"}`}>
              <Icon name="check" size={14} className="mt-0.5 shrink-0" />
              Anvaya never diagnoses, changes a dose, or tells a patient a symptom is fine.
            </div>
          </motion.aside>
        </AnimatePresence>
    </div>
  );
}

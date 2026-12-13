"use client";
// Anvaya's voice, drawn with its own mark. The four petals (patient, family, doctor, Anvaya) are the "mouth":
// they breathe when idle, take turns moving out while speaking, open with your voice while listening and
// spin like a loader while thinking. A ring of thin sound bars around them carries the voice level.
import { motion } from "framer-motion";
import { useId, type CSSProperties } from "react";
import type { OrbState } from "./Orb";

const BARS = 64;
// Fixed, uneven bar lengths so the ring looks organic rather than mechanical.
// Rounded so the server and the browser render identical styles (Math.sin can differ in the last digit).
const r2 = (x: number) => Math.round(x * 100) / 100;
const SHAPE = Array.from({ length: BARS }, (_, i) => r2(0.35 + 0.65 * Math.abs(Math.sin(i * 1.7) * Math.cos(i * 0.55))));
const PETALS = [
  { key: "top", x: 12, y: 2, w: 8, h: 12, dx: 0, dy: -1, pair: 0 },
  { key: "right", x: 18, y: 12, w: 12, h: 8, dx: 1, dy: 0, pair: 1 },
  { key: "bottom", x: 12, y: 18, w: 8, h: 12, dx: 0, dy: 1, pair: 0 },
  { key: "left", x: 2, y: 12, w: 12, h: 8, dx: -1, dy: 0, pair: 1 },
];

/** How far each petal moves out from the centre (in mark units), per state. */
function petalMotion(state: OrbState, live: number, pair: number): { out: number | number[]; transition: object } {
  switch (state) {
    case "speaking": // the two pairs move out and back out of step, like syllables
      return { out: [0, 2.6, 0.6, 2, 0], transition: { duration: 0.85, repeat: Infinity, ease: "easeInOut", delay: pair * 0.22 } };
    case "listening": // opens with the microphone level
      return { out: 0.4 + live * 3.4, transition: { duration: 0.09, ease: "linear" } };
    case "thinking":
      return { out: 1.4, transition: { duration: 0.3 } };
    default: // idle: a slow breath
      return { out: [0, 0.9, 0], transition: { duration: 4.2, repeat: Infinity, ease: "easeInOut" } };
  }
}

export default function PetalVoice({ state, level = 0, size = 150, className = "" }: {
  state: OrbState; level?: number; size?: number; className?: string;
}) {
  const live = state === "listening" ? Math.min(1, level * 1.8) : 0;
  const inner = size * 0.34;     // where the bars start
  const barMax = size * 0.14;    // longest bar
  const mark = size * 0.56;      // petal mark width (the petals fill ~65% of it)
  // unique per instance: a shared id resolves to the first copy, and if that copy sits in a hidden
  // (display:none) subtree, e.g. the desktop rail on a phone, the petals paint with nothing
  const fillId = `petal-fill-${useId().replace(/:/g, "")}`;

  return (
    <div className={`relative grid shrink-0 place-items-center ${className}`} style={{ width: size, height: size }}>
      {/* soft glow behind the petals: brighter while active, follows the voice while listening */}
      <div aria-hidden className="absolute rounded-full bg-brand/40 blur-2xl transition-all duration-500"
        style={{ width: mark * 1.2, height: mark * 1.2, opacity: state === "idle" ? 0.35 : 0.75, transform: `scale(${1 + live * 0.5})` }} />

      {/* ring of sound bars; while thinking it turns into a rotating comet */}
      <div aria-hidden className={`absolute inset-0 ${state === "thinking" ? "orb-swirl" : ""}`} style={{ "--spin": "1.4s" } as CSSProperties}>
        {SHAPE.map((k, i) => {
          const scale = state === "listening" ? 0.14 + live * 0.86 : state === "thinking" ? 0.4 : state === "idle" ? 0.14 : undefined;
          const opacity = state === "thinking" ? 0.08 + (i / BARS) * 0.9 : state === "idle" ? 0.3 : 0.55 + k * 0.45;
          return (
            <div key={i} className="absolute inset-0" style={{ transform: `rotate(${(i * 360) / BARS}deg)` }}>
              <span className="absolute left-1/2 block w-[2.5px] -translate-x-1/2"
                style={{ top: r2(size / 2 - inner - barMax), height: r2(barMax * k), marginTop: r2(barMax * (1 - k)), opacity: r2(opacity), transformOrigin: "50% 100%",
                  transition: "opacity 0.4s" }}>
                <span className={`absolute inset-0 rounded-full bg-brand ${state === "speaking" ? "animate-eq" : ""}`}
                  style={{ transformOrigin: "50% 100%", transform: scale !== undefined ? `scaleY(${scale})` : undefined,
                    transition: state === "listening" ? "transform 90ms linear" : "transform 0.4s ease",
                    animationDelay: `${-((i * 97) % 900)}ms` }} />
              </span>
            </div>
          );
        })}
      </div>

      {/* the petals */}
      <motion.div className="relative" style={{ width: mark, height: mark }}
        animate={state === "thinking" ? { rotate: [0, 90] } : { rotate: 0 }}
        transition={state === "thinking" ? { duration: 0.7, repeat: Infinity, ease: [0.65, 0, 0.35, 1], repeatDelay: 0.15 } : { duration: 0.4 }}>
        <svg viewBox="-6 -6 44 44" className="h-full w-full overflow-visible drop-shadow-[0_0_14px_rgba(143,209,79,0.55)]" aria-hidden>
          <defs>
            <linearGradient id={fillId} x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="#ecfccb" />
              <stop offset="0.45" stopColor="#b4e26f" />
              <stop offset="1" stopColor="#76bd34" />
            </linearGradient>
          </defs>
          {PETALS.map((p) => {
            const { out, transition } = petalMotion(state, live, p.pair);
            const along = (d: number) => (Array.isArray(out) ? out.map((v) => v * d) : out * d);
            return (
              <motion.rect key={p.key} x={p.x} y={p.y} width={p.w} height={p.h} rx={4} fill={`url(#${fillId})`}
                animate={{ translateX: along(p.dx), translateY: along(p.dy) }} transition={transition} />
            );
          })}
          <circle cx="16" cy="16" r={state === "listening" ? 1.6 + live * 1.6 : 1.6} fill="#1f2a22" opacity={0.35} />
        </svg>
      </motion.div>
    </div>
  );
}

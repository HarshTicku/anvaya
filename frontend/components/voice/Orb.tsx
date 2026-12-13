"use client";
// Anvaya's voice, drawn as a living lime orb. It breathes when idle, swells with the mic level while
// listening, swirls while thinking and pulses while speaking. Shared by the family assistant and the call screen.
import type { CSSProperties, ReactNode } from "react";

export type OrbState = "idle" | "listening" | "thinking" | "speaking";

export default function Orb({ state, level = 0, size = 180, children, className = "" }: {
  state: OrbState; level?: number; size?: number; children?: ReactNode; className?: string;
}) {
  const live = state === "listening" ? Math.min(1, level) : 0;
  const spin = state === "thinking" ? "2.4s" : state === "speaking" ? "6s" : "11s";
  return (
    <div className={`relative grid shrink-0 place-items-center ${className}`} style={{ width: size, height: size }}>
      {/* aura */}
      <div aria-hidden className="pointer-events-none absolute rounded-full blur-2xl transition-opacity duration-700"
        style={{ inset: -size * 0.28, background: "radial-gradient(circle, rgba(143,209,79,0.55), rgba(16,185,129,0.15) 45%, transparent 68%)",
          opacity: state === "idle" ? 0.45 : 0.95, transform: `scale(${1 + live * 0.35})`, transition: "transform 90ms linear, opacity 0.7s" }} />
      {/* ripples */}
      {(state === "speaking" || state === "listening") && [0, 0.9].map((d) => (
        <span key={d} aria-hidden className="absolute inset-0 animate-ping2 rounded-full border-2 border-brand/50" style={{ animationDelay: `${d}s` }} />
      ))}
      {/* core */}
      <div className={`orb-core relative overflow-hidden rounded-full ${state === "speaking" ? "orb-talk" : state === "idle" ? "orb-breathe" : ""}`}
        style={{ width: size, height: size, transform: state === "listening" ? `scale(${1 + live * 0.14})` : undefined,
          transition: "transform 90ms linear", "--spin": spin } as CSSProperties}>
        <div className="absolute inset-0" style={{ background: "radial-gradient(circle at 32% 28%, #ecfccb 0%, #b4e26f 26%, #76bd34 58%, #2f5e17 100%)" }} />
        <div className="orb-swirl absolute inset-[-30%] mix-blend-overlay blur-xl"
          style={{ background: "conic-gradient(from 0deg, transparent 0deg, rgba(255,255,255,0.85) 50deg, transparent 120deg, rgba(31,42,34,0.55) 200deg, transparent 260deg, rgba(255,255,255,0.5) 320deg, transparent 360deg)" }} />
        <div className="orb-swirl-rev absolute inset-[-25%] blur-2xl"
          style={{ background: "radial-gradient(circle at 72% 66%, rgba(16,185,129,0.75), transparent 42%), radial-gradient(circle at 25% 75%, rgba(250,204,21,0.35), transparent 40%)" }} />
        <div className="absolute left-[15%] top-[9%] h-[30%] w-[44%] rotate-[-18deg] rounded-full bg-white/55 blur-xl" />
        <div className="absolute inset-0 rounded-full shadow-[inset_0_-18px_40px_rgba(20,40,10,0.45),inset_0_6px_18px_rgba(255,255,255,0.35)]" />
        {children && <div className="absolute inset-0 grid place-items-center text-white">{children}</div>}
      </div>
    </div>
  );
}

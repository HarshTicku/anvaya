"use client";
// Small motion building blocks for the Home page. Patterns borrowed from Magic UI / Aceternity
// (number ticker, word rotate, spotlight card, marquee), written on framer-motion so we add no dependency.
import { AnimatePresence, animate, motion, useInView, useReducedMotion } from "framer-motion";
import { useEffect, useRef, useState, type CSSProperties, type MouseEvent, type ReactNode } from "react";

/** Animated 3D Fluent emoji (MIT, Microsoft). Falls back to the static PNG when motion is reduced. */
export function Emoji({ name, size = 48, className = "", eager = false }: { name: string; size?: number; className?: string; eager?: boolean }) {
  return (
    <picture className="contents">
      <source srcSet={`/3d/${name}.png`} media="(prefers-reduced-motion: reduce)" />
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={`/3d/anim/${name}.webp`} alt="" width={size} height={size} draggable={false}
        loading={eager ? "eager" : "lazy"} decoding="async" className={`select-none ${className}`} />
    </picture>
  );
}

/** Counts up from 0 when it scrolls into view. */
export function Ticker({ to, duration = 1.6, className = "" }: { to: number; duration?: number; className?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const seen = useInView(ref, { once: true, margin: "-40px" });
  const reduce = useReducedMotion();
  useEffect(() => {
    if (!seen || !ref.current) return;
    if (reduce) { ref.current.textContent = String(to); return; }
    const c = animate(0, to, { duration, ease: [0.16, 1, 0.3, 1], onUpdate: (v) => { if (ref.current) ref.current.textContent = String(Math.round(v)); } });
    return () => c.stop();
  }, [seen, to, duration, reduce]);
  return <span ref={ref} className={`tabular-nums ${className}`}>0</span>;
}

/** Cycles through words with a vertical slide; the box resizes smoothly to each word. */
export function RotatingWord({ words, every = 2200, className = "" }: { words: string[]; every?: number; className?: string }) {
  const [i, setI] = useState(0);
  useEffect(() => { const t = setInterval(() => setI((x) => (x + 1) % words.length), every); return () => clearInterval(t); }, [words.length, every]);
  return (
    <motion.span layout transition={{ type: "spring", stiffness: 300, damping: 30 }}
      className={`relative inline-flex overflow-hidden whitespace-nowrap align-bottom ${className}`}>
      <AnimatePresence mode="popLayout" initial={false}>
        <motion.span key={words[i]} initial={{ y: "90%", opacity: 0, filter: "blur(6px)" }} animate={{ y: 0, opacity: 1, filter: "blur(0px)" }}
          exit={{ y: "-90%", opacity: 0, filter: "blur(6px)" }} transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }} className="inline-block">
          {words[i]}
        </motion.span>
      </AnimatePresence>
    </motion.span>
  );
}

/** A card whose border and background glow follow the cursor. */
export function SpotCard({ children, className = "", dark = false }: { children: ReactNode; className?: string; dark?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const move = (e: MouseEvent) => {
    const r = ref.current!.getBoundingClientRect();
    ref.current!.style.setProperty("--x", `${e.clientX - r.left}px`);
    ref.current!.style.setProperty("--y", `${e.clientY - r.top}px`);
  };
  const glow = dark ? "rgba(143,209,79,0.22)" : "rgba(143,209,79,0.20)";
  return (
    <div ref={ref} onMouseMove={move} style={{ "--glow": glow } as CSSProperties}
      className={`group relative overflow-hidden rounded-[28px] ${dark ? "bg-ink text-white" : "border border-white bg-white shadow-soft"} ${className}`}>
      <div aria-hidden className="pointer-events-none absolute inset-0 opacity-0 transition-opacity duration-300 group-hover:opacity-100"
        style={{ background: "radial-gradient(380px circle at var(--x) var(--y), var(--glow), transparent 65%)" }} />
      <div className="relative h-full">{children}</div>
    </div>
  );
}

/** An endless horizontal strip. Content is rendered twice so the loop is seamless. Pauses on hover. */
export function Marquee({ children, reverse = false, className = "" }: { children: ReactNode; reverse?: boolean; className?: string }) {
  return (
    <div className={`group flex overflow-hidden ${className}`}>
      <div className={`flex w-max shrink-0 items-center group-hover:[animation-play-state:paused] ${reverse ? "animate-marquee-rev" : "animate-marquee"}`}>
        <div className="flex shrink-0 items-center">{children}</div>
        <div aria-hidden className="flex shrink-0 items-center">{children}</div>
      </div>
    </div>
  );
}

/** Voice bars. `active` makes them dance; otherwise they rest low. */
export function Waveform({ active, bars = 28, className = "", color = "bg-brand" }: { active: boolean; bars?: number; className?: string; color?: string }) {
  return (
    <div className={`flex h-8 items-center justify-center gap-[3px] ${className}`} aria-hidden>
      {Array.from({ length: bars }, (_, i) => (
        <span key={i} className={`h-full w-[3px] origin-center rounded-full transition-colors duration-300 ${color} ${active ? "animate-eq" : ""}`}
          style={{ animationDelay: `${-((i * 137) % 900)}ms`, transform: active ? undefined : "scaleY(0.18)", opacity: active ? 0.5 + ((i * 7) % 5) / 10 : 0.35 }} />
      ))}
    </div>
  );
}

/** Fade-and-rise on scroll, used for section headings and blocks. */
export function Reveal({ children, delay = 0, className = "" }: { children: ReactNode; delay?: number; className?: string }) {
  return (
    <motion.div initial={{ opacity: 0, y: 18 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: "-60px" }}
      transition={{ duration: 0.6, delay, ease: [0.22, 1, 0.36, 1] }} className={className}>
      {children}
    </motion.div>
  );
}

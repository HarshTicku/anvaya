"use client";
import { AnimatePresence, motion } from "framer-motion";
import { useState } from "react";
import Diagram from "@/components/how/Diagram";
import Story from "@/components/how/Story";

const VIEWS = [
  { id: "story", label: "Story", sub: "Watch one answer travel from Kamla ji's phone to her family, then her son ask Anvaya back. Space to pause, arrows to skip." },
  { id: "diagram", label: "Diagram", sub: "The engine decides every question; AI only reads the answers. Tap a box, or play one answer through the system." },
] as const;
type View = (typeof VIEWS)[number]["id"];

export default function HowItWorks() {
  const [view, setView] = useState<View>("story");
  const current = VIEWS.find((v) => v.id === view)!;

  return (
    <div className="flex min-h-screen flex-col gap-4 px-5 py-5 lg:h-screen lg:px-7 short:gap-3 short:py-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[12px] font-semibold uppercase tracking-label text-zinc-400 tiny:hidden">How it works</div>
          <h1 className="text-[24px] font-extrabold tracking-tight tiny:text-[21px]">From “haan le li” to the family&apos;s phone</h1>
          <AnimatePresence mode="wait">
            <motion.p key={view} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -4 }} transition={{ duration: 0.2 }}
              className="mt-0.5 max-w-2xl text-[13px] text-zinc-500">{current.sub}</motion.p>
          </AnimatePresence>
        </div>
        <div role="tablist" aria-label="View" className="flex rounded-full bg-white p-1 shadow-soft">
          {VIEWS.map((v) => (
            <button key={v.id} role="tab" aria-selected={view === v.id} onClick={() => setView(v.id)}
              className={`relative flex h-9 items-center gap-2 rounded-full px-4 text-[13px] font-semibold transition-colors ${view === v.id ? "text-white" : "text-zinc-500 hover:text-ink"}`}>
              {view === v.id && <motion.span layoutId="how-view" className="absolute inset-0 rounded-full bg-ink" transition={{ type: "spring", stiffness: 400, damping: 32 }} />}
              <span className="relative">
                {v.id === "story"
                  ? <svg viewBox="0 0 24 24" width={14} height={14} fill="currentColor" aria-hidden className={view === v.id ? "text-brand" : ""}><path d="M8 5.5v13l11-6.5z" /></svg>
                  : <svg viewBox="0 0 24 24" width={14} height={14} fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" aria-hidden className={view === v.id ? "text-brand" : ""}>
                      <rect x="3" y="3" width="7" height="6" rx="1.5" /><rect x="14" y="15" width="7" height="6" rx="1.5" /><path d="M6.5 9v3.5a2 2 0 0 0 2 2H17.5V15" />
                    </svg>}
              </span>
              <span className="relative">{v.label}</span>
            </button>
          ))}
        </div>
      </header>

      <AnimatePresence mode="wait">
        <motion.div key={view} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.25 }}
          className="flex min-h-0 flex-1 flex-col">
          {view === "story" ? <Story onDiagram={() => setView("diagram")} /> : <Diagram />}
        </motion.div>
      </AnimatePresence>
    </div>
  );
}

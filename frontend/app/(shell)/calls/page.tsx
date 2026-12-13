"use client";
import { AnimatePresence, motion } from "framer-motion";
import Image from "next/image";
import Link from "next/link";
import { useState } from "react";
import { ago } from "@/components/AlertsInbox";
import Icon from "@/components/Icon";
import { fadeUp, PageHeader, Waiting } from "@/components/shell/Shared";
import { retryNow, ring, type CallRow } from "@/lib/api";
import { useApp } from "@/lib/store";

const OUTCOME: Record<string, string> = {
  completed: "Completed", red_flag: "Red flag", later: "Asked to call later", no_response: "No response",
  no_answer: "Not answered", hung_up: "Hung up", concern_recorded: "Patient called in", ringing: "Ringing now…",
  superseded: "Replaced", switched_channel: "Switched channel", expired: "Expired", busy: "Busy", failed: "Failed",
};
const DOT: Record<string, string> = { completed: "bg-brand", red_flag: "bg-red-500", concern_recorded: "bg-amber-400" };
const WHEN: Record<string, string> = { morning: "Morning", evening: "Evening" };

function CallItem({ c }: { c: CallRow }) {
  const [open, setOpen] = useState(false);
  const lines = c.transcript || [];
  return (
    <li className="rounded-2xl transition-colors hover:bg-zinc-50">
      <button onClick={() => lines.length && setOpen((o) => !o)} className="flex w-full items-center gap-3 px-4 py-3 text-left text-[13.5px]">
        <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${DOT[c.outcome || ""] || "bg-zinc-300"}`} />
        <span className="font-semibold">{c.direction === "inbound" ? "Patient called Anvaya" : `${WHEN[c.slot || ""] || "Check-in"} call`}</span>
        <span className={c.outcome === "red_flag" ? "font-semibold text-red-600" : "text-zinc-500"}>{OUTCOME[c.outcome || c.status] || c.outcome || c.status}</span>
        {c.attempt > 1 && <span className="chip bg-zinc-100 px-2 py-0.5 text-[10.5px] text-zinc-500">attempt {c.attempt}</span>}
        <span className="ml-auto text-[12px] tabular-nums text-zinc-400">{c.started_at ? ago(c.started_at) : c.scheduled_at ? ago(c.scheduled_at) : ""}</span>
        {lines.length > 0 && (
          <motion.span animate={{ rotate: open ? 90 : 0 }} className="text-zinc-400"><Icon name="arrow-right" size={14} /></motion.span>
        )}
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
            <div className="space-y-2 px-4 pb-4 pl-10">
              {lines.map((l, i) => (
                <div key={i} className={`max-w-[85%] rounded-2xl px-3.5 py-2 text-[13px] ${l.speaker === "anvaya" ? "rounded-bl-md bg-zinc-100" : "ml-auto rounded-br-md bg-brand-100"}`}>
                  <div className="font-medium">{l.text}</div>
                  {l.text_en && l.text_en !== l.text && <div className="mt-0.5 text-[11.5px] text-zinc-500">{l.text_en}</div>}
                </div>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </li>
  );
}

/** When Anvaya calls, what she asks about, and what happened on each call. */
export default function CallsPage() {
  const { p, calls, edit } = useApp();
  const [rang, setRang] = useState<boolean | "failed">(false);
  const after = (pr: Promise<unknown>) => pr
    .then(() => { setRang(true); setTimeout(() => setRang(false), 8000); })
    .catch(() => { setRang("failed"); setTimeout(() => setRang(false), 6000); });
  if (!p) return <Waiting />;
  const scheduled = calls.filter((c) => c.status === "scheduled");
  const history = calls.filter((c) => c.status !== "scheduled");
  const n = p.next_call;
  const at = n ? new Date(n.at) : null;

  return (
    <motion.div initial="hidden" animate="show" className="space-y-5 px-5 py-6 lg:px-8">
      <PageHeader eyebrow="Calls" title="Calls & schedule" sub="Anvaya calls twice a day at these times. Tap a call to read what was said." />

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <motion.div variants={fadeUp} custom={1} className="card-dark relative overflow-hidden p-6">
          <div aria-hidden className="pointer-events-none absolute -bottom-20 -right-10 h-60 w-60 rounded-full bg-brand/15 blur-3xl" />
          <div className="relative flex items-start justify-between gap-4">
            <div>
              <div className="text-[13px] font-semibold text-white/60">Next call</div>
              <div className="mt-1 text-[40px] font-extrabold leading-none tracking-tight tabular-nums">
                {at ? at.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "—"}
              </div>
              <div className="mt-2 text-[13px] text-white/70">
                {at ? (at.toDateString() === new Date().toDateString() ? "Today" : "Tomorrow") : ""} · {n?.kind === "retry" ? `retry #${n.attempt}` : n?.slot}
                <span className="ml-2 rounded-full bg-white/10 px-2 py-0.5 text-[11px]">{p.call_channel === "phone" ? "📞 Real phone" : "💻 Browser phone"}</span>
              </div>
            </div>
            <Image src="/3d/telephone_receiver.png" alt="" width={72} height={72} className="animate-float drop-shadow-2xl" />
          </div>
          <div className="relative mt-6 flex flex-wrap gap-2">
            <button onClick={() => after(ring(p.id))} className="btn-lime"><Icon name="phone" size={14} />{rang === "failed" ? "Couldn't ring, try again" : rang ? "Ringing…" : "Ring now"}</button>
            <Link href={`/call/${p.id}`} className="inline-flex h-9 items-center rounded-full bg-white/10 px-4 text-[13px] font-semibold transition-colors hover:bg-white/20">Their phone</Link>
            <Link href={`/live/${p.id}`} className="inline-flex h-9 items-center rounded-full bg-white/10 px-4 text-[13px] font-semibold transition-colors hover:bg-white/20">Projector view</Link>
          </div>
          {scheduled.length > 0 && (
            <ul className="relative mt-5 space-y-2">
              {scheduled.map((c) => (
                <li key={c.id} className="flex items-center gap-3 rounded-2xl bg-white/10 px-4 py-2.5 text-[13px]">
                  <Icon name="refresh" size={14} className="text-brand-300" />
                  Retry #{c.attempt} ({c.slot}) at <span className="tabular-nums">{c.scheduled_at ? new Date(c.scheduled_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}</span>
                  <button onClick={() => after(retryNow(c.id))} className="ml-auto rounded-full bg-white px-3 py-1 text-[12px] font-bold text-ink">Retry now</button>
                </li>
              ))}
            </ul>
          )}
        </motion.div>

        <motion.div variants={fadeUp} custom={2} className="card p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-[17px] font-bold tracking-tight">Daily schedule</h2>
            <button onClick={() => edit(p)} className="btn h-8 px-3 text-xs">Edit schedule & medicines</button>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-3">
            {(["morning", "evening"] as const).map((slot) => (
              <div key={slot} className="rounded-2xl bg-zinc-50 p-4">
                <div className="text-[12px] font-semibold text-zinc-500">{WHEN[slot]} call</div>
                <div className="mt-1 text-[26px] font-extrabold tabular-nums">{p.call_times[slot] || "—"}</div>
                <div className="mt-1 text-[11.5px] text-zinc-400">{(() => { const k = p.medicines.filter((m) => m.active && m.times.includes(slot)).length; return `${k} medicine${k === 1 ? "" : "s"} to ask about`; })()}</div>
              </div>
            ))}
          </div>
          <div className="mt-4 text-[12.5px] text-zinc-500">Unanswered → Anvaya tries again after 15 and 30 minutes; after 3 misses the family is told.</div>
        </motion.div>
      </div>

      <motion.div variants={fadeUp} custom={3} className="card p-6">
        <h2 className="text-[17px] font-bold tracking-tight">What Anvaya asks about</h2>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {p.medicines.filter((m) => m.active).map((m) => (
            <motion.div key={m.id} whileHover={{ y: -3 }} className="flex items-center gap-3 rounded-2xl border border-zinc-100 p-4 transition-shadow hover:shadow-soft">
              <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-brand-50"><Image src="/3d/pill.png" alt="" width={32} height={32} /></span>
              <div className="min-w-0">
                <div className="truncate text-[14.5px] font-bold">{m.brand} <span className="font-medium text-zinc-400">{m.dose}</span></div>
                <div className="truncate text-[12px] text-zinc-500">for {m.purpose} · {m.look_en}</div>
                <div className="mt-1 flex flex-wrap gap-1">
                  {m.times.map((t) => <span key={t} className="chip bg-zinc-100 px-2 py-0.5 text-[10.5px] text-zinc-600">{WHEN[t] || t}</span>)}
                  <span className="chip bg-zinc-100 px-2 py-0.5 text-[10.5px] tabular-nums text-zinc-600">{m.stock} left</span>
                </div>
              </div>
            </motion.div>
          ))}
        </div>
      </motion.div>

      <motion.div variants={fadeUp} custom={4} className="card p-4">
        <h2 className="px-2 pb-2 pt-2 text-[17px] font-bold tracking-tight">Call history</h2>
        <ul className="space-y-0.5">
          {history.map((c) => <CallItem key={c.id} c={c} />)}
          {history.length === 0 && <li className="px-4 py-3 text-sm text-zinc-400">No calls yet.</li>}
        </ul>
      </motion.div>
    </motion.div>
  );
}

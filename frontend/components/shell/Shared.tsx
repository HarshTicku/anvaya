"use client";
import { AnimatePresence, motion, type Variants } from "framer-motion";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import Icon from "@/components/Icon";
import { useApp } from "@/lib/store";

export const fadeUp: Variants = {
  hidden: { opacity: 0, y: 14 },
  show: (i: number = 0) => ({ opacity: 1, y: 0, transition: { delay: 0.05 * i, duration: 0.45, ease: [0.22, 1, 0.36, 1] } }),
};

/** Kamla / Lakshmi pills. The choice is shared by every page. */
export function PatientSwitcher({ className = "" }: { className?: string }) {
  const { patients, p, setPid } = useApp();
  return (
    <div className={`flex flex-wrap gap-2 ${className}`}>
      {patients.map((x) => {
        const active = x.id === p?.id;
        return (
          <button key={x.id} onClick={() => setPid(x.id)}
            className={`relative flex items-center gap-2 rounded-full py-1.5 pl-1.5 pr-3.5 text-[13px] font-semibold transition-colors ${active ? "text-ink" : "bg-zinc-100 text-zinc-500 hover:text-ink"}`}>
            {active && <motion.span layoutId="patient-tab" className="absolute inset-0 rounded-full bg-brand-100 ring-1 ring-brand-300" transition={{ type: "spring", stiffness: 420, damping: 34 }} />}
            <span className="relative grid h-7 w-7 place-items-center overflow-hidden rounded-full bg-white">
              <Image src="/3d/old_woman.png" alt="" width={22} height={22} />
            </span>
            <span className="relative">{x.name.split(" ")[0]}</span>
            {x.unacked_alerts > 0 && <span className="relative h-1.5 w-1.5 rounded-full bg-red-500" />}
          </button>
        );
      })}
    </div>
  );
}

/** Title row used by the inner pages: eyebrow, title, patient switcher on the right. */
export function PageHeader({ eyebrow, title, sub, children }: { eyebrow: string; title: string; sub?: string; children?: React.ReactNode }) {
  return (
    <motion.header variants={fadeUp} initial="hidden" animate="show" className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <div className="text-[12px] font-semibold uppercase tracking-label text-zinc-400">{eyebrow}</div>
        <h1 className="text-[26px] font-extrabold tracking-tight">{title}</h1>
        {sub && <p className="mt-0.5 max-w-2xl text-[13.5px] text-zinc-500">{sub}</p>}
      </div>
      <div className="flex flex-wrap items-center gap-3">{children}<PatientSwitcher /></div>
    </motion.header>
  );
}

/** Shown while the first data loads, or when the API can't be reached. */
export function Waiting() {
  const { offline, loaded, patients } = useApp();
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), 4000);
    return () => clearTimeout(t);
  }, []);
  const empty = loaded && !offline && patients.length === 0;
  const text = offline ? "Can't reach the Anvaya API. It may be waking up: retrying every few seconds."
    : empty ? "No patients yet. Seed the demo data on the backend."
    : slow ? "Waking up the server… (free hosting sleeps when idle, this takes up to a minute)"
    : "Loading…";
  return (
    <div className="grid min-h-[70vh] place-items-center p-8 text-center">
      <div>
        <Image src={offline ? "/3d/telephone_receiver.png" : "/3d/sparkles.png"} alt="" width={64} height={64} className="mx-auto animate-float" />
        <p className={`mx-auto mt-4 max-w-md ${slow || offline || empty ? "text-lg text-zinc-700" : "text-sm text-zinc-500"}`}>{text}</p>
      </div>
    </div>
  );
}

/** An unacknowledged red alert follows the family to every page (except Alerts, which lists it). */
export function UrgentToast() {
  const { alerts } = useApp();
  const path = usePathname();
  const urgent = alerts.find((a) => a.priority === "red" && !a.acknowledged_at);
  const show = urgent && !path?.startsWith("/alerts");
  return (
    <AnimatePresence>
      {show && (
        <motion.div role="alert" initial={{ opacity: 0, y: -20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -20 }}
          className="fixed left-1/2 top-4 z-40 w-[min(640px,calc(100vw-2rem))] -translate-x-1/2">
          <div className="flex items-center gap-4 rounded-3xl bg-red-500 px-5 py-3.5 text-white shadow-lift">
            <span className="relative grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-white/20">
              <span className="absolute inset-0 animate-ping2 rounded-2xl bg-white/30" />
              <Icon name="alert" size={18} />
            </span>
            <div className="min-w-0 flex-1">
              <div className="text-[12px] font-extrabold uppercase tracking-label">Urgent · {urgent.patient_name}</div>
              <div className="line-clamp-2 text-[13.5px] text-white/90">{urgent.message}</div>
            </div>
            <Link href="/alerts" className="shrink-0 rounded-full bg-white px-4 py-1.5 text-[13px] font-bold text-red-600">View</Link>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

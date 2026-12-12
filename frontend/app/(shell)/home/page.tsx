"use client";
import { AnimatePresence, motion } from "framer-motion";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useState } from "react";
import Icon from "@/components/Icon";
import { getPatients, LANG_NAME, type Patient } from "@/lib/api";

// The brief's own demo conversation (Hindi), with English below each line.
const CALL: { who: "anvaya" | "patient"; text: string; en: string }[] = [
  { who: "anvaya", text: "Namaste Sharma ji, main Anvaya. Subah ki dawai ka samay ho gaya. Do minute baat karein?", en: "Good morning, it's time for your medicines. Two minutes?" },
  { who: "patient", text: "Haan bolo.", en: "Yes, go on." },
  { who: "anvaya", text: "Metformin, safed gol goli, le li?", en: "Metformin, the round white tablet — taken?" },
  { who: "patient", text: "Haan le li.", en: "Yes, took it." },
  { who: "anvaya", text: "Amlodipine, chhoti safed goli, le li?", en: "Amlodipine, the small white one — taken?" },
  { who: "patient", text: "Nahi li… chakkar aata hai isse.", en: "No… it makes me dizzy." },
  { who: "anvaya", text: "Achha, chakkar aata hai. Main aapke bete ko bata dungi. Kab se?", en: "I see. I'll tell your son. Since when?" },
];

const FEATURES = [
  { icon: "speaking_head", title: "Speaks their language", body: "Hindi, Tamil, Marathi or English — and understands a mix of them, accents and all." },
  { icon: "pill", title: "Asks by name and look", body: "“Metformin, the round white tablet?” One medicine at a time, so the answer is real." },
  { icon: "bell", title: "Family knows the same day", body: "Missed doses, side effects and low stock reach the family on WhatsApp. Red flags call them." },
  { icon: "stethoscope", title: "A report for the doctor", body: "30 days of doses, reasons, symptoms and the patient's own words, on one page." },
  { icon: "shield", title: "Never diagnoses", body: "Every line Anvaya speaks is written in advance. AI only reads answers — it never gives advice." },
  { icon: "telephone_receiver", title: "Any phone works", body: "No app, no typing, no smartphone. A normal call, twice a day, at the time they choose." },
];

const STATS = [
  { n: "315M", l: "Indians with hypertension" },
  { n: "101M", l: "Indians with diabetes" },
  { n: "25–85%", l: "don't take medicines as prescribed" },
];

function CallDemo() {
  const [n, setN] = useState(1);
  useEffect(() => {
    const t = setInterval(() => setN((x) => (x >= CALL.length ? 1 : x + 1)), 2200);
    return () => clearInterval(t);
  }, []);
  return (
    <div className="relative h-[360px] overflow-hidden rounded-[28px] bg-white/[0.06] p-4 ring-1 ring-white/10">
      <div className="mb-3 flex items-center gap-2 text-[12px] font-semibold text-white/60">
        <span className="relative flex h-2 w-2"><span className="absolute inset-0 animate-ping2 rounded-full bg-brand" /><span className="relative h-2 w-2 rounded-full bg-brand" /></span>
        Live call · Kamla Sharma · Hindi
      </div>
      <div className="absolute inset-x-4 bottom-4 top-12 flex flex-col justify-end gap-2.5">
        <AnimatePresence initial={false}>
          {CALL.map((l, idx) => ({ l, idx })).slice(Math.max(0, n - 4), n).map(({ l, idx }) => (
            <motion.div key={idx} layout initial={{ opacity: 0, y: 16, scale: 0.96 }} animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -10 }} transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
              className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 ${l.who === "anvaya" ? "self-start rounded-bl-md bg-white text-ink" : "self-end rounded-br-md bg-brand text-ink"}`}>
              <div className="text-[13.5px] font-semibold leading-snug">{l.text}</div>
              <div className="mt-0.5 text-[11px] leading-snug opacity-60">{l.en}</div>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
      <div aria-hidden className="pointer-events-none absolute inset-x-0 top-10 h-16 bg-gradient-to-b from-ink to-transparent" />
    </div>
  );
}

export default function Home() {
  const [patients, setPatients] = useState<Patient[]>([]);
  useEffect(() => { getPatients().then(setPatients).catch(() => {}); }, []);

  return (
    <div className="space-y-6 px-5 py-6 lg:px-8 lg:py-8">
      {/* hero */}
      <motion.section initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }}
        className="card-dark relative overflow-hidden rounded-[32px] p-7 lg:p-10">
        <div aria-hidden className="pointer-events-none absolute -left-24 -top-24 h-72 w-72 rounded-full bg-brand/20 blur-3xl" />
        <div aria-hidden className="pointer-events-none absolute -bottom-32 right-10 h-80 w-80 rounded-full bg-brand/10 blur-3xl" />
        <div className="relative grid items-center gap-10 lg:grid-cols-[1.1fr_1fr]">
          <div>
            <span className="chip bg-brand/15 text-brand-300">अन्वय · connection</span>
            <h1 className="mt-5 text-[36px] font-extrabold leading-[1.08] tracking-tight lg:text-[52px]">
              A daily phone call that keeps <span className="text-brand">long-term treatment</span> on track.
            </h1>
            <p className="mt-5 max-w-xl text-[16px] leading-relaxed text-white/65">
              Anvaya calls older patients in their own language, checks each medicine by name and look, notes why a dose
              was missed, and tells their family the same day. Patients only speak.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link href="/dashboard" className="btn-lime h-11 px-6 text-[14px]">Open dashboard <Icon name="arrow-right" size={15} /></Link>
              {patients[0] && <Link href={`/call/${patients[0].id}`} className="inline-flex h-11 items-center gap-2 rounded-full bg-white/10 px-6 text-[14px] font-semibold transition-colors hover:bg-white/20"><Icon name="phone" size={15} />Try a call</Link>}
            </div>
          </div>
          <div className="relative">
            <Image src="/3d/telephone_receiver.png" alt="" width={84} height={84} className="absolute -right-5 -top-12 z-10 animate-float drop-shadow-2xl" />
            <Image src="/3d/anatomical_heart.png" alt="" width={56} height={56} className="absolute -left-10 top-1/3 z-10 animate-float-slow drop-shadow-2xl" />
            <Image src="/3d/pill.png" alt="" width={58} height={58} className="absolute -bottom-12 right-20 z-10 animate-float-slow drop-shadow-2xl [animation-delay:-3s]" />
            <CallDemo />
          </div>
        </div>
      </motion.section>

      {/* why */}
      <section className="grid gap-4 sm:grid-cols-3">
        {STATS.map((s, i) => (
          <motion.div key={s.n} initial={{ opacity: 0, y: 14 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ delay: i * 0.08 }}
            className="card p-6">
            <div className="text-[34px] font-extrabold tracking-tight text-ink">{s.n}</div>
            <div className="mt-1 text-[13.5px] text-zinc-500">{s.l}</div>
          </motion.div>
        ))}
      </section>
      <p className="-mt-3 px-1 text-[11.5px] text-zinc-400">ICMR-INDIAB (Lancet Diabetes & Endocrinology, 2023); reported non-adherence ranges in Indian studies.</p>

      {/* what it does */}
      <section>
        <h2 className="px-1 text-[22px] font-extrabold tracking-tight">What Anvaya does</h2>
        <div className="mt-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {FEATURES.map((f, i) => (
            <motion.div key={f.title} initial={{ opacity: 0, y: 14 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }}
              transition={{ delay: (i % 3) * 0.07 }} whileHover={{ y: -4 }}
              className="card group p-6 transition-shadow hover:shadow-lift">
              <span className="grid h-14 w-14 place-items-center rounded-2xl bg-brand-50 transition-transform group-hover:-rotate-6 group-hover:scale-105">
                <Image src={`/3d/${f.icon}.png`} alt="" width={36} height={36} />
              </span>
              <div className="mt-4 text-[16px] font-bold">{f.title}</div>
              <p className="mt-1.5 text-[13.5px] leading-relaxed text-zinc-500">{f.body}</p>
            </motion.div>
          ))}
        </div>
      </section>

      {/* try it */}
      <section className="card p-6">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h2 className="text-[18px] font-extrabold tracking-tight">Pick up a patient&apos;s phone</h2>
            <p className="text-[13px] text-zinc-500">The call runs in the browser too. Use Chrome and allow the microphone.</p>
          </div>
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          {patients.map((p) => (
            <Link key={p.id} href={`/call/${p.id}`} className="group flex items-center gap-4 rounded-2xl border border-zinc-100 p-4 transition-all hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-soft">
              <span className="grid h-12 w-12 place-items-center rounded-2xl bg-brand-50"><Image src="/3d/old_woman.png" alt="" width={32} height={32} /></span>
              <div className="min-w-0 flex-1">
                <div className="font-bold">{p.name}</div>
                <div className="truncate text-[12.5px] text-zinc-500">{p.city} · speaks {LANG_NAME[p.language]} · {p.conditions.join(", ")}</div>
              </div>
              <span className="grid h-10 w-10 place-items-center rounded-full bg-ink text-white transition-transform group-hover:scale-110"><Icon name="phone" size={16} /></span>
            </Link>
          ))}
          {patients.length === 0 && <div className="text-sm text-zinc-400">Loading patients…</div>}
        </div>
      </section>
    </div>
  );
}

"use client";
import { motion } from "framer-motion";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState, type MouseEvent } from "react";
import Icon from "@/components/Icon";
import { Logo } from "@/components/Sidebar";
import AskShowcase from "@/components/home/AskShowcase";
import { ASK_ANVAYA } from "@/lib/features";
import PhoneCall from "@/components/home/PhoneCall";
import { Emoji, Marquee, Reveal, RotatingWord, SpotCard, Ticker } from "@/components/home/fx";
import { getPatients, type Language, type Patient } from "@/lib/api";
import { langName, useLanguages } from "@/lib/languages";

const EASE = [0.22, 1, 0.36, 1] as const;

const RECORDED = ["Taken", "Missed · dizziness", "Forgot", "Stock low", "Headache", "Sugar 140", "Family told", "Red flag · call now"];

const STEPS = [
  { time: "8:00 AM", emoji: "sun", title: "Anvaya calls", body: "An ordinary phone call, at the time the family chose." },
  { time: "8:01", emoji: "speaking_head", title: "She just talks", body: "Hindi, Hinglish or a mix. No buttons, no app, no typing." },
  { time: "8:02", emoji: "brain", title: "Every answer is understood", body: "Taken, missed, why, and symptoms. Red flags use fixed rules." },
  { time: "8:03", emoji: "green_heart", title: "The family knows", body: "Rohan gets a WhatsApp. A red flag rings his phone." },
  { time: "Anytime", emoji: "ear", title: "Rohan just asks", body: "“How was Maa this week?” Anvaya answers out loud, and can change the plan." },
  { time: "Next visit", emoji: "spiral_calendar", title: "The doctor sees 30 days", body: "One page of doses, reasons and her own words." },
];

/** One phrase from each language in turn, for the moving ribbon. */
function phrasesOf(languages: Language[]) {
  const each = languages.map((l) => (l.showcase.phrases || []).map((p) => ({ t: p.text, en: p.en, lang: p.label || l.name })));
  return Array.from({ length: Math.max(0, ...each.map((e) => e.length)) }, (_, i) => each.flatMap((e) => e[i] ?? [])).flat();
}

function SectionTitle({ eyebrow, title, sub }: { eyebrow: string; title: string; sub?: string }) {
  return (
    <Reveal className="mb-5 px-1">
      <div className="text-[11px] font-bold uppercase tracking-[0.2em] text-brand-600">{eyebrow}</div>
      <h2 className="mt-1.5 text-[26px] font-extrabold tracking-tight text-ink lg:text-[30px]">{title}</h2>
      {sub && <p className="mt-1 max-w-2xl text-[14px] text-zinc-500">{sub}</p>}
    </Reveal>
  );
}

/** Greetings light up one after another. */
function Greetings({ languages }: { languages: Language[] }) {
  const [i, setI] = useState(0);
  const greetings = languages.map((l) => ({ w: l.showcase.greeting || l.native, l: l.name }));
  const n = greetings.length || 1;
  useEffect(() => { const t = setInterval(() => setI((x) => (x + 1) % n), 1400); return () => clearInterval(t); }, [n]);
  return (
    <div className="flex flex-wrap gap-2">
      {greetings.map((g, k) => (
        <div key={g.l} className={`relative rounded-2xl px-4 py-2.5 transition-colors duration-500 ${k === i ? "text-ink" : "bg-zinc-50 text-zinc-400"}`}>
          {k === i && <motion.span layoutId="greet" className="absolute inset-0 rounded-2xl bg-brand shadow-glow" transition={{ type: "spring", stiffness: 300, damping: 28 }} />}
          <div className="relative text-[20px] font-extrabold leading-tight">{g.w}</div>
          <div className="relative text-[10.5px] font-semibold uppercase tracking-wider opacity-70">{g.l}</div>
        </div>
      ))}
    </div>
  );
}

/** Two weeks of doses: most taken, a few missed. Bars grow in when seen. */
function DoseBars() {
  const days = [1, 1, 1, 0.5, 1, 1, 0.5, 1, 1, 1, 0, 1, 1, 1];
  return (
    <div className="flex h-16 items-end gap-1.5">
      {days.map((d, i) => (
        <motion.span key={i} initial={{ scaleY: 0 }} whileInView={{ scaleY: 1 }} viewport={{ once: true }} transition={{ delay: 0.2 + i * 0.04, duration: 0.5, ease: EASE }}
          className={`flex-1 origin-bottom rounded-md ${d === 1 ? "bg-brand" : d > 0 ? "bg-amber-300" : "bg-red-300"}`} style={{ height: `${Math.max(d, 0.18) * 100}%` }} />
      ))}
    </div>
  );
}

export default function Home() {
  const [patients, setPatients] = useState<Patient[]>([]);
  const languages = useLanguages();
  const names = languages.map((l) => l.name);
  const spoken = names.length > 1 ? `${names.slice(0, -1).join(", ")} or ${names[names.length - 1]}` : "Your own language";
  useEffect(() => { getPatients().then(setPatients).catch(() => {}); }, []);

  // Cursor spotlight on the hero, written straight to CSS variables (no re-render).
  const hero = useRef<HTMLElement>(null);
  const spot = (e: MouseEvent) => {
    const r = hero.current!.getBoundingClientRect();
    hero.current!.style.setProperty("--mx", `${e.clientX - r.left}px`);
    hero.current!.style.setProperty("--my", `${e.clientY - r.top}px`);
  };

  return (
    <div className="space-y-12 overflow-x-hidden px-5 pb-12 pt-6 lg:px-8 lg:pt-8">
      {/* ───────────── Hero ───────────── */}
      <section ref={hero} onMouseMove={spot}
        className="group relative overflow-hidden rounded-[36px] bg-ink px-7 py-10 text-white shadow-lift lg:px-12 lg:py-12">
        <div aria-hidden className="pointer-events-none absolute -left-32 -top-32 h-[420px] w-[420px] animate-drift rounded-full bg-brand/25 blur-[90px]" />
        <div aria-hidden className="pointer-events-none absolute -bottom-40 right-0 h-[460px] w-[460px] animate-drift-slow rounded-full bg-emerald-400/15 blur-[100px]" />
        <div aria-hidden className="pointer-events-none absolute inset-0 [background-image:radial-gradient(rgba(255,255,255,0.09)_1px,transparent_1px)] [background-size:22px_22px] [mask-image:radial-gradient(ellipse_70%_60%_at_50%_45%,black,transparent)]" />
        <div aria-hidden className="pointer-events-none absolute inset-0 opacity-0 transition-opacity duration-500 group-hover:opacity-100"
          style={{ background: "radial-gradient(520px circle at var(--mx) var(--my), rgba(143,209,79,0.13), transparent 55%)" }} />

        <div className="relative grid items-center gap-12 lg:grid-cols-[1.05fr_1fr]">
          <div>
            <motion.span initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }}
              className="chip bg-white/[0.07] py-1.5 pl-1.5 text-[12px] text-white/80 ring-1 ring-white/10">
              <span className="rounded-full bg-brand px-2 py-0.5 text-[10.5px] font-bold text-ink">अन्वय</span> means connection
            </motion.span>

            <h1 className="mt-6 text-[38px] font-extrabold leading-[1.12] tracking-tight lg:text-[54px] short:lg:text-[48px]">
              {["A daily phone call", null, "that keeps treatment"].map((line, i) => (
                <motion.span key={i} initial={{ opacity: 0, y: 24, filter: "blur(8px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                  transition={{ duration: 0.7, delay: 0.1 + i * 0.12, ease: EASE }} className="block">
                  {line ?? <>in <RotatingWord words={languages.length ? languages.map((l) => l.native) : ["your language"]} className="-my-[0.14em] py-[0.14em] text-brand" />,</>}
                </motion.span>
              ))}
              <motion.span initial={{ opacity: 0, y: 24, filter: "blur(8px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                transition={{ duration: 0.7, delay: 0.46, ease: EASE }} className="relative inline-block whitespace-nowrap">
                on track.
                <svg viewBox="0 0 220 16" preserveAspectRatio="none" className="absolute -bottom-2 left-0 h-3.5 w-[94%]" aria-hidden>
                  <motion.path d="M3 11 C 45 3, 80 15, 118 8 S 190 3, 217 9" stroke="#8fd14f" strokeWidth="5" fill="none" strokeLinecap="round"
                    initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ delay: 1.1, duration: 0.9, ease: "easeInOut" }} />
                </svg>
              </motion.span>
            </h1>

            <motion.p initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.6, duration: 0.6 }}
              className="mt-6 max-w-xl text-[16px] leading-relaxed text-white/65">
              Anvaya calls older patients in their own language, checks each medicine by name and look, notes why a dose
              was missed, and tells their family the same day. Patients only speak, and the family can simply ask.
            </motion.p>

            <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.75, duration: 0.6 }} className="mt-8 flex flex-wrap gap-3">
              <Link href="/dashboard" className="btn-lime relative h-12 overflow-hidden px-6 text-[14px]">
                <span aria-hidden className="pointer-events-none absolute inset-y-0 left-0 w-1/3 animate-shine bg-gradient-to-r from-transparent via-white/60 to-transparent" />
                <span className="relative flex items-center gap-1.5">Open dashboard <Icon name="arrow-right" size={15} /></span>
              </Link>
              {patients[0] && (
                <Link href={`/call/${patients[0].id}`} className="group/call inline-flex h-12 items-center gap-2.5 rounded-full bg-white/10 pl-2 pr-6 text-[14px] font-semibold ring-1 ring-white/10 transition hover:bg-white/15">
                  <span className="relative grid h-8 w-8 place-items-center rounded-full bg-white text-ink">
                    <span className="absolute inset-0 animate-ping2 rounded-full bg-white/50" />
                    <span className="relative group-hover/call:animate-[wiggle_1s_ease-in-out]"><Icon name="phone" size={14} /></span>
                  </span>
                  Try a call
                </Link>
              )}
            </motion.div>

            <div className="mt-8 flex flex-wrap gap-x-5 gap-y-2">
              {["Any phone, no app", names.join(" · ") || "Your own language", "Family on WhatsApp", "Family asks by voice"].map((t, i) => (
                <motion.span key={t} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.95 + i * 0.1 }}
                  className="flex items-center gap-1.5 text-[12.5px] font-medium text-white/55">
                  <span className="grid h-4 w-4 place-items-center rounded-full bg-brand/20 text-brand"><Icon name="check" size={10} /></span>{t}
                </motion.span>
              ))}
            </div>
          </div>

          <div className="relative">
            <motion.div initial={{ opacity: 0, scale: 0.5 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 1, type: "spring" }}
              className="absolute left-[8%] top-0 z-10 hidden sm:block">
              <Emoji name="folded_hands" size={64} eager className="animate-float drop-shadow-2xl" />
            </motion.div>
            <PhoneCall />
          </div>
        </div>
      </section>

      {/* ───────────── What she says → what Anvaya writes ───────────── */}
      <section aria-label="What patients say" className="relative -mx-5 overflow-hidden py-6 lg:-mx-8">
        <div className="-mx-[2%] w-[104%] rotate-[1.6deg] bg-ink py-3 text-white/75">
          <Marquee reverse>
            {RECORDED.map((t) => (
              <span key={t} className="mx-6 flex items-center gap-3 text-[12px] font-bold uppercase tracking-[0.2em]">
                <span className="h-1.5 w-1.5 rounded-full bg-brand" />{t}
              </span>
            ))}
          </Marquee>
        </div>
        <div className="relative -mx-[2%] -mt-9 w-[104%] -rotate-[1.4deg] bg-brand py-4 shadow-lift">
          <Marquee>
            {phrasesOf(languages).map((p) => (
              <span key={p.t} className="mx-7 flex items-baseline gap-2.5 text-ink">
                <span className="text-[22px] font-extrabold tracking-tight">{p.t}</span>
                <span className="text-[12px] font-semibold text-ink/55">“{p.en}” · {p.lang}</span>
                <span className="ml-5 self-center text-ink/30"><Logo className="h-4 w-4" /></span>
              </span>
            ))}
          </Marquee>
        </div>
      </section>

      {/* ───────────── Why ───────────── */}
      <section>
        <SectionTitle eyebrow="Why it matters" title="Long-term treatment fails quietly, at home." />
        <div className="grid gap-4 lg:grid-cols-3">
          <Reveal><SpotCard className="h-full p-6">
            <Emoji name="anatomical_heart" size={84} className="absolute bottom-4 right-5 transition-transform duration-500 group-hover:scale-110" />
            <div className="text-[44px] font-extrabold leading-none tracking-tight text-ink"><Ticker to={315} />M</div>
            <div className="mt-2 text-[14px] text-zinc-500">Indians live with hypertension</div>
          </SpotCard></Reveal>
          <Reveal delay={0.08}><SpotCard className="h-full p-6">
            <Image src="/3d/drop_of_blood.png" alt="" width={76} height={76} className="absolute bottom-5 right-6 animate-float-slow" />
            <div className="text-[44px] font-extrabold leading-none tracking-tight text-ink"><Ticker to={101} />M</div>
            <div className="mt-2 text-[14px] text-zinc-500">Indians live with diabetes</div>
          </SpotCard></Reveal>
          <Reveal delay={0.16}><SpotCard dark className="h-full p-6">
            <div className="text-[44px] font-extrabold leading-none tracking-tight"><Ticker to={25} />–<Ticker to={85} />%</div>
            <div className="mt-2 text-[14px] text-white/55">don&apos;t take their medicines as prescribed</div>
            <div className="mt-5 grid gap-1.5" style={{ gridTemplateColumns: "repeat(14, minmax(0, 1fr))" }}>
              {Array.from({ length: 28 }, (_, i) => {
                const missed = [3, 7, 8, 12, 16, 19, 20, 24, 27].includes(i);
                return <motion.span key={i} initial={{ opacity: 0, scale: 0 }} whileInView={{ opacity: 1, scale: 1 }} viewport={{ once: true }}
                  transition={{ delay: 0.3 + i * 0.025 }} className={`aspect-square rounded-full ${missed ? "bg-white/15" : "bg-brand"}`} />;
              })}
            </div>
          </SpotCard></Reveal>
        </div>
        <p className="mt-3 px-1 text-[11.5px] text-zinc-400">ICMR-INDIAB (Lancet Diabetes &amp; Endocrinology, 2023); reported non-adherence ranges in Indian studies.</p>
      </section>

      {/* ───────────── A morning ───────────── */}
      <section>
        <SectionTitle eyebrow="A morning with Anvaya" title="Three minutes. Everyone knows." sub="What happens between the phone ringing and the family's phone buzzing." />
        <div className="relative grid gap-6 lg:grid-cols-6 lg:gap-4">
          <div aria-hidden className="absolute left-[8%] right-[8%] top-[44px] hidden h-[3px] rounded-full bg-zinc-200 lg:block">
            <motion.div initial={{ scaleX: 0 }} whileInView={{ scaleX: 1 }} viewport={{ once: true, margin: "-80px" }} transition={{ duration: 1.8, ease: EASE }}
              className="h-full origin-left rounded-full bg-gradient-to-r from-brand-300 via-brand to-brand-500" />
          </div>
          {STEPS.map((s, i) => (
            <motion.div key={s.title} initial={{ opacity: 0, y: 24 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: "-80px" }}
              transition={{ delay: 0.15 + i * 0.22, duration: 0.6, ease: EASE }}
              className="group relative flex gap-4 lg:flex-col lg:items-center lg:text-center">
              <div className="relative grid h-[88px] w-[88px] shrink-0 place-items-center rounded-full bg-white shadow-soft ring-[6px] ring-paper transition duration-300 group-hover:scale-105 group-hover:shadow-glow">
                <Emoji name={s.emoji} size={54} />
                <span className="absolute -right-1 -top-1 grid h-6 w-6 place-items-center rounded-full bg-ink text-[11px] font-bold text-brand">{i + 1}</span>
              </div>
              <div className="lg:mt-4">
                <span className="chip bg-brand-50 py-0.5 text-[11px] text-brand-700">{s.time}</span>
                <div className="mt-2 text-[16px] font-bold text-ink">{s.title}</div>
                <p className="mt-1 text-[13px] leading-relaxed text-zinc-500">{s.body}</p>
              </div>
            </motion.div>
          ))}
        </div>
      </section>

      {/* ───────────── What it does ───────────── */}
      <section>
        <SectionTitle eyebrow="What Anvaya does" title="Built for people who will never open an app." />
        <div className="grid gap-4 lg:grid-cols-3">
          <Reveal className="lg:col-span-2"><SpotCard className="h-full p-6">
            <div className="flex h-full flex-col justify-between gap-6 sm:flex-row sm:items-end">
              <div className="max-w-xs">
                <Emoji name="speaking_head" size={52} />
                <div className="mt-3 text-[18px] font-bold">Speaks their language</div>
                <p className="mt-1.5 text-[13.5px] leading-relaxed text-zinc-500">{spoken} — and understands a mix of them, accents and all.</p>
              </div>
              <Greetings languages={languages} />
            </div>
          </SpotCard></Reveal>

          <Reveal delay={0.08}><SpotCard className="h-full p-6">
            <div className="flex items-center gap-3 rounded-2xl bg-zinc-50 p-3">
              <Image src="/3d/pill.png" alt="" width={36} height={36} className="transition-transform duration-500 group-hover:rotate-[200deg]" />
              <div className="min-w-0 text-[12px] leading-tight"><b className="text-[13.5px]">Metformin</b><div className="text-zinc-500">safed gol goli · 500 mg</div></div>
              <span className="ml-auto grid h-6 w-6 place-items-center rounded-full bg-brand text-ink"><Icon name="check" size={12} /></span>
            </div>
            <div className="mt-4 text-[18px] font-bold">Asks by name and look</div>
            <p className="mt-1.5 text-[13.5px] leading-relaxed text-zinc-500">“Metformin, the round white tablet?” One medicine at a time, so the answer is real.</p>
          </SpotCard></Reveal>

          <Reveal><SpotCard className="h-full p-6">
            <div className="ml-auto w-fit max-w-[90%] rounded-2xl rounded-br-md bg-brand px-3 py-2 text-[12px] font-medium leading-snug text-ink shadow-soft transition-transform duration-300 group-hover:-translate-y-1">
              Maa skipped Amlodipine today — says it makes her dizzy.
              <div className="mt-0.5 text-right text-[10px] text-ink/50">8:03 AM ✓✓</div>
            </div>
            <div className="mt-4 flex items-center gap-2 text-[18px] font-bold"><Emoji name="green_heart" size={28} />Family knows the same day</div>
            <p className="mt-1.5 text-[13.5px] leading-relaxed text-zinc-500">Missed doses, side effects and low stock reach the family on WhatsApp. Red flags call them.</p>
          </SpotCard></Reveal>

          <Reveal delay={0.08}><SpotCard className="h-full p-6">
            <DoseBars />
            <div className="mt-4 flex items-center gap-2 text-[18px] font-bold"><Emoji name="spiral_calendar" size={28} />A report for the doctor</div>
            <p className="mt-1.5 text-[13.5px] leading-relaxed text-zinc-500">30 days of doses, reasons, symptoms and the patient&apos;s own words, on one page. Or press play and hear it.</p>
          </SpotCard></Reveal>

          <Reveal delay={0.16}><SpotCard dark className="h-full p-6">
            <Image src="/3d/shield.png" alt="" width={52} height={52} className="transition-transform duration-500 group-hover:scale-110" />
            <div className="mt-3 text-[18px] font-bold">Never diagnoses</div>
            <p className="mt-1.5 text-[13.5px] leading-relaxed text-white/55">Every line Anvaya speaks is written in advance. AI only reads answers — it never gives advice.</p>
          </SpotCard></Reveal>

          <Reveal className="lg:col-span-3"><SpotCard className="h-full p-6">
            <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
              <div className="relative grid h-20 w-20 shrink-0 place-items-center rounded-3xl bg-brand-50">
                <Emoji name="telephone_receiver" size={56} />
              </div>
              <div className="flex-1">
                <div className="text-[18px] font-bold">Any phone works</div>
                <p className="mt-1 text-[13.5px] leading-relaxed text-zinc-500">No app, no typing, no smartphone. A normal call, twice a day, at the time they choose.</p>
              </div>
              <div className="flex flex-wrap gap-2">
                {["Feature phone", "Landline", "Smartphone", "Browser"].map((t, i) => (
                  <motion.span key={t} initial={{ opacity: 0, y: 8 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ delay: 0.2 + i * 0.08 }}
                    className="chip bg-zinc-50 py-1.5 text-[12px] text-zinc-600 ring-1 ring-zinc-100">{t}</motion.span>
                ))}
              </div>
            </div>
          </SpotCard></Reveal>
        </div>
      </section>

      {/* ───────────── For the family: just ask ───────────── */}
      {ASK_ANVAYA && <Reveal><AskShowcase /></Reveal>}

      {/* ───────────── Try it ───────────── */}
      <Reveal>
        <section className="relative overflow-hidden rounded-[36px] bg-gradient-to-br from-brand-300 via-brand to-brand-500 p-7 lg:p-10">
          <div aria-hidden className="pointer-events-none absolute -right-20 -top-24 h-72 w-72 animate-drift rounded-full bg-white/25 blur-2xl" />
          <div aria-hidden className="pointer-events-none absolute -bottom-24 left-1/3 h-64 w-64 animate-drift-slow rounded-full bg-brand-600/30 blur-3xl" />
          <div className="relative grid items-center gap-8 lg:grid-cols-[1fr_1.2fr]">
            <div>
              <Emoji name="waving_hand" size={60} />
              <h2 className="mt-3 text-[30px] font-extrabold leading-tight tracking-tight text-ink lg:text-[36px]">Pick up a patient&apos;s phone.</h2>
              <p className="mt-2 max-w-md text-[14px] text-ink/65">The call runs in the browser too. Use Chrome, allow the microphone, and answer the way they would.</p>
            </div>
            <div className="grid gap-3">
              {patients.map((p, i) => (
                <motion.div key={p.id} initial={{ opacity: 0, x: 24 }} whileInView={{ opacity: 1, x: 0 }} viewport={{ once: true }} transition={{ delay: 0.1 + i * 0.1, ease: EASE, duration: 0.6 }}>
                  <Link href={`/call/${p.id}`} className="group flex items-center gap-4 rounded-[24px] bg-white/90 p-3.5 pr-4 shadow-soft backdrop-blur transition-all hover:-translate-y-0.5 hover:bg-white hover:shadow-lift">
                    <span className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-brand-50"><Emoji name="old_woman" size={42} /></span>
                    <div className="min-w-0 flex-1">
                      <div className="text-[15px] font-bold text-ink">{p.name}</div>
                      <div className="truncate text-[12.5px] text-zinc-500">{p.city} · speaks {langName(languages, p.language)} · {p.conditions.join(", ")}</div>
                    </div>
                    <span className="relative grid h-11 w-11 shrink-0 place-items-center rounded-full bg-ink text-brand transition-transform group-hover:scale-110">
                      <span className="absolute inset-0 animate-ping2 rounded-full bg-ink/40" />
                      <span className="relative group-hover:animate-[wiggle_1s_ease-in-out_infinite]"><Icon name="phone" size={17} /></span>
                    </span>
                  </Link>
                </motion.div>
              ))}
              {patients.length === 0 && <div className="rounded-[24px] bg-white/60 p-5 text-sm text-ink/50">Loading patients…</div>}
            </div>
          </div>
        </section>
      </Reveal>
    </div>
  );
}

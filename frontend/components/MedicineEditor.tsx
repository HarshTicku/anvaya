"use client";
import { useEffect, useState, type KeyboardEvent, type ReactNode } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { addMedicine, deleteMedicine, patchMedicine, patchPatient, type Medicine, type Patient } from "@/lib/api";
import { langName, useLanguages } from "@/lib/languages";
import Icon from "@/components/Icon";

const EMPTY: Partial<Medicine> = { brand: "", generic: "", purpose: "", dose: "", look_en: "", times: ["morning"], stock: 30, aliases: [] };
const noSpin = "[appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none";

const Sun = () => (
  <svg viewBox="0 0 24 24" width={14} height={14} fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" aria-hidden>
    <circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
  </svg>
);
const Moon = () => (
  <svg viewBox="0 0 24 24" width={14} height={14} fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z" />
  </svg>
);

/** A small titled card with a 3D icon. */
function Section({ icon, title, hint, dark, children }: { icon: string; title: string; hint?: string; dark?: boolean; children: ReactNode }) {
  return (
    <section className={`rounded-[22px] p-3.5 ${dark ? "bg-ink text-white" : "border border-white bg-white shadow-soft"}`}>
      <div className="mb-2.5 flex items-center gap-2">
        <img src={`/3d/${icon}.png`} alt="" className="h-6 w-6" />
        <h3 className="text-[13px] font-semibold">{title}</h3>
        {hint && <span className={`ml-auto text-[11px] ${dark ? "text-white/45" : "text-zinc-400"}`}>{hint}</span>}
      </div>
      {children}
    </section>
  );
}

/** An input with its label inside the same pill, to save a row. */
function Inline({ label, children, className = "" }: { label: string; children: ReactNode; className?: string }) {
  return (
    <label className={`flex min-w-0 items-center gap-2 rounded-xl border border-zinc-200 bg-white px-2.5 focus-within:border-brand-500 focus-within:ring-2 focus-within:ring-brand/25 ${className}`}>
      <span className="shrink-0 text-[10px] font-semibold uppercase tracking-wide text-zinc-400">{label}</span>
      {children}
    </label>
  );
}
const bare = "min-w-0 flex-1 bg-transparent py-1.5 text-[13px] text-ink placeholder:text-zinc-300 focus:outline-none";

export default function MedicineEditor({ patient, onClose }: { patient: Patient; onClose: (changed: boolean) => void }) {
  const code = patient.language;
  const languages = useLanguages();
  const lang = langName(languages, code);
  const pill = languages.find((l) => l.code === code)?.showcase.pill;
  const [meds, setMeds] = useState<Partial<Medicine>[]>(patient.medicines.map((m) => ({ ...m })));
  const [times, setTimes] = useState(patient.call_times);
  const [limits, setLimits] = useState(patient.limits);
  const [conditions, setConditions] = useState<string[]>(patient.conditions);
  const [draft, setDraft] = useState("");
  const [phone, setPhone] = useState(patient.phone || "");
  const [channel, setChannel] = useState<"phone" | "browser">(patient.call_channel || "browser");
  const [notes, setNotes] = useState(patient.notes || "");
  const [saving, setSaving] = useState(false);
  const [removed, setRemoved] = useState<number[]>([]);

  useEffect(() => {
    const esc = (e: globalThis.KeyboardEvent) => { if (e.key === "Escape") onClose(false); };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [onClose]);

  const upd = (i: number, k: keyof Medicine, v: unknown) => setMeds((ms) => ms.map((m, j) => (j === i ? { ...m, [k]: v } : m)));
  const setLook = (i: number, v: string) => setMeds((ms) => ms.map((m, j) => (j === i ? { ...m, looks: { ...m.looks, [code]: v } } : m)));

  const addConditions = (text: string) => {
    const add = text.split(",").map((c) => c.trim()).filter((c) => c && !conditions.includes(c));
    if (add.length) setConditions((cs) => [...cs, ...add]);
    setDraft("");
  };
  const onConditionKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" || e.key === ",") { e.preventDefault(); addConditions(draft); }
    else if (e.key === "Backspace" && !draft && conditions.length) setConditions((cs) => cs.slice(0, -1));
  };

  const save = async () => {
    setSaving(true);
    try {
      const allConditions = [...conditions, ...draft.split(",").map((c) => c.trim())].filter(Boolean);
      await patchPatient(patient.id, { call_times: times, limits, notes, phone: phone.trim(), call_channel: channel, conditions: allConditions });
      for (const id of removed) await deleteMedicine(id);
      for (const m of meds) {
        // descriptions travel in `looks`; the look_* copies from the server must not overwrite the edit
        const { look_hi, look_ta, look_mr, look_en, ...rest } = m;
        const body = { ...rest, looks: { ...m.looks, en: look_en ?? "" }, aliases: typeof m.aliases === "string" ? (m.aliases as string).split(",").map((s) => s.trim()).filter(Boolean) : m.aliases };
        if (m.id) await patchMedicine(m.id, body); else if (m.brand) await addMedicine(patient.id, body);
      }
      onClose(true);
    } finally { setSaving(false); }
  };

  const limit = (k: keyof typeof limits) => (
    <input type="number" aria-label={k} value={limits[k] ?? ""} onChange={(e) => setLimits({ ...limits, [k]: Number(e.target.value) })}
      className={`w-14 rounded-lg border border-zinc-200 bg-white px-2 py-1 text-center text-[13px] font-semibold tabular-nums text-ink focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand/25 ${noSpin}`} />
  );
  const darkField = "w-full rounded-xl border border-white/10 bg-white/[0.06] px-2.5 py-1.5 text-[13px] text-white tabular-nums placeholder:text-white/30 [color-scheme:dark] focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/30";

  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }}
      className="fixed inset-0 z-50 grid place-items-center bg-ink/40 p-3 backdrop-blur-sm sm:p-6">
      <motion.div initial={{ opacity: 0, y: 16, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ type: "spring", stiffness: 260, damping: 26 }}
        role="dialog" aria-modal aria-label={`Schedule and medicines for ${patient.name}`}
        className="flex max-h-full w-full max-w-[1040px] flex-col overflow-hidden rounded-[28px] bg-panel shadow-2xl shadow-ink/20">

        {/* Header */}
        <header className="flex items-center gap-3 border-b border-zinc-200/60 bg-white px-5 py-3.5">
          <div className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-brand-100">
            <img src="/3d/pill.png" alt="" className="h-7 w-7 animate-float" />
          </div>
          <div className="min-w-0 flex-1">
            <h2 className="flex flex-wrap items-center gap-2 text-[17px] font-bold tracking-tight text-ink">
              Schedule &amp; medicines
              <span className="chip bg-brand-100 py-0.5 text-[11px] text-brand-700">{patient.name}</span>
            </h2>
            <p className="truncate text-[12px] text-zinc-500">Update after each doctor visit. Anvaya asks about each medicine by name and how it looks.</p>
          </div>
          <button onClick={() => onClose(false)} aria-label="Close"
            className="grid h-9 w-9 shrink-0 place-items-center rounded-full text-zinc-400 transition hover:rotate-90 hover:bg-zinc-100 hover:text-ink">
            <Icon name="x" size={18} />
          </button>
        </header>

        {/* Body */}
        <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)] content-start gap-3 overflow-y-auto p-3 scroll-thin lg:grid-cols-[330px_minmax(0,1fr)] lg:content-normal lg:overflow-hidden">
          {/* Left: the patient */}
          <div className="flex flex-col gap-3 scroll-thin lg:min-h-0 lg:overflow-y-auto">
            <Section icon="stethoscope" title="Health">
              <p className="mb-1 text-[11px] font-medium text-zinc-500">Conditions</p>
              <div className="flex flex-wrap items-center gap-1.5 rounded-xl border border-zinc-200 bg-white p-1.5 focus-within:border-brand-500 focus-within:ring-2 focus-within:ring-brand/25">
                <AnimatePresence initial={false}>
                  {conditions.map((c) => (
                    <motion.span key={c} layout initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.8 }}
                      className="inline-flex items-center gap-1 rounded-full bg-zinc-100 py-0.5 pl-2.5 pr-1 text-[12px] font-medium text-ink">
                      {c}
                      <button type="button" aria-label={`Remove ${c}`} onClick={() => setConditions((cs) => cs.filter((x) => x !== c))}
                        className="grid h-4 w-4 place-items-center rounded-full text-zinc-400 hover:bg-zinc-300 hover:text-ink"><Icon name="x" size={10} /></button>
                    </motion.span>
                  ))}
                </AnimatePresence>
                <input value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={onConditionKey} onBlur={() => draft && addConditions(draft)}
                  placeholder={conditions.length ? "Add…" : "Type 2 diabetes, Hypertension"} aria-label="Add a condition"
                  className="min-w-[80px] flex-1 bg-transparent px-1 py-0.5 text-[12px] placeholder:text-zinc-300 focus:outline-none" />
              </div>
              <p className="mb-1 mt-2.5 text-[11px] font-medium text-zinc-500">Doctor&apos;s instructions <span className="text-zinc-400">(after each visit)</span></p>
              <textarea rows={3} className="field resize-none leading-snug" value={notes} onChange={(e) => setNotes(e.target.value)}
                placeholder="e.g. Dr. Mehta, 12 Nov: Amlodipine after breakfast" />
            </Section>

            <Section icon="telephone_receiver" title="Calls go to" dark>
              <div className="relative grid grid-cols-2 rounded-full bg-white/[0.06] p-1 text-[12px] font-semibold" role="group">
                {([["phone", "Real phone"], ["browser", "Browser phone"]] as const).map(([v, label]) => (
                  <button key={v} type="button" aria-pressed={channel === v} onClick={() => setChannel(v)}
                    className={`relative rounded-full py-1.5 transition-colors ${channel === v ? "text-ink" : "text-white/55 hover:text-white"}`}>
                    {channel === v && <motion.span layoutId="channel-pill" className="absolute inset-0 rounded-full bg-brand" transition={{ type: "spring", stiffness: 400, damping: 32 }} />}
                    <span className="relative">{label}</span>
                  </button>
                ))}
              </div>
              <label className="mt-2.5 block text-[11px] text-white/55">Phone number <span className="text-white/35">(E.164, e.g. +91 98xxxxxxxx)</span>
                <input type="tel" className={`${darkField} mt-1`} value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+91 98xxxxxxxx" />
              </label>
              <p className="mb-1 mt-2.5 text-[11px] text-white/55">Call times</p>
              <div className="grid grid-cols-2 gap-2">
                {([["morning", "Morning", <Sun key="s" />], ["evening", "Evening", <Moon key="m" />]] as const).map(([k, label, icon]) => (
                  <label key={k} className="flex items-center gap-2 rounded-xl bg-white/[0.06] px-2.5 py-1.5 focus-within:ring-2 focus-within:ring-brand/40">
                    <span className="text-brand">{icon}</span>
                    <span className="sr-only">{label}</span>
                    <input type="time" value={times[k]} onChange={(e) => setTimes({ ...times, [k]: e.target.value })}
                      className="min-w-0 flex-1 bg-transparent text-[13px] font-semibold tabular-nums text-white [color-scheme:dark] focus:outline-none" />
                  </label>
                ))}
              </div>
            </Section>

          </div>

          {/* Right: medicines, then alert limits */}
          <div className="flex flex-col gap-3 lg:min-h-0">
          <section className="flex flex-col rounded-[22px] lg:min-h-0 lg:flex-1 border border-white bg-white p-3.5 shadow-soft">
            <div className="mb-2.5 flex items-center gap-2">
              <img src="/3d/pill.png" alt="" className="h-6 w-6" />
              <h3 className="text-[13px] font-semibold">Medicines</h3>
              <span className="chip bg-zinc-100 py-0.5 text-[11px] text-zinc-500">{meds.length}</span>
              <button className="btn-lime ml-auto h-8 px-3 text-[12px]" onClick={() => setMeds((ms) => [...ms, { ...EMPTY }])}>
                <Icon name="plus" size={14} /> Add medicine
              </button>
            </div>

            <div className="-mx-1 space-y-2 px-1 pb-1 scroll-thin lg:min-h-0 lg:flex-1 lg:overflow-y-auto">
              <AnimatePresence initial={false}>
                {meds.map((m, i) => {
                  const perDay = m.times?.length || 0;
                  const days = perDay ? Math.floor((m.stock ?? 0) / perDay) : null;
                  return (
                    <motion.div key={m.id ?? `new${i}`} layout initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, x: 40 }}
                      className="group rounded-2xl border border-zinc-200/80 bg-panel-2 p-2.5 transition-colors hover:border-brand-300 hover:bg-white">
                      {/* Row 1: what it is (on phones dose and purpose drop to their own line) */}
                      <div className="flex flex-wrap items-center gap-2 sm:flex-nowrap">
                        <div className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-brand-50"><img src="/3d/pill.png" alt="" className="h-5 w-5" /></div>
                        <input aria-label="Name" value={m.brand || ""} onChange={(e) => upd(i, "brand", e.target.value)} placeholder="Medicine name"
                          className="min-w-0 flex-1 basis-[calc(100%-5.5rem)] rounded-lg bg-transparent px-1.5 py-1 text-[15px] sm:basis-0 font-bold tracking-tight text-ink placeholder:font-medium placeholder:text-zinc-300 hover:bg-zinc-100/70 focus:bg-white focus:outline-none focus:ring-2 focus:ring-brand/25" />
                        <Inline label="Dose" className="order-last min-w-0 flex-1 sm:order-none sm:w-[118px] sm:flex-none"><input className={bare} value={m.dose || ""} onChange={(e) => upd(i, "dose", e.target.value)} placeholder="500 mg" /></Inline>
                        <Inline label="For" className="order-last min-w-0 flex-1 sm:order-none sm:w-[124px] sm:flex-none"><input className={bare} value={m.purpose || ""} onChange={(e) => upd(i, "purpose", e.target.value)} placeholder="sugar" /></Inline>
                        <button aria-label={`Remove ${m.brand || "medicine"}`} title="Remove"
                          onClick={() => { if (m.id) setRemoved((r) => [...r, m.id!]); setMeds((ms) => ms.filter((_, j) => j !== i)); }}
                          className="grid h-8 w-8 shrink-0 place-items-center rounded-full text-zinc-300 transition hover:bg-red-50 hover:text-red-600 group-hover:text-zinc-500">
                          <Icon name="x" size={15} />
                        </button>
                      </div>
                      {/* Row 2: how it looks, when, how many */}
                      <div className="mt-2 flex flex-wrap items-center gap-2 sm:flex-nowrap">
                        <Inline label={lang} className="min-w-[150px] flex-1 basis-0"><input className={bare} value={(code === "en" ? m.look_en : m.looks?.[code]) || ""} onChange={(e) => (code === "en" ? upd(i, "look_en", e.target.value) : setLook(i, e.target.value))} placeholder={pill} /></Inline>
                        {code !== "en" && (
                          <Inline label="English" className="min-w-[150px] flex-1 basis-0"><input className={bare} value={m.look_en || ""} onChange={(e) => upd(i, "look_en", e.target.value)} placeholder="white round tablet" /></Inline>
                        )}
                        <div className="flex shrink-0 gap-1" role="group" aria-label="Times">
                          {(["morning", "evening"] as const).map((t) => {
                            const on = !!m.times?.includes(t);
                            return (
                              <button key={t} type="button" aria-pressed={on} title={t[0].toUpperCase() + t.slice(1)}
                                onClick={() => upd(i, "times", on ? (m.times || []).filter((x) => x !== t) : [...(m.times || []), t])}
                                className={`flex h-8 items-center gap-1 rounded-full px-2.5 text-[11px] font-semibold capitalize transition border ${on ? "border-ink bg-ink text-brand" : "border-dashed border-zinc-300 text-zinc-400 hover:border-zinc-400 hover:text-zinc-600"}`}>
                                {t === "morning" ? <Sun /> : <Moon />}{t === "morning" ? "AM" : "PM"}<span className="sr-only">{t}</span>
                              </button>
                            );
                          })}
                        </div>
                        <div className="flex shrink-0 items-center rounded-full border border-zinc-200 bg-white" title={days != null ? `About ${days} days left` : undefined}>
                          <button type="button" aria-label="One less" onClick={() => upd(i, "stock", Math.max(0, (m.stock ?? 0) - 1))}
                            className="grid h-8 w-7 place-items-center rounded-l-full text-zinc-400 hover:text-ink">−</button>
                          <input type="number" aria-label="Stock" value={m.stock ?? 0} onChange={(e) => upd(i, "stock", Number(e.target.value))}
                            className={`w-9 bg-transparent text-center text-[13px] font-semibold tabular-nums focus:outline-none ${noSpin}`} />
                          <button type="button" aria-label="One more" onClick={() => upd(i, "stock", (m.stock ?? 0) + 1)}
                            className="grid h-8 w-7 place-items-center rounded-r-full text-zinc-400 hover:text-ink">+</button>
                          <span className={`mr-1 min-w-[30px] rounded-full px-1.5 py-0.5 text-center text-[10px] font-semibold ${days != null && days <= 7 ? "bg-red-50 text-red-600" : "bg-zinc-100 text-zinc-500"}`}>
                            {days != null ? `${days}d` : "stock"}
                          </span>
                        </div>
                      </div>
                    </motion.div>
                  );
                })}
              </AnimatePresence>
              {!meds.length && (
                <button onClick={() => setMeds([{ ...EMPTY }])} className="grid w-full place-items-center rounded-2xl border-2 border-dashed border-zinc-200 py-8 text-[13px] text-zinc-400 hover:border-brand hover:text-brand-600">
                  No medicines yet. Add the first one.
                </button>
              )}
            </div>
          </section>
              <Section icon="drop_of_blood" title="Alert limits" hint="min – max · outside this range, the family is alerted">
                <div className="grid gap-2 sm:grid-cols-2">
                  {([["Sugar", "sugar_min", "sugar_max", "mg/dL"], ["BP sys.", "bp_sys_min", "bp_sys_max", "mmHg"]] as const).map(([name, lo, hi, unit]) => (
                    <div key={name} className="flex items-center gap-2 rounded-xl bg-zinc-50 px-2.5 py-1.5">
                      <span className="w-14 text-[12px] font-medium text-zinc-600">{name}</span>
                      {limit(lo)}
                      <span className="h-px flex-1 bg-gradient-to-r from-amber-300 via-brand to-amber-300" />
                      {limit(hi)}
                      <span className="w-10 text-right text-[10px] text-zinc-400">{unit}</span>
                    </div>
                  ))}
                </div>
              </Section>
          </div>
        </div>

        {/* Footer */}
        <footer className="flex items-center justify-between gap-3 border-t border-zinc-200/60 bg-white px-5 py-3">
          <p className="hidden text-[11px] text-zinc-400 sm:block">Stock is in tablets. The badge shows about how many days it lasts. <kbd className="rounded bg-zinc-100 px-1">Esc</kbd> closes.</p>
          <div className="ml-auto flex gap-2">
            <button onClick={() => onClose(false)} className="btn">Cancel</button>
            <button onClick={save} disabled={saving} className="btn-primary px-5">
              {saving ? "Saving…" : <><Icon name="check" size={15} /> Save</>}
            </button>
          </div>
        </footer>
      </motion.div>
    </motion.div>
  );
}

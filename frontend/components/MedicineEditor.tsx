"use client";
import { useState } from "react";
import { addMedicine, deleteMedicine, patchMedicine, patchPatient, type Medicine, type Patient } from "@/lib/api";
import Icon from "@/components/Icon";

const EMPTY: Partial<Medicine> = { brand: "", generic: "", purpose: "", dose: "", look_en: "", times: ["morning"], stock: 30, aliases: [] };

const LIMIT_LABEL: Record<string, string> = {
  sugar_min: "Sugar min", sugar_max: "Sugar max", bp_sys_min: "BP sys. min", bp_sys_max: "BP sys. max",
};

export default function MedicineEditor({ patient, onClose }: { patient: Patient; onClose: (changed: boolean) => void }) {
  const lookKey = `look_${patient.language}` as keyof Medicine;
  const [meds, setMeds] = useState<Partial<Medicine>[]>(patient.medicines.map((m) => ({ ...m })));
  const [times, setTimes] = useState(patient.call_times);
  const [limits, setLimits] = useState(patient.limits);
  const [conditions, setConditions] = useState(patient.conditions.join(", "));
  const [phone, setPhone] = useState(patient.phone || "");
  const [channel, setChannel] = useState<"phone" | "browser">(patient.call_channel || "browser");
  const [notes, setNotes] = useState(patient.notes || "");
  const [saving, setSaving] = useState(false);
  const [removed, setRemoved] = useState<number[]>([]);

  const upd = (i: number, k: keyof Medicine, v: unknown) => setMeds((ms) => ms.map((m, j) => (j === i ? { ...m, [k]: v } : m)));

  const save = async () => {
    setSaving(true);
    try {
      await patchPatient(patient.id, { call_times: times, limits, notes, phone: phone.trim(), call_channel: channel,
        conditions: conditions.split(",").map((c) => c.trim()).filter(Boolean) });
      for (const id of removed) await deleteMedicine(id);
      for (const m of meds) {
        const body = { ...m, aliases: typeof m.aliases === "string" ? (m.aliases as string).split(",").map((s) => s.trim()).filter(Boolean) : m.aliases };
        if (m.id) await patchMedicine(m.id, body); else if (m.brand) await addMedicine(patient.id, body);
      }
      onClose(true);
    } finally { setSaving(false); }
  };

  const input = "field";
  const th = "px-1.5 pb-2 text-[11px] font-medium uppercase tracking-label text-zinc-500";
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-zinc-950/30 p-4 backdrop-blur-[2px] sm:p-8">
      <div className="w-full max-w-5xl rounded-xl border border-zinc-200 bg-white shadow-xl shadow-zinc-950/10">
        <div className="flex items-start justify-between gap-4 border-b border-zinc-100 px-6 py-4">
          <div>
            <h2 className="text-base font-semibold text-zinc-900">Schedule & medicines <span className="font-normal text-zinc-400">· {patient.name}</span></h2>
            <p className="mt-0.5 text-[13px] text-zinc-500">Update after each doctor visit. Anvaya asks about each medicine by name and how it looks.</p>
          </div>
          <button onClick={() => onClose(false)} aria-label="Close" className="-mr-1.5 rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700">
            <Icon name="x" size={18} />
          </button>
        </div>

        <div className="space-y-6 px-6 py-5">
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="text-[13px] text-zinc-600">Conditions <span className="text-zinc-400">(comma separated)</span>
              <input className={`${input} mt-1`} value={conditions} onChange={(e) => setConditions(e.target.value)}
                placeholder="Type 2 diabetes, Hypertension" />
            </label>
            <label className="text-[13px] text-zinc-600">Doctor&apos;s instructions <span className="text-zinc-400">(after each visit)</span>
              <textarea rows={2} className={`${input} mt-1 resize-y`} value={notes} onChange={(e) => setNotes(e.target.value)}
                placeholder="e.g. Dr. Mehta, 12 Nov: Amlodipine after breakfast" />
            </label>
          </div>
          <fieldset className="rounded-lg border border-zinc-200 p-4">
            <legend className="label px-1">Calls go to</legend>
            <div className="grid items-end gap-4 sm:grid-cols-2">
              <div className="inline-flex rounded-md border border-zinc-200 p-0.5 text-[13px]" role="group">
                {([["phone", "Real phone"], ["browser", "Browser phone"]] as const).map(([v, label]) => (
                  <button key={v} type="button" aria-pressed={channel === v} onClick={() => setChannel(v)}
                    className={`flex-1 rounded px-3 py-1.5 font-medium ${channel === v ? "bg-accent-soft text-accent" : "text-zinc-500 hover:text-zinc-800"}`}>{label}</button>
                ))}
              </div>
              <label className="text-[13px] text-zinc-600">Phone number <span className="text-zinc-400">(E.164, e.g. +91 98xxxxxxxx)</span>
                <input type="tel" className={`${input} mt-1 tabular-nums`} value={phone} onChange={(e) => setPhone(e.target.value)}
                  placeholder="+91 98xxxxxxxx" />
              </label>
            </div>
          </fieldset>
          <div className="grid gap-4 sm:grid-cols-2">
            <fieldset className="rounded-lg border border-zinc-200 p-4">
              <legend className="label px-1">Call times</legend>
              <div className="grid grid-cols-2 gap-3">
                <label className="text-[13px] text-zinc-600">Morning
                  <input type="time" className={`${input} mt-1 tabular-nums`} value={times.morning} onChange={(e) => setTimes({ ...times, morning: e.target.value })} />
                </label>
                <label className="text-[13px] text-zinc-600">Evening
                  <input type="time" className={`${input} mt-1 tabular-nums`} value={times.evening} onChange={(e) => setTimes({ ...times, evening: e.target.value })} />
                </label>
              </div>
            </fieldset>
            <fieldset className="rounded-lg border border-zinc-200 p-4">
              <legend className="label px-1">Alert limits (spoken readings)</legend>
              <div className="grid grid-cols-4 gap-3">
                {(["sugar_min", "sugar_max", "bp_sys_min", "bp_sys_max"] as const).map((k) => (
                  <label key={k} className="text-[13px] text-zinc-600">{LIMIT_LABEL[k]}
                    <input type="number" className={`${input} mt-1 tabular-nums`} value={limits[k] ?? ""} onChange={(e) => setLimits({ ...limits, [k]: Number(e.target.value) })} />
                  </label>
                ))}
              </div>
            </fieldset>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-zinc-100">
                  <th className={th}>Name</th><th className={th}>Dose</th><th className={th}>For</th>
                  <th className={th}>Looks like ({patient.language})</th><th className={th}>Looks like (en)</th>
                  <th className={th}>Times</th><th className={th}>Stock</th><th className={th} />
                </tr>
              </thead>
              <tbody>
                {meds.map((m, i) => (
                  <tr key={m.id ?? `new${i}`} className="align-middle">
                    <td className="px-1 py-1.5"><input className={`${input} font-medium`} value={m.brand || ""} onChange={(e) => upd(i, "brand", e.target.value)} /></td>
                    <td className="px-1 py-1.5"><input className={input} value={m.dose || ""} onChange={(e) => upd(i, "dose", e.target.value)} /></td>
                    <td className="px-1 py-1.5"><input className={input} value={m.purpose || ""} onChange={(e) => upd(i, "purpose", e.target.value)} /></td>
                    <td className="px-1 py-1.5"><input className={input} value={(m[lookKey] as string) || ""} onChange={(e) => upd(i, lookKey, e.target.value)} /></td>
                    <td className="px-1 py-1.5"><input className={input} value={m.look_en || ""} onChange={(e) => upd(i, "look_en", e.target.value)} /></td>
                    <td className="whitespace-nowrap px-1.5 py-1.5">
                      {["morning", "evening"].map((t) => (
                        <label key={t} className="mr-3 inline-flex items-center gap-1.5 text-xs text-zinc-600">
                          <input type="checkbox" className="h-3.5 w-3.5 rounded border-zinc-300 accent-[#3b4fd8]" checked={m.times?.includes(t)} onChange={(e) =>
                            upd(i, "times", e.target.checked ? [...(m.times || []), t] : (m.times || []).filter((x) => x !== t))} />{t}
                        </label>
                      ))}
                    </td>
                    <td className="px-1 py-1.5"><input type="number" className={`${input} w-20 tabular-nums`} value={m.stock ?? 0} onChange={(e) => upd(i, "stock", Number(e.target.value))} /></td>
                    <td className="px-1 py-1.5 text-right">
                      <button className="rounded-md px-2 py-1 text-xs text-zinc-500 hover:bg-red-50 hover:text-red-700"
                        onClick={() => { if (m.id) setRemoved((r) => [...r, m.id!]); setMeds((ms) => ms.filter((_, j) => j !== i)); }}>Remove</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <button className="mt-2 rounded-md px-1.5 py-1 text-[13px] font-medium text-accent hover:bg-accent-soft" onClick={() => setMeds((ms) => [...ms, { ...EMPTY }])}>+ Add medicine</button>
          </div>
        </div>

        <div className="flex justify-end gap-2 border-t border-zinc-100 bg-zinc-50/60 px-6 py-3">
          <button onClick={() => onClose(false)} className="btn">Cancel</button>
          <button onClick={save} disabled={saving} className="btn-primary px-4">
            {saving ? "Saving…" : "Save"}
          </button>
        </div>
      </div>
    </div>
  );
}

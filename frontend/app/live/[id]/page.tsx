"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { getLive, Live, NotifyEntry } from "@/lib/live";

const CHIP: Record<string, string> = {
  taken: "bg-green-600 text-white",
  missed: "bg-red-600 text-white",
  pending: "bg-neutral-700 text-neutral-200",
  unclear: "bg-amber-500 text-black",
};

function urgentText(log: NotifyEntry[], message: string) {
  const parts: string[] = [];
  for (const n of log) {
    const ok = n.status !== "failed" && n.status !== "error";
    if (n.channel === "whatsapp") parts.push(ok ? "WhatsApp sent" : "WhatsApp failed");
    else if (n.channel === "call" || n.channel === "voice") parts.push(`${ok ? "calling" : "call failed:"} ${n.name ?? "caregiver"}`);
    else parts.push(`${n.channel} ${n.status}`);
  }
  return parts.length ? parts.join(" · ") : message;
}

export default function LivePage() {
  const id = Number(useParams<{ id: string }>().id);
  const [d, setD] = useState<Live | null>(null);

  useEffect(() => {
    let stop = false;
    const tick = () => getLive(id).then((v) => { if (!stop) setD(v); }).catch(() => {});
    tick();
    const t = setInterval(tick, 1000);
    return () => { stop = true; clearInterval(t); };
  }, [id]);

  if (!d) return (
    <main className="grid min-h-screen place-items-center bg-black text-center text-white/70">
      <p className="text-3xl font-semibold">Connecting to Anvaya…</p>
    </main>
  );

  const active = d.call && ["ringing", "in_progress"].includes(d.call.status);
  const anvaya = [...d.lines].reverse().find((l) => l.speaker === "anvaya");
  const patient = [...d.lines].reverse().find((l) => l.speaker === "patient");
  const next = d.next_call ? new Date(d.next_call).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false }) : null;

  return (
    <main className="min-h-screen bg-black text-white flex flex-col">
      {d.alert && (
        <div className="w-full bg-red-600 px-10 py-6 text-center">
          <div className="text-5xl font-extrabold tracking-wide">URGENT · {urgentText(d.alert.notify_log, d.alert.message)}</div>
          <div className="mt-2 text-2xl opacity-90">{d.alert.message}</div>
        </div>
      )}
      <div className="flex-1 flex flex-col justify-center gap-10 px-16 py-10">
        <div className="text-2xl uppercase tracking-widest text-neutral-400">
          Anvaya · {d.patient.name}{d.call ? ` · ${d.call.channel === "phone" ? "phone call" : "browser call"} · ${d.call.status.replace("_", " ")}` : ""}
        </div>
        {active || anvaya ? (
          <>
            <div>
              <p className="text-6xl font-semibold leading-tight">{anvaya?.text ?? "Ringing…"}</p>
              {anvaya?.text_en && <p className="mt-4 text-3xl text-neutral-400">{anvaya.text_en}</p>}
            </div>
            {patient && (
              <div className="border-l-4 border-neutral-600 pl-6">
                <p className="text-4xl text-neutral-200">&ldquo;{patient.text}&rdquo;</p>
                {patient.text_en && <p className="mt-2 text-2xl text-neutral-500">{patient.text_en}</p>}
              </div>
            )}
          </>
        ) : (
          <p className="text-6xl font-semibold text-neutral-300">
            Waiting for next call · {d.patient.name}{next ? ` · ${next}` : ""}
          </p>
        )}
        <div className="flex flex-wrap gap-4">
          {d.meds.map((m) => (
            <span key={m.name} className={`rounded-full px-6 py-3 text-3xl font-medium ${CHIP[m.status] ?? CHIP.pending}`}>
              {m.name} · {m.status}
            </span>
          ))}
        </div>
      </div>
    </main>
  );
}

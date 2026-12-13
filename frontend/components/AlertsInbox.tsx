"use client";
import { ackAlert, type Alert } from "@/lib/api";
import Icon from "@/components/Icon";

const DOT: Record<string, string> = { red: "bg-red-500", high: "bg-amber-500", normal: "bg-zinc-300" };
const PRIO_LABEL: Record<string, string> = { red: "Urgent", high: "High", normal: "Info" };
const PRIO_CHIP: Record<string, string> = { red: "bg-red-100 text-red-700", high: "bg-amber-100 text-amber-800", normal: "bg-zinc-100 text-zinc-600" };

export function ago(iso: string) {
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}

const CHANNEL_LABEL: Record<string, string> = { whatsapp: "WhatsApp", call: "Call", voice: "Call", sms: "SMS" };
function deliveryLine(a: Alert) {
  return (a.notify_log || []).map((n) => {
    const ok = n.status !== "failed" && n.status !== "error" && !n.error;
    const label = CHANNEL_LABEL[n.channel.toLowerCase()] || n.channel;
    return { ok, text: `${label} ${ok ? "✓" : "✗"} ${n.name}${ok ? "" : n.error ? `: ${n.error}` : ""}` };
  });
}

export default function AlertsInbox({ alerts, onChange, seenLimit = 4, title = "Alerts" }: { alerts: Alert[]; onChange: () => void; seenLimit?: number; title?: string }) {
  const open = alerts.filter((a) => !a.acknowledged_at);
  const done = alerts.filter((a) => a.acknowledged_at).slice(0, seenLimit);
  return (
    <section className="card">
      <header className="flex items-center justify-between border-b border-zinc-100 px-5 py-4">
        <h2 className="flex items-center gap-2 text-[17px] font-bold tracking-tight text-ink">
          {title}
          {open.length > 0 && (
            <span className="rounded-md bg-zinc-100 px-1.5 py-px text-xs font-medium tabular-nums text-zinc-600">{open.length} open</span>
          )}
        </h2>
      </header>
      <ul className="divide-y divide-zinc-100">
        {open.length === 0 && done.length === 0 && <li className="px-5 py-6 text-center text-sm text-zinc-400">Nothing here.</li>}
        {[...open, ...done].map((a) => {
          const seen = !!a.acknowledged_at;
          const urgent = !seen && a.priority === "red";
          return (
            <li key={a.id} className={`relative px-5 py-3.5 transition-colors hover:bg-zinc-50/70 ${urgent ? "bg-red-50/60" : ""}`}>
              {urgent && <span className="absolute inset-y-2 left-0 w-1 rounded-r-full bg-red-500" />}
              <div className="flex items-center gap-2">
                <span className={`chip px-2 py-0.5 text-[10.5px] ${seen ? "bg-zinc-100 text-zinc-400" : PRIO_CHIP[a.priority]}`}>
                  <span className={`h-1.5 w-1.5 rounded-full ${seen ? "bg-zinc-300" : DOT[a.priority]}`} />{PRIO_LABEL[a.priority]}
                </span>
                <span className="text-xs text-zinc-400">{a.patient_name} · <span className="tabular-nums">{ago(a.created_at)}</span></span>
                <span className="ml-auto">
                  {seen ? (
                    <span className="inline-flex items-center gap-1 text-xs text-zinc-400"><Icon name="check" size={13} /> seen</span>
                  ) : (
                    <button onClick={() => ackAlert(a.id).then(onChange)} className="btn h-7 px-3 text-xs">Acknowledge</button>
                  )}
                </span>
              </div>
              <div className={`mt-1.5 ${seen ? "text-zinc-400" : ""}`}>
                <div className={`text-[13.5px] leading-snug ${seen ? "" : "text-zinc-800"}`}>{a.message}</div>
                {(a.notify_log || []).length > 0 && (
                  <div className="mt-0.5 text-xs">
                    {deliveryLine(a).map((d, i) => (
                      <span key={i} className={d.ok ? "text-zinc-500" : "text-red-600"}>{i > 0 && <span className="text-zinc-300"> · </span>}{d.text}</span>
                    ))}
                  </div>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

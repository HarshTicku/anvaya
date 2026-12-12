"use client";
import { ackAlert, type Alert } from "@/lib/api";
import Icon from "@/components/Icon";

const DOT: Record<string, string> = { red: "bg-red-500", high: "bg-amber-500", normal: "bg-zinc-300" };
const PRIO_LABEL: Record<string, string> = { red: "Urgent", high: "High", normal: "Info" };
const PRIO_TEXT: Record<string, string> = { red: "text-red-700", high: "text-amber-700", normal: "text-zinc-500" };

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

export default function AlertsInbox({ alerts, onChange }: { alerts: Alert[]; onChange: () => void }) {
  const open = alerts.filter((a) => !a.acknowledged_at);
  const done = alerts.filter((a) => a.acknowledged_at).slice(0, 4);
  return (
    <section className="card">
      <header className="flex items-center justify-between border-b border-zinc-100 px-5 py-3">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-zinc-900">
          Alerts
          {open.length > 0 && (
            <span className="rounded-md bg-zinc-100 px-1.5 py-px text-xs font-medium tabular-nums text-zinc-600">{open.length} open</span>
          )}
        </h2>
      </header>
      <ul className="divide-y divide-zinc-100">
        {open.length === 0 && <li className="px-5 py-3 text-sm text-zinc-500">No open alerts.</li>}
        {[...open, ...done].map((a) => {
          const seen = !!a.acknowledged_at;
          const urgent = !seen && a.priority === "red";
          return (
            <li key={a.id} className={`relative flex items-start gap-4 px-5 py-3 ${urgent ? "bg-red-50/60" : ""}`}>
              {urgent && <span className="absolute inset-y-0 left-0 w-0.5 bg-red-500" />}
              <div className={`flex w-16 shrink-0 items-center gap-1.5 pt-0.5 text-xs font-medium ${seen ? "text-zinc-400" : PRIO_TEXT[a.priority]}`}>
                <span className={`h-1.5 w-1.5 rounded-full ${seen ? "bg-zinc-300" : DOT[a.priority]}`} />
                {PRIO_LABEL[a.priority]}
              </div>
              <div className={`min-w-0 flex-1 ${seen ? "text-zinc-400" : ""}`}>
                <div className={`text-sm leading-snug ${seen ? "" : "text-zinc-900"}`}>{a.message}</div>
                <div className="mt-0.5 text-xs text-zinc-500">{a.patient_name} · <span className="tabular-nums">{ago(a.created_at)}</span></div>
                {(a.notify_log || []).length > 0 && (
                  <div className="mt-0.5 text-xs">
                    {deliveryLine(a).map((d, i) => (
                      <span key={i} className={d.ok ? "text-zinc-500" : "text-red-600"}>{i > 0 && <span className="text-zinc-300"> · </span>}{d.text}</span>
                    ))}
                  </div>
                )}
              </div>
              {seen ? (
                <span className="inline-flex shrink-0 items-center gap-1 pt-0.5 text-xs text-zinc-400"><Icon name="check" size={13} /> seen</span>
              ) : (
                <button onClick={() => ackAlert(a.id).then(onChange)} className="btn shrink-0">Acknowledge</button>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

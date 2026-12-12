"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import AlertsInbox, { ago } from "@/components/AlertsInbox";
import Icon from "@/components/Icon";
import InsightList from "@/components/InsightList";
import MedicineEditor from "@/components/MedicineEditor";
import StatusBadge, { REASON_LABEL } from "@/components/StatusBadge";
import SymptomTimeline from "@/components/SymptomTimeline";
import {
  getAlerts, getCalls, getInsights, getPatients, getTimeline, LANG_NAME, retryNow, ring,
  type Alert, type CallRow, type Insight, type Patient, type TimelineDay,
} from "@/lib/api";

const WHEN: Record<string, string> = { morning: "Morning", evening: "Evening" };

function nextCallLabel(n: Patient["next_call"]) {
  if (!n) return "—";
  const at = new Date(n.at);
  const today = new Date();
  const day = at.toDateString() === today.toDateString() ? "Today" : "Tomorrow";
  const t = at.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  return `${day} ${t}${n.kind === "retry" ? ` (retry #${n.attempt})` : ` · ${n.slot}`}`;
}

const OUTCOME: Record<string, string> = {
  completed: "completed", red_flag: "red flag", later: "asked to call later", no_response: "no response",
  no_answer: "not answered", hung_up: "hung up", concern_recorded: "patient called in", ringing: "ringing now…", superseded: "replaced by another call",
};
const OUTCOME_DOT: Record<string, string> = {
  completed: "bg-emerald-500", red_flag: "bg-red-500", concern_recorded: "bg-amber-500",
  no_answer: "bg-zinc-300", no_response: "bg-zinc-300", superseded: "bg-zinc-200", hung_up: "bg-zinc-300", later: "bg-zinc-300",
};

function BrowserIcon() {
  return (
    <svg width={14} height={14} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <rect x="3" y="4.5" width="18" height="13" rx="2" /><path d="M8 20.5h8M12 17.5v3" />
    </svg>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return <h3 className="label mb-2.5">{children}</h3>;
}

function PatientCard({ p, tick, onEdit }: { p: Patient; tick: number; onEdit: () => void }) {
  const [timeline, setTimeline] = useState<TimelineDay[]>([]);
  const [calls, setCalls] = useState<CallRow[]>([]);
  const [insights, setInsights] = useState<Insight[]>([]);
  const [rang, setRang] = useState(false);
  useEffect(() => {
    getTimeline(p.id).then(setTimeline).catch(() => {});
    getCalls(p.id).then(setCalls).catch(() => {});
    getInsights(p.id).then(setInsights).catch(() => {});
  }, [p.id, tick]);
  const cg = p.caregivers[0];
  const scheduled = calls.filter((c) => c.status === "scheduled");
  const recent = calls.filter((c) => c.status !== "scheduled").slice(0, 4);
  const slots = ["morning", "evening"].filter((s) => p.today.some((t) => t.slot === s));

  return (
    <section className="card">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-zinc-100 px-5 py-4">
        <div className="flex items-center gap-3.5">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-zinc-100 text-sm font-medium text-zinc-600">
            {p.name.split(" ").map((w) => w[0]).slice(0, 2).join("")}
          </span>
          <div>
            <h2 className="text-[17px] font-semibold tracking-tight text-zinc-900">{p.name}</h2>
            <div className="text-[13px] text-zinc-500">
              <span className="tabular-nums">{p.age}</span> · {p.city} · {LANG_NAME[p.language]} · {p.conditions.join(", ")}
              {cg && <span className="text-zinc-400"> · caregiver {cg.name} ({cg.relation}, {cg.city})</span>}
            </div>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={() => ring(p.id).then(() => setRang(true))} className="btn-primary">
            <Icon name="phone" size={14} />
            {rang ? (p.call_channel === "phone" ? "Calling their phone…" : "Ringing… (open their phone)") : "Ring now"}
          </button>
          <Link href={`/call/${p.id}`} className="btn">Their phone</Link>
          <button onClick={onEdit} className="btn">Schedule & medicines</button>
          <Link href={`/report/${p.id}`} className="btn">Doctor report</Link>
        </div>
      </div>

      <div className="grid gap-x-8 gap-y-3 border-b border-zinc-100 px-5 py-4 lg:grid-cols-[1fr_auto]">
        <div>
          <SectionTitle>Treatment</SectionTitle>
          <ul className="grid gap-x-6 gap-y-1.5 sm:grid-cols-2">
            {p.medicines.map((m) => (
              <li key={m.id} className="flex items-start gap-2 text-sm">
                <Icon name="pill" size={14} className="mt-0.5 shrink-0 text-zinc-300" />
                <div className="min-w-0">
                  <span className="font-medium text-zinc-900">{m.brand}</span>{" "}
                  <span className="text-zinc-500">{m.dose}</span>
                  <span className="text-zinc-400"> · for {m.purpose}</span>
                  <div className="text-xs text-zinc-500">
                    {m.times.map((t) => WHEN[t] || t).join(" + ")} · {m.look_en}
                  </div>
                </div>
              </li>
            ))}
          </ul>
          {p.notes && (
            <p className="mt-3 rounded-md bg-zinc-50 px-3 py-2 text-[13px] text-zinc-600">
              <span className="font-medium text-zinc-800">Doctor&apos;s instructions:</span> {p.notes}
            </p>
          )}
        </div>
        <div className="text-sm lg:min-w-[200px] lg:text-right">
          <SectionTitle>Next call</SectionTitle>
          <div className="flex items-center gap-1.5 font-medium tabular-nums text-zinc-900 lg:justify-end">
            {p.next_call && <span title={p.call_channel === "phone" ? "Real phone call" : "Browser phone"} className="text-zinc-400">{p.call_channel === "phone" ? <Icon name="phone" size={14} /> : <BrowserIcon />}</span>}
            {nextCallLabel(p.next_call)}
          </div>
          <div className="mt-0.5 text-xs text-zinc-500">
            Daily at <span className="tabular-nums">{p.call_times.morning}</span> and <span className="tabular-nums">{p.call_times.evening}</span>
          </div>
        </div>
      </div>

      {insights.length > 0 && (
        <div className="border-b border-zinc-100 px-5 py-4">
          <SectionTitle>Patterns to watch · last 14 days</SectionTitle>
          <InsightList items={insights} />
        </div>
      )}

      <div className="grid lg:grid-cols-2 lg:divide-x lg:divide-zinc-100">
        <div className="space-y-6 px-5 py-5">
          <div>
            <SectionTitle>Today</SectionTitle>
            {slots.length === 0 && <p className="text-sm text-zinc-400">No doses scheduled.</p>}
            <div className="space-y-3">
              {slots.map((slot) => (
                <div key={slot}>
                  <div className="mb-1 flex items-center gap-2 text-xs text-zinc-500">
                    <span className="capitalize">{slot}</span>
                    <span className="tabular-nums text-zinc-400">{p.call_times[slot]}</span>
                  </div>
                  <ul className="divide-y divide-zinc-100 rounded-lg border border-zinc-100">
                    {p.today.filter((t) => t.slot === slot).map((t) => (
                      <li key={`${t.medicine_id}${slot}`} className="flex items-center gap-3 px-3 py-2 text-sm">
                        <Icon name="pill" size={14} className="text-zinc-300" />
                        <span className="w-32 truncate font-medium text-zinc-800">{t.brand}</span>
                        <StatusBadge status={t.status} />
                        {t.reason && <span className="ml-auto text-[13px] text-zinc-500">{REASON_LABEL[t.reason] || t.reason}</span>}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>
          <div>
            <SectionTitle>Stock forecast</SectionTitle>
            <ul className="space-y-1.5">
              {p.forecast.map((f) => (
                <li key={f.medicine_id} className="flex items-center gap-2 text-sm">
                  {f.low ? <Icon name="alert" size={14} className="text-red-600" /> : <span className="grid w-3.5 place-items-center"><span className="h-1.5 w-1.5 rounded-full bg-zinc-300" /></span>}
                  <span className={f.low ? "font-medium text-red-700" : "text-zinc-700"}>
                    {f.brand} runs out in <span className="tabular-nums">{f.days_left}</span> day{f.days_left === 1 ? "" : "s"}
                  </span>
                  <span className="ml-auto text-xs tabular-nums text-zinc-400">{f.stock} left</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
        <div className="space-y-6 border-t border-zinc-100 px-5 py-5 lg:border-t-0">
          <div>
            <SectionTitle>Last 14 days</SectionTitle>
            <SymptomTimeline days={timeline} />
          </div>
          <div>
            <SectionTitle>Calls</SectionTitle>
            <ul className="space-y-1.5 text-sm">
              {scheduled.map((c) => (
                <li key={c.id} className="flex items-center gap-2 text-zinc-700">
                  <Icon name="refresh" size={14} className="text-zinc-400" />
                  <span>Retry #{c.attempt} ({c.slot}) at <span className="tabular-nums">{c.scheduled_at ? new Date(c.scheduled_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}</span></span>
                  <button onClick={() => retryNow(c.id).then(() => setRang(true))} className="btn ml-auto h-7 px-2.5 text-xs">Retry now</button>
                </li>
              ))}
              {recent.map((c) => (
                <li key={c.id} className="flex items-center gap-2 text-zinc-600">
                  <Icon name={c.direction === "inbound" ? "phone-in" : "phone"} size={14} className="text-zinc-400" />
                  <span className="text-zinc-800">{c.direction === "inbound" ? "Patient called" : <span className="capitalize">{c.slot} call</span>}</span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className={`h-1.5 w-1.5 rounded-full ${OUTCOME_DOT[c.outcome || ""] || "bg-zinc-300"}`} />
                    <span className={c.outcome === "red_flag" ? "text-red-700" : ""}>{OUTCOME[c.outcome || c.status] || c.outcome || c.status}</span>
                  </span>
                  {c.started_at && <span className="ml-auto text-xs tabular-nums text-zinc-400">{ago(c.started_at)}</span>}
                </li>
              ))}
              {scheduled.length === 0 && recent.length === 0 && <li className="text-zinc-400">No calls yet.</li>}
            </ul>
          </div>
        </div>
      </div>
    </section>
  );
}

export default function Dashboard() {
  const [patients, setPatients] = useState<Patient[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [editing, setEditing] = useState<Patient | null>(null);
  const [tick, setTick] = useState(0);
  // Set in the browser: the server pre-renders this page once at build time, so a date computed during
  // render would show the build day forever.
  const [todayLabel, setTodayLabel] = useState("");
  useEffect(() => {
    setTodayLabel(new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" }));
  }, []);
  const refresh = useCallback(() => {
    getPatients().then(setPatients).catch(() => {});
    getAlerts().then(setAlerts).catch(() => {});
    setTick((t) => t + 1);
  }, []);
  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 5000);
    return () => clearInterval(t);
  }, [refresh]);

  const urgent = alerts.find((a) => a.priority === "red" && !a.acknowledged_at);

  return (
    <div className="min-h-screen">
      <div className="border-b border-zinc-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-3">
          <Link href="/" className="flex items-center gap-2 text-sm font-semibold text-zinc-900">
            <span className="grid h-6 w-6 place-items-center rounded-md bg-zinc-900 text-[11px] text-white">A</span>
            Anvaya
          </Link>
          <div className="flex items-center gap-3 text-[13px] text-zinc-500">
            <span className="hidden items-center gap-1.5 sm:inline-flex">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> Live · updates every 5 s
            </span>
            <span className="hidden h-4 w-px bg-zinc-200 sm:block" />
            <span>Signed in as <span className="font-medium text-zinc-800">Rohan Sharma</span> (demo)</span>
          </div>
        </div>
      </div>

      <main className="mx-auto max-w-6xl px-5 py-8">
        <header className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-zinc-900">Family dashboard</h1>
            <p className="mt-1 h-5 text-sm text-zinc-500">{todayLabel}</p>
          </div>
        </header>

        {urgent && (
          <div role="alert" className="mt-6 flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3.5 text-red-900">
            <Icon name="alert" size={18} className="mt-0.5 text-red-600" />
            <div>
              <div className="text-sm font-semibold">Urgent · {urgent.patient_name}</div>
              <div className="mt-0.5 text-sm text-red-800">{urgent.message}</div>
            </div>
          </div>
        )}

        <div className="mt-6"><AlertsInbox alerts={alerts} onChange={refresh} /></div>
        <div className="mt-6 space-y-6">
          {patients.map((p) => <PatientCard key={p.id} p={p} tick={tick} onEdit={() => setEditing(p)} />)}
        </div>
      </main>
      {editing && <MedicineEditor patient={editing} onClose={(changed) => { setEditing(null); if (changed) refresh(); }} />}
    </div>
  );
}

"use client";
// Shared state for every page in the app shell: patients, alerts and the selected patient's history,
// refreshed every 5 s. The selected patient is remembered across pages (and reloads).
import { AnimatePresence } from "framer-motion";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import MedicineEditor from "@/components/MedicineEditor";
import Assistant, { type AssistantRequest } from "@/components/voice/Assistant";
import { ASK_ANVAYA } from "@/lib/features";
import {
  getAlerts, getCalls, getInsights, getPatients, getTimeline,
  type Alert, type CallRow, type Insight, type Patient, type TimelineDay,
} from "@/lib/api";

type Store = {
  patients: Patient[];
  alerts: Alert[];
  p: Patient | undefined;          // the selected patient
  setPid: (id: number) => void;
  timeline: TimelineDay[];
  calls: CallRow[];
  insights: Insight[];
  offline: boolean;
  loaded: boolean;
  refresh: () => void;
  edit: (p: Patient) => void;      // open the schedule & medicines editor
  ask: (r?: AssistantRequest) => void; // open "Ask Anvaya", the family's voice assistant (also ⌘K / Ctrl+K)
};

const Ctx = createContext<Store | null>(null);
const KEY = "anvaya.patient";

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [patients, setPatients] = useState<Patient[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [pid, setPidState] = useState<number | null>(null);
  const [timeline, setTimeline] = useState<TimelineDay[]>([]);
  const [calls, setCalls] = useState<CallRow[]>([]);
  const [insights, setInsights] = useState<Insight[]>([]);
  const [offline, setOffline] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [tick, setTick] = useState(0);
  const [editing, setEditing] = useState<Patient | null>(null);
  const [asking, setAsking] = useState<AssistantRequest | null>(null);
  const ask = useCallback((r: AssistantRequest = {}) => { if (ASK_ANVAYA) setAsking(r); }, []);

  useEffect(() => {
    if (!ASK_ANVAYA) return;
    const key = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setAsking((a) => a ?? {}); }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);

  useEffect(() => {
    const saved = Number(localStorage.getItem(KEY));
    if (saved) setPidState(saved);
  }, []);
  const setPid = useCallback((id: number) => { setPidState(id); localStorage.setItem(KEY, String(id)); }, []);

  // One poll at a time: while the backend wakes (or is slow) ticks would otherwise pile up and land out of order.
  // A refresh asked for during a poll (after an edit or an acknowledged alert) is not dropped: it runs once that
  // poll ends, because the poll in flight may have read the data from before the change.
  const polling = useRef(false);
  const again = useRef(false);
  const refresh = useCallback(function poll() {
    if (polling.current) { again.current = true; return; }
    polling.current = true;
    Promise.allSettled([
      getPatients().then((ps) => { setPatients(ps); setOffline(false); }).catch(() => setOffline(true)).finally(() => setLoaded(true)),
      getAlerts().then(setAlerts).catch(() => {}),
    ]).finally(() => {
      polling.current = false;
      if (again.current) { again.current = false; poll(); }
    });
    setTick((t) => t + 1);
  }, []);
  useEffect(() => {
    refresh();
    const t = setInterval(() => { if (!polling.current) refresh(); }, 5000);  // a busy poll skips the tick
    return () => clearInterval(t);
  }, [refresh]);

  const p = patients.find((x) => x.id === pid) ?? patients[0];
  useEffect(() => {
    if (!p) return;
    getTimeline(p.id).then(setTimeline).catch(() => {});
    getCalls(p.id).then(setCalls).catch(() => {});
    getInsights(p.id).then(setInsights).catch(() => {});
  }, [p?.id, tick]); // eslint-disable-line react-hooks/exhaustive-deps

  const value = useMemo<Store>(() => ({
    patients, alerts, p, setPid, timeline, calls, insights, offline, loaded, refresh, edit: setEditing, ask,
  }), [patients, alerts, p, setPid, timeline, calls, insights, offline, loaded, refresh, ask]);

  return (
    <Ctx.Provider value={value}>
      {children}
      {editing && <MedicineEditor patient={editing} onClose={(changed) => { setEditing(null); if (changed) refresh(); }} />}
      <AnimatePresence>
        {ASK_ANVAYA && asking && p && (
          <Assistant key="assistant" request={asking} patient={p} patients={patients} onPatient={setPid}
            onClose={() => setAsking(null)} onChanged={refresh} />
        )}
      </AnimatePresence>
    </Ctx.Provider>
  );
}

export function useApp(): Store {
  const s = useContext(Ctx);
  if (!s) throw new Error("useApp outside AppProvider");
  return s;
}

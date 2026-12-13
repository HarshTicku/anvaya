export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type Turn = {
  call_id: number; line: string; line_en: string; step: string; listen: boolean; ended: boolean; pause_ms?: number;
  language: string; audio_b64: string | null; tts_provider: string | null;
  patient_text: string | null; stt_provider: string | null; outcome: string | null;
};
export type Medicine = {
  id: number; brand: string; generic: string; purpose: string; dose: string; look_hi: string; look_ta: string;
  look_mr: string; look_en: string; looks?: Record<string, string>; times: string[]; stock: number; aliases: string[]; active: boolean;
};
export type Forecast = { medicine_id: number; brand: string; stock: number; days_left: number; runs_out_on: string | null; low: boolean };
export type TodayItem = { medicine_id: number; brand: string; slot: string; status: string; reason: string | null };
export type Patient = {
  id: number; name: string; honorific: string; language: string; city: string; age: number; phone: string; call_channel: "phone" | "browser" | null;
  conditions: string[]; call_times: Record<string, string>; limits: Record<string, number>;
  caregivers: { id: number; name: string; relation: string; city: string }[];
  medicines: Medicine[]; forecast: Forecast[]; today: TodayItem[]; unacked_alerts: number;
  notes: string | null;
  next_call: { slot: string; at: string; kind: "scheduled" | "retry"; attempt: number } | null;
};
export type Alert = {
  id: number; patient_id: number; patient_name: string | null; call_id: number | null; priority: "red" | "high" | "normal";
  type: string; message: string; created_at: string; acknowledged_at: string | null;
  notified_at: string | null;
  notify_log: { channel: string; name: string; status: string; error?: string }[];
};
export type CallRow = {
  id: number; direction: string; slot: string | null; status: string; attempt: number; scheduled_at: string | null;
  started_at: string | null; ended_at: string | null; outcome: string | null;
  transcript: { speaker: string; text: string; text_en: string | null }[];
};
export type TimelineDay = { date: string; symptoms: { name: string; kind: string; quote: string | null; quote_en: string | null }[]; doses: Record<string, number> };
export type Providers = { stt: string[]; tts: string; nlu: string };

// Plain reads give up after 15 s (a sleeping free-tier backend otherwise leaves the page hanging with no error).
// Writes, call turns and reads that synthesize speech on the server (acks, the voice summary) pass
// { slow: true } and keep no limit: speech and understanding can legitimately take a while.
const READ_TIMEOUT_MS = 15000;

async function j<T>(path: string, init?: RequestInit, opts?: { slow?: boolean }): Promise<T> {
  const isRead = !init?.method || init.method === "GET";
  const signal = init?.signal ?? (isRead && !opts?.slow && typeof AbortSignal !== "undefined" && "timeout" in AbortSignal
    ? AbortSignal.timeout(READ_TIMEOUT_MS) : undefined);
  const r = await fetch(API + path, { cache: "no-store", ...init, signal });
  if (!r.ok) {
    const err = new Error(`${r.status}`) as Error & { status?: number; detail?: string };
    err.status = r.status;
    try { err.detail = (await r.json()).detail; } catch {}
    throw err;
  }
  return r.json();
}
const post = <T,>(path: string, body?: unknown) =>
  j<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
const patch = <T,>(path: string, body: unknown) =>
  j<T>(path, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const getPatients = () => j<Patient[]>("/patients");
export const getPatient = (id: number) => j<Patient>(`/patients/${id}`);
export const patchPatient = (id: number, body: Partial<Pick<Patient, "call_times" | "limits" | "language" | "conditions" | "notes" | "phone" | "call_channel">>) => patch<Patient>(`/patients/${id}`, body);
export const getProviders = () => j<Providers>("/health/providers");
export const startCall = (patientId: number, direction: "outbound" | "inbound") =>
  post<{ call_id: number; turn: Turn }>("/calls", { patient_id: patientId, direction });
export const getIncoming = (patientId: number) => j<{ id: number; slot: string; attempt: number } | null>(`/patients/${patientId}/incoming`);
export const acceptCall = (id: number) => post<{ call_id: number; turn: Turn }>(`/calls/${id}/accept`);
export const declineCall = (id: number) => post(`/calls/${id}/decline`);
export const endCall = (id: number) => post(`/calls/${id}/end`);
// Sent as the page is being left: keepalive lets the request finish after the tab is gone.
export const abandonCall = (id: number) => fetch(`${API}/calls/${id}/end`, { method: "POST", keepalive: true }).catch(() => {});
export const ring = (patientId: number) => post(`/patients/${patientId}/ring`);
export const retryNow = (callId: number) => post(`/calls/${callId}/retry-now`);
export const getAlerts = () => j<Alert[]>("/alerts");
export const ackAlert = (id: number) => post(`/alerts/${id}/ack`);
export const getTimeline = (id: number, days = 14) => j<TimelineDay[]>(`/patients/${id}/timeline?days=${days}`);
export const getCalls = (id: number) => j<CallRow[]>(`/patients/${id}/calls`);
export const getReport = (id: number, days = 30) => j<Report>(`/patients/${id}/report?days=${days}`);
export const addMedicine = (pid: number, body: Partial<Medicine>) => post<Medicine>(`/patients/${pid}/medicines`, body);
export const patchMedicine = (id: number, body: Partial<Medicine>) => patch<Medicine>(`/medicines/${id}`, body);
export const deleteMedicine = (id: number) => j(`/medicines/${id}`, { method: "DELETE" });

export async function sendTurn(callId: number, p: { audio?: Blob; text?: string; sttProvider?: string; event?: string; speechScore?: number; amend?: boolean }) {
  const fd = new FormData();
  if (p.amend) fd.append("amend", "true"); // whole sentence: replaces the previous (half) answer
  if (p.speechScore !== undefined && p.speechScore >= 0) fd.append("speech_score", String(p.speechScore));
  if (p.audio) fd.append("audio", p.audio, "turn.wav");
  if (p.text !== undefined) fd.append("text", p.text);
  if (p.sttProvider) fd.append("stt_provider", p.sttProvider);
  fd.append("event", p.event || "speech");
  return j<Turn>(`/calls/${callId}/turn`, { method: "POST", body: fd });
}

export type Report = {
  patient: { id: number; name: string; age: number; city: string; language: string; conditions: string[]; notes: string | null; caregivers: string[] };
  period: { from: string; to: string };
  adherence: { medicine_id: number; brand: string; dose: string; purpose: string; scheduled: number; taken: number; partial: number; missed: number; unclear: number; pct: number }[];
  overall_pct: number;
  missed_reasons: Record<string, number>;
  symptoms: { name: string; count: number; first: string; last: string; trend: string }[];
  red_flags: { date: string; message: string; acknowledged_minutes: number | null }[];
  concerns: { date: string; quote: string | null; quote_en: string | null }[];
  wellbeing: { sleep_bad_days: number; appetite_bad_days: number };
  calls: { scheduled: number; completed: number };
  insights: Insight[];
  pill_counts: { date: string; brand: string; expected: number; reported: number; mismatch: "more_left" | "fewer_left" | null }[];
};
export type Insight = {
  kind: string; level: "watch" | "info"; title: string; detail: string; medicine_id: number | null; evidence: string[];
};
export const getInsights = (id: number) => j<Insight[]>(`/patients/${id}/insights`);

export type Language = {
  code: string; name: string; native: string; bcp47: string; voice_fallback: string | null;
  showcase: { greeting?: string; pill?: string; phrases?: { text: string; en: string; label?: string }[] };
  /** Text for the family dashboard; null where the dashboard isn't offered in this language. */
  assistant: { label: string; nothing: string; cancelled: string; undone: string; placeholder: string; suggestions: string[] } | null;
};
export const getLanguages = () => j<Language[]>("/languages");

export type Ack = { text: string; audio_b64: string | null; provider: string | null };
export const getAcks = (lang: string) => j<{ items: Ack[] }>(`/ack/${lang}`, undefined, { slow: true }).then((r) => r.items).catch(() => [] as Ack[]);


// ---------- Family voice assistant ----------
export type CareAction = {
  kind: "set_stock" | "add_stock" | "set_call_time" | "set_med_times" | "set_dose" | "add_medicine" | "remove_medicine"
    | "restore_medicine" | "set_limit" | "ring_now";
  medicine_id?: number; value?: number; slot?: "morning" | "evening"; time?: string; times?: ("morning" | "evening")[];
  dose?: string; name?: string; limit?: "sugar_min" | "sugar_max" | "bp_sys_min" | "bp_sys_max";
};
export type CareCard = { action: CareAction; title: string; before: string; after: string; warn?: string; say: string };
export type CareSummary = {
  text: string; lines: string[];
  facts: {
    period: "today" | "week" | "month"; taken?: number; total?: number; pending?: number; pct?: number; red_flags?: number;
    missed?: { brand: string; reason: string | null; count?: number }[];
    symptoms?: { name: string; count: number }[]; alerts_open?: number;
    low_stock?: { brand: string; days_left: number }[]; next_call?: { slot: string; at: string };
  };
};
export type AskOut = {
  heard: string; stt_provider: string; intent: "summary" | "change" | "confirm" | "cancel" | "unclear";
  reply: string; proposals: CareCard[]; summary?: CareSummary; audio_b64: string | null; tts_provider: string | null;
};
export type ApplyOut = { reply: string; done: CareCard[]; failed: string[]; undo: CareAction[]; audio_b64: string | null; patient: Patient };

export async function askAssistant(pid: number, p: { audio?: Blob; text?: string; lang: string }) {
  const fd = new FormData();
  if (p.audio) fd.append("audio", p.audio, "ask.wav");
  if (p.text !== undefined) fd.append("text", p.text);
  fd.append("lang", p.lang);
  return j<AskOut>(`/assistant/${pid}/ask`, { method: "POST", body: fd });
}
export const applyAssistant = (pid: number, actions: CareAction[], lang: string) =>
  post<ApplyOut>(`/assistant/${pid}/apply`, { actions, lang });
export const getVoiceSummary = (pid: number, period: "today" | "week" | "month", lang: string) =>
  j<{ summary: CareSummary; reply: string; audio_b64: string | null }>(`/assistant/${pid}/summary?period=${period}&lang=${lang}`, undefined, { slow: true });

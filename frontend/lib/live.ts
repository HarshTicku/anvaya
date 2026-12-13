import { API } from "./api";

export type LiveLine = { speaker: string; text: string; text_en: string | null };
export type LiveMed = { name: string; status: "taken" | "missed" | "pending" | "unclear" | string };
export type NotifyEntry = { channel: string; name?: string; status: string; error?: string };
export type Live = {
  patient: { name: string; language: string };
  call: { id: number; status: string; channel: string; step: string | null } | null;
  next_call: string | null;
  lines: LiveLine[];
  meds: LiveMed[];
  alert: { priority: string; message: string; notify_log: NotifyEntry[] } | null;
};

export async function getLive(pid: number): Promise<Live> {
  const r = await fetch(`${API}/patients/${pid}/live`, { cache: "no-store" });
  if (!r.ok) throw new Error(`live ${r.status}`);
  return r.json();
}

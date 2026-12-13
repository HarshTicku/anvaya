// Last-resort STT: the browser's own speech recognition (Chrome). Used when the server has no STT.
import { BCP47 } from "./api";

export function browserSttAvailable(): boolean {
  return typeof window !== "undefined" && !!((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition);
}

export function recognizeOnce(lang: string, timeoutMs = 8000): Promise<{ kind: "speech"; text: string } | { kind: "silence" }> {
  return new Promise((resolve) => {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) return resolve({ kind: "silence" });
    const rec = new SR();
    rec.lang = BCP47[lang] || "hi-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    let settled = false;
    const finish = (r: { kind: "speech"; text: string } | { kind: "silence" }) => {
      if (settled) return;
      settled = true;
      clearTimeout(t);
      try { rec.stop(); } catch {}
      resolve(r);
    };
    const t = setTimeout(() => finish({ kind: "silence" }), timeoutMs);
    rec.onresult = (e: any) => finish({ kind: "speech", text: e.results[0][0].transcript });
    rec.onerror = () => finish({ kind: "silence" });
    rec.onend = () => finish({ kind: "silence" });
    rec.start();
  });
}

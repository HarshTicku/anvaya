/**
 * Voice-to-voice call through the backend's /voice-live WebSocket (Gemini Live).
 * Mic: 16 kHz mono PCM16 in 100 ms chunks. Speaker: 24 kHz mono PCM16 from Gemini, queued gap-free.
 * The backend decides every line (the call engine); this file only moves audio and messages.
 */
import { API } from "./api";

export type LiveMsg =
  | { type: "call"; call_id: number; language: string }
  | { type: "line"; speaker: "anvaya" | "patient"; text: string; text_en?: string | null; provider?: string; someone_else?: boolean }
  | { type: "state"; mode: "speaking" | "listening" | "thinking" }
  | { type: "hearing"; text: string }
  | { type: "interrupted" }
  | { type: "ended" }
  | { type: "error"; error: string; detail?: string }
  | { type: "closed" };

export type LiveStart = { patientId?: number; callId?: number; direction?: "inbound" | "outbound" };

// Runs on the audio thread: average down to 16 kHz (a simple low-pass), convert to PCM16, post every 100 ms.
const WORKLET = `
class Pcm16k extends AudioWorkletProcessor {
  constructor() { super(); this.ratio = sampleRate / 16000; this.pos = 0; this.acc = 0; this.cnt = 0;
    this.out = new Int16Array(1600); this.n = 0; this.sum = 0; }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    for (let i = 0; i < ch.length; i++) {
      this.acc += ch[i]; this.cnt++; this.pos += 1;
      if (this.pos >= this.ratio) {
        this.pos -= this.ratio;
        const s = Math.max(-1, Math.min(1, this.acc / this.cnt)); this.acc = 0; this.cnt = 0;
        this.out[this.n++] = s < 0 ? s * 0x8000 : s * 0x7fff; this.sum += s * s;
        if (this.n === this.out.length) {
          this.port.postMessage({ pcm: this.out.buffer.slice(0), rms: Math.sqrt(this.sum / this.n) });
          this.n = 0; this.sum = 0;
        }
      }
    }
    return true;
  }
}
registerProcessor("pcm16k", Pcm16k);`;

export function liveVoiceUrl(p: LiveStart): string {
  const q = new URLSearchParams();
  if (p.callId != null) q.set("call_id", String(p.callId));
  if (p.patientId != null) q.set("patient_id", String(p.patientId));
  q.set("direction", p.direction || "inbound");
  return API.replace(/^http/, "ws") + "/voice-live?" + q.toString();
}

export class LiveVoiceCall {
  private ws: WebSocket | null = null;
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private playAt = 0;
  private sources = new Set<AudioBufferSourceNode>();
  private closed = false;

  constructor(private onMsg: (m: LiveMsg) => void, private onLevel: (v: number) => void = () => {}) {}

  async start(p: LiveStart): Promise<void> {
    // Browser-side help for a soft voice: automatic gain lifts it; echo cancellation keeps Anvaya's own voice
    // (on a speaker) from being heard as the patient; noise suppression cuts fans and traffic.
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
    const ctx = new AudioContext();
    this.ctx = ctx;
    await ctx.resume();
    const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
    await ctx.audioWorklet.addModule(url);
    URL.revokeObjectURL(url);
    const src = ctx.createMediaStreamSource(this.stream);
    const node = new AudioWorkletNode(ctx, "pcm16k");
    const mute = ctx.createGain();
    mute.gain.value = 0;                 // keeps the worklet pulled by the graph without playing the mic back
    src.connect(node).connect(mute).connect(ctx.destination);
    node.port.onmessage = (e: MessageEvent<{ pcm: ArrayBuffer; rms: number }>) => {
      this.onLevel(Math.min(1, e.data.rms * 6));
      if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(e.data.pcm);
    };

    const ws = new WebSocket(liveVoiceUrl(p));
    ws.binaryType = "arraybuffer";
    this.ws = ws;
    ws.onmessage = (e) => {
      if (typeof e.data !== "string") { this.play(e.data as ArrayBuffer); return; }
      const m = JSON.parse(e.data) as LiveMsg;
      if (m.type === "interrupted") this.flush();
      this.onMsg(m);
    };
    ws.onclose = () => { if (!this.closed) this.onMsg({ type: "closed" }); };
  }

  /** Milliseconds of Anvaya's voice still queued to play. */
  pendingMs(): number {
    return this.ctx ? Math.max(0, (this.playAt - this.ctx.currentTime) * 1000) : 0;
  }

  private play(buf: ArrayBuffer) {
    const ctx = this.ctx;
    if (!ctx || this.closed) return;
    const pcm = new Int16Array(buf);
    if (!pcm.length) return;
    const audio = ctx.createBuffer(1, pcm.length, 24000);
    const ch = audio.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 0x8000;
    const s = ctx.createBufferSource();
    s.buffer = audio;
    s.connect(ctx.destination);
    const at = Math.max(ctx.currentTime + 0.04, this.playAt);
    s.start(at);
    this.playAt = at + audio.duration;
    this.sources.add(s);
    s.onended = () => this.sources.delete(s);
  }

  /** She started talking over Anvaya: stop the voice at once. */
  flush() {
    this.sources.forEach((s) => { try { s.stop(); } catch { /* already stopped */ } });
    this.sources.clear();
    this.playAt = 0;
  }

  hangUp() {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify({ type: "hangup" }));
    this.close();
  }

  close() {
    if (this.closed) return;
    this.closed = true;
    this.flush();
    this.stream?.getTracks().forEach((t) => t.stop());
    this.ctx?.close().catch(() => {});
    try { this.ws?.close(); } catch { /* already closed */ }
  }
}

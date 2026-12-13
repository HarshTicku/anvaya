// Browser voice I/O: mic with noise suppression, neural speech detection (Silero VAD, so fans,
// clicks and coughs are ignored) with an energy fallback, barge-in, 16 kHz WAV encoding, and
// playback of server TTS (or browser speechSynthesis when the server has no voice).
import { BCP47 } from "./api";
import { pickVoice, speechChunks } from "./speechText";

export type ListenResult = { kind: "speech"; wav: Blob; ms: number; score: number } | { kind: "silence" } | { kind: "noisy" };

const FRAME_MS = 50;
const START_MS = 150;        // speech must last this long to count
const END_MS = 1000;         // fallback trailing quiet that ends a turn; each question sends its own (pause_ms)
const SILENCE_MS = 8000;     // nobody spoke
const RESUME_MS = 300;       // talking again this long (confirmed speech) while Anvaya prepares = same sentence
const MAX_UTTER_MS = 60000;  // a long answer is fine; only endless non-speech sound counts as a noisy room
const BARGE_MS = 400;        // real speech needed to interrupt Anvaya (noise never does)
// Loudness finds the sound; Silero decides whether it was speech. Silero needs a little context,
// so a single short word ("haan") peaks around 0.5 while fans/knocks stay under 0.2 — we judge a
// sound by its *peak* score, never by a few consecutive frames (that dropped short words).
const SPEECH_VERIFY = 0.35;  // peak score that makes a sound speech (measured: noise <=0.16, "haan" ~0.54)
const SPEECH_OFF = 0.35;     // after speech, score below this (with sound still loud) = talking stopped
const NOISE_GIVEUP_MS = 1200; // this long loud with no speech-like peak = steady noise (fan/TV hum): drop it
const BARGE_PEAK = 0.6;      // interrupting Anvaya needs a confident score (her voice may echo)
const PREROLL_MS = 800;       // audio kept from before speech is confirmed (Silero confirms ~200-300 ms late)

/** Detector decisions, only when window.__anvayaDebug is set (tests / troubleshooting). */
function vadLog(event: string, data: object) {
  // TEMP-LOG: always on for localhost
  if ((window as unknown as { __anvayaDebug?: boolean }).__anvayaDebug || location.hostname === "localhost") console.log(`[vad] ${event} ${JSON.stringify(data)}`);
}

export class VoiceIO {
  private ctx!: AudioContext;
  private stream!: MediaStream;
  private analyser!: AnalyserNode;
  private proc!: ScriptProcessorNode;
  private buf = new Float32Array(2048);
  private floor = 0.008;
  private recording = false;
  private chunks: Float32Array[] = [];
  private preroll: Float32Array[] = [];
  private audioEl: HTMLAudioElement | null = null;
  private speaking = false;
  private bargedIn = false;
  private levelCb: ((l: number) => void) | null = null;
  private timer: ReturnType<typeof setInterval> | null = null;
  private onFrame: ((rms: number) => void) | null = null;
  private vad: { destroy?: () => void; pause?: () => void } | null = null;
  private vadReady = false;
  private prob = 0; // latest Silero speech probability (0..1)
  private peak = 0; // highest probability since the current sound started (updated every Silero frame)
  private loudRun = 0;
  private lastUtter: Float32Array[] = []; // audio of the last finished sentence, kept to join a continuation // ms the mic has been continuously loud, tracked even while not listening
  level = 0;

  async init() {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
    this.ctx = new AudioContext();
    const src = this.ctx.createMediaStreamSource(this.stream);
    this.analyser = this.ctx.createAnalyser();
    this.analyser.fftSize = 2048;
    src.connect(this.analyser);
    this.proc = this.ctx.createScriptProcessor(4096, 1, 1);
    src.connect(this.proc);
    this.proc.connect(this.ctx.destination);
    const prerollFrames = Math.ceil((PREROLL_MS / 1000) * this.ctx.sampleRate / 4096);
    this.proc.onaudioprocess = (e) => {
      const d = new Float32Array(e.inputBuffer.getChannelData(0));
      if (this.recording) this.chunks.push(d);
      else {
        this.preroll.push(d);
        if (this.preroll.length > prerollFrames) this.preroll.shift();
      }
      e.outputBuffer.getChannelData(0).fill(0);
    };
    this.timer = setInterval(() => this.tick(), FRAME_MS);
    this.initVad(); // loads in the background; energy detection covers the first moments
  }

  /** Silero VAD on the same mic stream. If it can't load, we keep the energy detector. */
  private async initVad() {
    try {
      const { MicVAD } = await import("@ricky0123/vad-web");
      const vad = await MicVAD.new({
        model: "v5",
        baseAssetPath: "/vad/",
        onnxWASMBasePath: "/vad/",
        getStream: async () => this.stream,
        pauseStream: async () => {},
        resumeStream: async (st: MediaStream) => st,
        startOnLoad: true,
        onFrameProcessed: (p: { isSpeech: number }) => { this.prob = p.isSpeech; if (p.isSpeech > this.peak) this.peak = p.isSpeech; },
      });
      if (!this.stream?.active) { vad.destroy?.(); return; }
      this.vad = vad;
      this.vadReady = true;
      (window as unknown as { __anvayaVad?: boolean }).__anvayaVad = true; // test hook
    } catch (e) {
      console.warn("Silero VAD unavailable, using energy detection", e);
    }
  }

  /** Was the current sound speech? Without Silero we can only trust loudness. */
  private isSpeech(min = SPEECH_VERIFY) { return !this.vadReady || this.peak >= min; }

  onLevel(cb: (l: number) => void) { this.levelCb = cb; }

  private threshold() {
    const base = Math.max(this.floor * 3, 0.015);
    return this.speaking ? base * 2.5 : base; // stricter while Anvaya talks (speaker echo)
  }

  private tick() {
    this.analyser.getFloatTimeDomainData(this.buf);
    let s = 0;
    for (let i = 0; i < this.buf.length; i++) s += this.buf[i] * this.buf[i];
    const rms = Math.sqrt(s / this.buf.length);
    this.level = rms;
    if (rms < this.threshold() && !this.recording) this.floor = this.floor * 0.97 + rms * 0.03;
    this.levelCb?.(Math.min(1, rms / (this.threshold() * 3)));
    this.loudRun = rms > this.threshold() ? this.loudRun + FRAME_MS : 0;
    const w = window as unknown as { __anvayaDebug?: boolean; __anvayaTrace?: number[][] };
    if (w.__anvayaDebug) (w.__anvayaTrace ||= []).push([Math.round(rms * 1e4) / 1e4, Math.round(this.prob * 100) / 100, Math.round(this.threshold() * 1e4) / 1e4, Math.round(this.peak * 100) / 100]);
    this.onFrame?.(rms);
  }

  /** Play Anvaya's line. Resolves exactly once: when finished, or when the patient barges in.
   *  Barge-in only for server audio: browser speechSynthesis bypasses echo cancellation, so the
   *  mic would hear Anvaya herself. */
  play(audioB64: string | null, text: string, lang: string, opts: { bargeIn?: boolean } = {}): Promise<{ bargedIn: boolean }> {
    const allowBarge = opts.bargeIn !== false; // short acks ("Achha.") never start a recording
    this.bargedIn = false;
    this.speaking = true;
    let above = 0;
    let settled = false;
    return new Promise((resolve) => {
      const handler = (rms: number) => {
        if (rms > this.threshold()) above += FRAME_MS; else { above = 0; this.peak = 0; }
        if (above >= BARGE_MS && this.isSpeech(BARGE_PEAK) && !this.bargedIn) {
          this.bargedIn = true;
          this.startRecording();
          done();
          this.stopPlayback();
        }
      };
      const done = () => {
        if (settled) return; // late onerror/onend/AbortError after barge-in must not touch listen()
        settled = true;
        this.speaking = false;
        if (this.onFrame === handler) this.onFrame = null;
        resolve({ bargedIn: this.bargedIn });
      };
      if (audioB64) {
        if (allowBarge) this.onFrame = handler;
        const a = new Audio("data:audio/wav;base64," + audioB64);
        this.audioEl = a;
        a.onended = done;
        a.onerror = done;
        a.play().catch(done);
      } else if ("speechSynthesis" in window) {
        const parts = speechChunks(text); // one utterance per sentence, punctuation out (see speechText.ts)
        if (!parts.length) { done(); return; }
        const tag = BCP47[lang] || "hi-IN";
        const v = pickVoice(speechSynthesis.getVoices(), tag, lang);
        speechSynthesis.cancel();
        parts.forEach((p, i) => {
          const u = new SpeechSynthesisUtterance(p);
          u.lang = tag;
          if (v) u.voice = v;
          u.rate = 0.92;
          if (i === parts.length - 1) u.onend = done;
          u.onerror = done;
          speechSynthesis.speak(u);
        });
        // Safety net: some voices never fire onend
        setTimeout(done, Math.max(4000, text.length * 120));
      } else done();
    });
  }

  stopPlayback() {
    if (this.audioEl) { this.audioEl.pause(); this.audioEl = null; }
    if (typeof window !== "undefined" && "speechSynthesis" in window) speechSynthesis.cancel();
  }

  private startRecording() {
    this.chunks = [...this.preroll];
    this.preroll = [];
    this.recording = true;
  }

  /** Wait for one utterance. If the patient barged in, recording already started.
   *  Loudness opens a segment (so short words are never clipped); when it closes, the segment is
   *  sent only if Silero's peak score says it was speech — coughs, knocks and fans are dropped and
   *  we keep listening. */
  listen(endMs: number = END_MS): Promise<ListenResult> {
    return new Promise((resolve) => {
      let waited = 0, quiet = 0, utter = 0;
      let inSpeech = this.recording; // barge-in carried over
      // A word already under way when listening starts (patient answered over Anvaya's last
      // syllable) keeps its head start and its pre-roll audio; otherwise drop Anvaya's own tail.
      let above = inSpeech ? 0 : this.loudRun;
      if (!inSpeech && above === 0) { this.preroll = []; this.peak = 0; }
      const w = window as unknown as { __anvayaListening?: boolean };
      w.__anvayaListening = true; // test hook: E2E waits on this before "speaking"
      const finish = (r: ListenResult) => { w.__anvayaListening = false; this.onFrame = null; this.recording = false; resolve(r); };
      const drop = () => { inSpeech = false; this.recording = false; this.chunks = []; this.preroll = []; utter = 0; quiet = 0; above = 0; this.peak = 0; };
      this.onFrame = (rms) => {
        waited += FRAME_MS;
        const loud = rms > this.threshold();
        if (!inSpeech) {
          if (loud) above += FRAME_MS; else { above = 0; this.peak = 0; }
          if (above >= START_MS) { inSpeech = true; this.startRecording(); vadLog("start", { peak: this.peak, prob: this.prob }); }
          else if (waited >= SILENCE_MS) finish({ kind: "silence" });
          return;
        }
        utter += FRAME_MS;
        // talking stopped: room went quiet, or Silero says speech ended while noise carries on
        const stopped = !loud || (this.vadReady && this.peak >= SPEECH_VERIFY && this.prob < SPEECH_OFF);
        quiet = stopped ? quiet + FRAME_MS : 0;
        if (quiet >= endMs) {
          vadLog(this.isSpeech() ? "send" : "drop-blip", { peak: this.peak, prob: this.prob, utter, ready: this.vadReady });
          if (this.isSpeech()) finish({ kind: "speech", wav: this.encodeWav(), ms: utter - quiet, score: this.vadReady ? this.peak : -1 });
          else drop(); // cough / knock / click: ignore, keep listening
        } else if (this.vadReady && !this.isSpeech() && utter >= NOISE_GIVEUP_MS) { vadLog("drop-noise", { peak: this.peak, utter }); drop(); } // steady fan / hum
        else if (utter >= MAX_UTTER_MS) {
          // a very long answer that was real speech is still an answer — never cut it off as "noise"
          if (this.isSpeech()) finish({ kind: "speech", wav: this.encodeWav(), ms: utter, score: this.vadReady ? this.peak : -1 });
          else finish({ kind: "noisy" });
        }
      };
    });
  }

  /** While Anvaya prepares her reply, keep listening. If the patient carries on talking, start recording
   *  again ON TOP of their last sentence and resolve, so the caller can drop the reply and send it whole. */
  watchResume(): { resumed: Promise<void>; didResume: () => boolean; stop: () => void } {
    let above = 0;
    let done = false;
    this.peak = 0;
    let resolveFn: () => void = () => {};
    const resumed = new Promise<void>((res) => { resolveFn = res; });
    const handler = (rms: number) => {
      if (rms > this.threshold()) above += FRAME_MS; else { above = 0; this.peak = 0; }
      if (above >= RESUME_MS && this.isSpeech()) {
        done = true;
        this.chunks = [...this.lastUtter, ...this.preroll];
        this.preroll = [];
        this.recording = true;
        if (this.onFrame === handler) this.onFrame = null;
        vadLog("resume", { peak: this.peak });
        resolveFn();
      }
    };
    this.onFrame = handler;
    return {
      resumed,
      didResume: () => done,
      stop: () => { if (this.onFrame === handler) this.onFrame = null; },
    };
  }

  cancelListen() { this.onFrame = null; this.recording = false; }

  private encodeWav(): Blob {
    const total = this.chunks.reduce((n, c) => n + c.length, 0);
    const pcm = new Float32Array(total);
    let o = 0;
    for (const c of this.chunks) { pcm.set(c, o); o += c.length; }
    this.lastUtter = this.chunks;
    this.chunks = [];
    const ratio = this.ctx.sampleRate / 16000;
    const outLen = Math.floor(pcm.length / ratio);
    const view = new DataView(new ArrayBuffer(44 + outLen * 2));
    const w = (off: number, s: string) => { for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i)); };
    w(0, "RIFF"); view.setUint32(4, 36 + outLen * 2, true); w(8, "WAVE"); w(12, "fmt ");
    view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
    view.setUint32(24, 16000, true); view.setUint32(28, 32000, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
    w(36, "data"); view.setUint32(40, outLen * 2, true);
    for (let i = 0; i < outLen; i++) {
      const start = Math.floor(i * ratio), end = Math.min(pcm.length, Math.floor((i + 1) * ratio));
      let acc = 0;
      for (let k = start; k < end; k++) acc += pcm[k];
      const v = Math.max(-1, Math.min(1, acc / Math.max(1, end - start)));
      view.setInt16(44 + i * 2, v < 0 ? v * 0x8000 : v * 0x7fff, true);
    }
    return new Blob([view], { type: "audio/wav" });
  }

  close() {
    this.stopPlayback();
    this.cancelListen();
    if (this.timer) clearInterval(this.timer);
    try { this.vad?.destroy?.(); } catch { /* already gone */ }
    this.vad = null; this.vadReady = false;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.ctx?.close().catch(() => {});
  }
}

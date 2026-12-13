"""Server-side listening for phone calls: a pure, clock-free port of frontend/lib/audio.ts.

Loudness (frame RMS) opens a segment, the speech score (Silero) decides whether it was speech by its
*peak*, END_MS of quiet ends the turn. Time advances only through `feed(..., ms)`, so tests are exact.
Audio is 8 kHz 16-bit mono PCM.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from ..config import settings


@dataclass
class Utterance:
    pcm: bytes      # preroll + speech + trailing quiet (8 kHz, 16-bit)
    ms: int         # speech duration (without preroll and trailing quiet); used for the "ack only if >= 600 ms" rule
    peak: float     # highest speech score of the segment


@dataclass
class Silence:
    pass


@dataclass
class Noisy:
    pass


@dataclass
class BargeIn:
    pass


@dataclass
class Resume:
    pass


ListenEvent = Utterance | Silence | Noisy | BargeIn | Resume

_CONSTANTS = ("start_ms", "end_ms", "silence_ms", "resume_ms", "max_utter_ms", "barge_ms",
              "speech_verify", "speech_off", "barge_peak", "noise_giveup_ms", "preroll_ms")


class Listener:
    def __init__(self, scorer: Callable[[bytes], float], barge_in: bool = True, **overrides: float):
        self.scorer = scorer
        self.barge_in = barge_in
        for name in _CONSTANTS:
            setattr(self, name, float(overrides.pop(name, getattr(settings, f"listen_{name}"))))
        if overrides:
            raise TypeError(f"unknown listener settings: {', '.join(overrides)}")
        self.reset()

    # ---- state ----
    def reset(self) -> None:
        """Forget everything (new call, or the patient hung up)."""
        self.speaking = False
        self.preparing = False
        self.floor = 0.008          # adaptive noise floor (RMS, 0..1)
        self.in_seg = False         # a segment (candidate utterance) is open
        self.chunks: list[bytes] = []
        self.preroll: list[tuple[bytes, int]] = []
        self.preroll_len = 0
        self.above = 0              # ms of consecutive loudness before a segment/barge/resume decision
        self.utter = 0              # ms since the segment opened (including the loud run that opened it)
        self.quiet = 0              # ms of trailing quiet
        self.waited = 0             # ms of listening with no segment (SILENCE_MS timer)
        self.loud_run = 0           # ms the mic has been continuously loud (tracked even when not listening)
        self.peak = 0.0
        self.prob = 0.0

    def set_speaking(self, speaking: bool) -> None:
        """Anvaya starts/stops playing a line. Stopping begins a fresh listen: the SILENCE timer restarts and
        her own tail is dropped, unless the patient is already mid-word."""
        if speaking == self.speaking:
            return
        self.speaking = speaking
        self.above = 0
        if speaking:
            if self.in_seg:
                self._drop()
            return
        if self.in_seg:
            return  # barge-in carried over
        self.waited = 0
        self.above = self.loud_run
        if self.above == 0:
            self._clear_preroll()
            self.peak = 0.0

    def set_preparing(self, preparing: bool) -> None:
        """Anvaya is preparing a reply: confirmed speech of RESUME_MS emits Resume, and no silence timing runs."""
        if preparing == self.preparing:
            return
        self.preparing = preparing
        self.above = 0
        if preparing:
            self.peak = 0.0
        else:
            self.waited = 0  # listening again after an empty reply starts a fresh silence timer

    # ---- helpers ----
    def _clear_preroll(self) -> None:
        self.preroll, self.preroll_len = [], 0

    def _drop(self) -> None:
        self.in_seg = False
        self.chunks = []
        self._clear_preroll()
        self.utter = self.quiet = self.above = 0
        self.peak = 0.0

    def _open(self, utter: int) -> None:
        self.in_seg = True
        self.chunks = [f for f, _ in self.preroll]
        self._clear_preroll()
        self.utter = utter
        self.quiet = 0
        self.above = 0

    def _threshold(self) -> float:
        base = max(self.floor * 3, 0.015)
        return base * 2.5 if self.speaking else base  # stricter while Anvaya talks (echo)

    def _is_speech(self, minimum: float | None = None) -> bool:
        return self.peak >= (self.speech_verify if minimum is None else minimum)

    def _finish(self, ms: int) -> Utterance:
        ev = Utterance(pcm=b"".join(self.chunks), ms=int(ms), peak=self.peak)
        self._drop()
        self.waited = 0
        return ev

    # ---- main entry ----
    def feed(self, frame_pcm16: bytes, ms: int = 20) -> list[ListenEvent]:
        samples = np.frombuffer(frame_pcm16[: len(frame_pcm16) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(samples * samples))) if samples.size else 0.0
        self.prob = float(self.scorer(frame_pcm16))  # every frame, so a stateful scorer sees continuous audio
        self.peak = max(self.peak, self.prob)
        thr = self._threshold()
        loud = rms > thr
        if rms < thr and not self.in_seg:  # same smoothing as audio.ts (0.97 per 50 ms)
            a = 1 - 0.97 ** (ms / 50)
            self.floor = self.floor * (1 - a) + rms * a
        self.loud_run = self.loud_run + ms if loud else 0

        if self.in_seg:
            self.chunks.append(frame_pcm16)
        else:
            self.preroll.append((frame_pcm16, ms))
            self.preroll_len += ms
            while len(self.preroll) > 1 and self.preroll_len - self.preroll[0][1] >= self.preroll_ms:
                self.preroll_len -= self.preroll.pop(0)[1]

        if self.in_seg:
            return self._in_segment(loud, ms)
        if self.speaking:
            return self._while_speaking(loud, ms)
        if self.preparing:
            return self._while_preparing(loud, ms)
        return self._idle(loud, ms)

    # ---- modes ----
    def _count_loud(self, loud: bool, ms: int) -> None:
        if loud:
            self.above += ms
        else:
            self.above = 0
            self.peak = 0.0

    def _while_speaking(self, loud: bool, ms: int) -> list[ListenEvent]:
        if not self.barge_in:
            return []
        self._count_loud(loud, ms)
        if self.above >= self.barge_ms and self._is_speech(self.barge_peak):
            self.speaking = False
            self.waited = 0
            self._open(self.above)
            return [BargeIn()]
        return []

    def _while_preparing(self, loud: bool, ms: int) -> list[ListenEvent]:
        self._count_loud(loud, ms)
        if self.above >= self.resume_ms and self._is_speech():
            self.waited = 0
            self._open(self.above)
            return [Resume()]
        return []

    def _idle(self, loud: bool, ms: int) -> list[ListenEvent]:
        self.waited += ms
        self._count_loud(loud, ms)
        if self.above >= self.start_ms:
            self._open(self.above)
            return []
        if self.waited >= self.silence_ms:
            self.waited = 0
            return [Silence()]
        return []

    def _in_segment(self, loud: bool, ms: int) -> list[ListenEvent]:
        self.utter += ms
        # talking stopped: the room went quiet, or the scorer says speech ended while noise carries on
        stopped = (not loud) or (self._is_speech() and self.prob < self.speech_off)
        self.quiet = self.quiet + ms if stopped else 0
        if self.quiet >= self.end_ms:
            if self._is_speech():
                return [self._finish(self.utter - self.quiet)]
            self._drop()  # cough / knock / click: ignore, keep listening
            return []
        if not self._is_speech() and self.utter >= self.noise_giveup_ms:
            self._drop()  # steady fan / hum
            return []
        if self.utter >= self.max_utter_ms:
            # a very long answer that was real speech is still an answer; only endless non-speech is "noisy"
            if self._is_speech():
                return [self._finish(self.utter)]
            self._drop()
            self.waited = 0
            return [Noisy()]
        return []

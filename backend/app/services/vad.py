"""Silero VAD v5 at 8 kHz for phone audio (onnxruntime), with an energy fallback."""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

log = logging.getLogger("anvaya.vad")

MODEL = Path(__file__).resolve().parent.parent / "assets" / "silero_vad_v5.onnx"
SR = 8000
WINDOW = 256    # samples per inference at 8 kHz
CONTEXT = 32    # samples of the previous window prepended to each input (model expects 288)


class SileroVAD:
    """score(pcm16 @ 8 kHz) -> speech probability 0..1 (max over the 256-sample windows completed by this chunk;
    the last score again while a window is still filling). State and leftover samples carry across calls."""

    def __init__(self, model_path: str | Path = MODEL):
        self.session = None
        try:
            import onnxruntime as ort
            opts = ort.SessionOptions()
            opts.inter_op_num_threads = 1
            opts.intra_op_num_threads = 1
            self.session = ort.InferenceSession(str(model_path), sess_options=opts, providers=["CPUExecutionProvider"])
        except Exception as e:  # noqa: BLE001 - any load failure means "use the energy score"
            log.warning("Silero VAD unavailable (%s); using energy score", e)
        self.reset()

    @property
    def neural(self) -> bool:
        return self.session is not None

    def reset(self) -> None:
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros((1, CONTEXT), dtype=np.float32)
        self._pending = np.zeros(0, dtype=np.float32)
        self._last = 0.0

    def score(self, pcm16_8k: bytes) -> float:
        x = np.frombuffer(pcm16_8k[: len(pcm16_8k) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0
        if self.session is None:
            return self._energy(x)
        buf = np.concatenate([self._pending, x])
        scores = []
        n = 0
        try:
            while len(buf) - n >= WINDOW:
                win = buf[n:n + WINDOW][None, :]
                inp = np.concatenate([self._context, win], axis=1)
                out, self._state = self.session.run(
                    None, {"input": inp, "state": self._state, "sr": np.array(SR, dtype=np.int64)})
                self._context = inp[:, -CONTEXT:]
                scores.append(float(out[0][0]))
                n += WINDOW
        except Exception as e:  # noqa: BLE001
            log.warning("Silero VAD failed (%s); using energy score", e)
            self.session = None
            return self._energy(x)
        self._pending = buf[n:]
        if scores:
            self._last = max(scores)
        return self._last

    @staticmethod
    def _energy(x: np.ndarray) -> float:
        """Fallback: loudness only (RMS 0.1 -> 1.0). Fans count as speech here, as without Silero in the browser."""
        if not x.size:
            return 0.0
        return float(min(1.0, np.sqrt(np.mean(x * x)) * 10))

import base64
import io
import wave

import pytest

from app.config import settings
from app.providers import ProviderError, speech


def _wav(seconds: float, rate: int = 16000) -> bytes:
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"\x01\x00" * int(rate * seconds))
    return b.getvalue()


def _dur(b64: str) -> float:
    with wave.open(io.BytesIO(base64.b64decode(b64))) as w:
        return w.getnframes() / w.getframerate()


@pytest.fixture
def fake(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "audio_dir", str(tmp_path))
    monkeypatch.setattr(settings, "tts_providers", "sarvam,openai")
    said = {"sarvam": [], "openai": []}
    fail = set()

    def mod(name):
        class M:
            @staticmethod
            def available():
                return True

            @staticmethod
            def voice_id(lang):
                return "v1"

            @staticmethod
            def tts(text, lang):
                said[name].append(text)
                if (name, text) in fail:
                    raise ProviderError("down")
                return _wav(0.5)
        return M
    monkeypatch.setitem(speech.MODULES, "sarvam", mod("sarvam"))
    monkeypatch.setitem(speech.MODULES, "openai", mod("openai"))
    monkeypatch.setattr(speech, "_tts_ok", lambda n: True)
    return said, fail


def test_sentences_split_on_full_stop_question_and_danda():
    assert speech.sentences("Achha. Metformin, safed goli, le li?") == ["Achha.", "Metformin, safed goli, le li?"]
    assert speech.sentences("ठीक है। दवा ली?") == ["ठीक है।", "दवा ली?"]
    assert speech.sentences("Haan, theek hai") == ["Haan, theek hai"]


def test_a_reply_made_of_known_sentences_needs_no_new_tts(fake):
    said, _ = fake
    speech.tts("Metformin, safed goli, le li?", "hi")  # the question was said before (cached)
    said["sarvam"].clear()
    b64, name = speech.tts("Achha, theek hai. Metformin, safed goli, le li?", "hi")
    assert said["sarvam"] == ["Achha, theek hai."] and name == "sarvam"  # only the new sentence is voiced
    assert abs(_dur(b64) - (0.5 + speech.SENTENCE_GAP_S + 0.5)) < 0.01  # one WAV, both pieces + a pause


def test_whole_line_cached_is_served_without_splitting(fake):
    said, _ = fake
    speech.tts("Ek. Do.", "hi")
    said["sarvam"].clear()
    speech.tts("Ek. Do.", "hi")
    assert said["sarvam"] == []


def test_phone_format_joins_mu_law_with_silence(fake):
    b64, _ = speech.tts("Ek. Do.", "hi", fmt="ulaw8k")
    raw = base64.b64decode(b64)
    assert len(raw) == int(8000 * 0.5) * 2 + int(8000 * speech.SENTENCE_GAP_S)


def test_one_piece_failing_on_sarvam_is_not_mixed_with_another_voice(fake):
    said, fail = fake
    fail.add(("sarvam", "Do."))
    b64, name = speech.tts("Ek. Do.", "hi")
    # never Sarvam + OpenAI glued together: Sarvam is retried for the whole line
    assert name == "sarvam" and abs(_dur(b64) - 0.5) < 0.01


def test_each_voiced_piece_shows_in_the_turn_timing(fake):
    from app.services import timing
    tm = timing.start()
    try:
        speech.tts("Ek. Do. Teen.", "hi")
    finally:
        timing.stop()
    assert sum(c.startswith("tts:sarvam=") for c in tm["calls"]) == 3

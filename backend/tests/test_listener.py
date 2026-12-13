"""Server-side listener: pure, clock-free port of frontend/lib/audio.ts (scripted scorer, 20 ms frames)."""
import math
import struct

from app.services.listener import BargeIn, Listener, Noisy, Resume, Silence, Utterance

FRAME = 20
N = 160  # samples per 20 ms at 8 kHz


def _tone(amp=9000):
    return struct.pack(f"<{N}h", *[int(amp * math.sin(2 * math.pi * 300 * i / 8000)) for i in range(N)])


LOUD, QUIET = _tone(), bytes(N * 2)


class Script:
    """Fake scorer: returns the score set for the next frame (default 0)."""
    def __init__(self):
        self.score = 0.0

    def __call__(self, pcm: bytes) -> float:
        return self.score


def run(lst, sc, parts, events=None):
    """parts: (ms, loud, score) segments; returns every emitted event."""
    out = [] if events is None else events
    for ms, loud, score in parts:
        sc.score = score
        for _ in range(ms // FRAME):
            out += lst.feed(LOUD if loud else QUIET, FRAME)
    return out


def make(barge_in=True, **kw):
    sc = Script()
    return Listener(sc, barge_in=barge_in, **kw), sc


def test_short_haan_is_an_utterance():
    lst, sc = make()
    ev = run(lst, sc, [(300, True, 0.54), (1500, False, 0.0)])
    assert len(ev) == 1 and isinstance(ev[0], Utterance)
    assert 280 <= ev[0].ms <= 340 and ev[0].peak == 0.54
    assert len(ev[0].pcm) >= 300 * 16  # 8 kHz 16-bit = 16 bytes/ms


def test_pause_under_end_ms_is_one_utterance():
    lst, sc = make()
    ev = run(lst, sc, [(400, True, 0.6), (1000, False, 0.0), (400, True, 0.6), (1500, False, 0.0)])
    assert [type(e) for e in ev] == [Utterance]
    assert ev[0].ms >= 800


def test_fan_noise_is_dropped():
    lst, sc = make()
    ev = run(lst, sc, [(3000, True, 0.15)])
    assert ev == []  # no Utterance, no Noisy


def test_eight_seconds_of_nothing_is_silence():
    lst, sc = make()
    ev = run(lst, sc, [(7900, False, 0.0)])
    assert ev == []
    ev = run(lst, sc, [(200, False, 0.0)])
    assert [type(e) for e in ev] == [Silence]


def test_echo_does_not_barge_in():
    lst, sc = make()
    lst.set_speaking(True)
    assert run(lst, sc, [(1000, True, 0.5)]) == []
    # short real speech is also not enough
    lst2, sc2 = make()
    lst2.set_speaking(True)
    assert run(lst2, sc2, [(300, True, 0.9), (200, False, 0.0)]) == []


def test_real_speech_barges_in():
    lst, sc = make()
    lst.set_speaking(True)
    ev = run(lst, sc, [(400, True, 0.7)])
    assert [type(e) for e in ev] == [BargeIn]
    # the interrupting speech becomes the utterance
    ev = run(lst, sc, [(400, True, 0.7), (1500, False, 0.0)])
    assert [type(e) for e in ev] == [Utterance]
    off, sc3 = make(barge_in=False)
    off.set_speaking(True)
    assert run(off, sc3, [(2000, True, 0.9)]) == []


def test_resume_while_preparing():
    lst, sc = make()
    lst.set_preparing(True)
    ev = run(lst, sc, [(300, True, 0.6)])
    assert [type(e) for e in ev] == [Resume]
    ev = run(lst, sc, [(200, True, 0.6), (1500, False, 0.0)])
    assert [type(e) for e in ev] == [Utterance]


def test_noise_while_preparing_is_not_resume():
    lst, sc = make()
    lst.set_preparing(True)
    assert run(lst, sc, [(2000, True, 0.15)]) == []


def test_no_silence_while_preparing_or_speaking_and_reset_after_hangup():
    lst, sc = make()
    lst.set_preparing(True)
    assert run(lst, sc, [(12000, False, 0.0)]) == []
    lst.set_speaking(True)
    assert run(lst, sc, [(12000, False, 0.0)]) == []
    # hang-up mid-turn: reset drops everything, nothing leaks afterwards
    lst.reset()
    assert run(lst, sc, [(1500, False, 0.0)]) == []


def test_reset_drops_open_segment():
    lst, sc = make()
    run(lst, sc, [(500, True, 0.7)])
    lst.reset()
    assert run(lst, sc, [(1600, False, 0.0)]) == []


def test_noisy_when_nonspeech_sound_never_ends():
    lst, sc = make(noise_giveup_ms=10**9, max_utter_ms=2000)
    ev = run(lst, sc, [(2500, True, 0.1)])
    assert [type(e) for e in ev] == [Noisy]


def test_long_real_speech_is_never_noisy():
    lst, sc = make(max_utter_ms=2000)
    ev = run(lst, sc, [(2500, True, 0.6)])
    assert [type(e) for e in ev] == [Utterance] and ev[0].ms >= 2000


def test_preroll_is_kept_before_the_segment():
    lst, sc = make()
    ev = run(lst, sc, [(1000, False, 0.0), (400, True, 0.6), (1500, False, 0.0)])
    assert len(ev) == 1
    # >= 400 ms of speech + ~800 ms preroll + trailing quiet
    assert len(ev[0].pcm) >= (400 + 700) * 16

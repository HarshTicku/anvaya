# Turn latency: where a turn's time goes

Every `/calls/{id}/turn` response (and every phone turn, with `TURN_LOG=1`) now carries `timings`:
`stt`, `understand`, `tts`, `total` (server ms), `db_ms` / `db_n` (database time / query count) and
`calls` (each AI request in order, e.g. `stt:sarvam=548`, `nlu:gpt-5.4-mini=1304`, `tts:sarvam=1873`).

## Measured 13 Dec 2026, deployed (Render free, Oregon) — 2 full check-ins, 10 answer turns

From the moment the patient stops talking:

| Step | Time | Notes |
|---|---|---|
| End-of-speech wait | 1.5 s | `listen_end_ms` / `END_MS`, deliberate (elders pause mid-sentence) |
| Speech-to-text (Sarvam saaras) | 0.48–0.69 s | plus ~0.15 s saving audio and loading hints |
| Understanding (OpenAI) | 1.3–1.6 s | `gpt-5.4-mini` answered in 0.95–1.3 s, *faster* than nano (1.3–1.6 s) |
| Rest of the engine | ~0.7 s | mostly database |
| Database | 0.65–0.86 s / turn | 8–11 queries, ~80 ms each: Supabase is not next to Render |
| Voice, cached line | ~0 ms | fixed lines are pre-generated at startup |
| Voice, new line (Sarvam bulbul) | 1.9–2.1 s | ~1 turn in 5 |
| **Server total** | **2.8–3.2 s** (4.7–5.1 s with a new voice line) | |
| Browser network (upload WAV, download 90–350 KB WAV) | 0.5–1.2 s | browser only; the phone streams audio |

So a browser turn answers ~4.5–5 s after the patient stops; a phone turn skips the WAV
upload/download but adds Twilio's media path (~0.2–0.5 s).

## Changes made

1. The stronger OpenAI model used to be asked only *after* nano was unsure (+1.2–1.5 s, sometimes Gemini too:
   2.7–4 s total). Now nano and mini are asked together and the first confident answer wins.

## Next, by expected saving

1. **Database next to Render** (~0.6 s/turn): move Supabase to Render's region (or Render to Supabase's), or cut queries.
2. **New voice lines** (~2 s on 1 turn in 5): cache per sentence so a reply made of known sentences needs no fresh TTS;
   or Sarvam streaming TTS.
3. **End-of-speech wait** 1.5 s → ~1.0 s (~0.5 s/turn): the amend path already catches a patient who carries on.
   Needs a real elderly-speaker test.
4. **Smaller browser audio** (~0.3 s): send 16 kHz mono or compressed audio instead of 22–24 kHz WAV.

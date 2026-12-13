# Anvaya — a voice-first companion for patients on long-term treatment

**Live demo:** https://anvaya-amber.vercel.app (dashboard: `/dashboard`) · API: https://anvaya-api-z95i.onrender.com/health/providers
Hosted on Vercel (frontend) + Render (FastAPI, Docker) + Supabase Postgres. The API is on Render's free tier, so the
first request after ~15 idle minutes can take ~50 s while it wakes. Use Chrome and allow the microphone.

Anvaya **calls elderly patients in their own language** (Hindi, Tamil, Marathi, English), checks each medicine
**by name and appearance** ("Metformin, safed gol goli, le li?"), records why doses were missed, symptoms,
sleep and appetite, and pill stock, and **alerts their family the same day**. Before an appointment it produces a
one-page **doctor report**. Patients only speak: no app, no typing. The call rings a real phone through Twilio, or
runs in the browser when Twilio is not set up.

> Built for the Scaler × Wispr Flow hackathon — *Build for the way India talks.*
> Speech runs on **Sarvam AI** (built for Indian languages and accents): speech-to-text and Anvaya's voice.

## Run it

```bash
cp .env.example .env        # optional: add keys (see below)
docker compose up --build
```

Open **http://localhost:3000** in **Chrome** and allow microphone access. (Headphones stop Anvaya from hearing herself.)

| Service | URL | What |
|---|---|---|
| web | http://localhost:3000 | Next.js: patient phone, family dashboard, doctor report |
| api | http://localhost:8000 (docs at `/docs`) | FastAPI: call engine, speech, NLU, data |
| db  | localhost:5432 | Postgres 16 (seeded automatically on first start) |

Reset the demo data: `docker compose down -v && docker compose up --build`.

## Environment variables

**An AI key is strongly recommended** (`OPENAI_API_KEY` or `GEMINI_API_KEY`): answers are understood by an LLM. With no key, no internet, or every model failing, Anvaya falls back to an offline keyword classifier (`app/engine/offline_nlu.py`), so a call never stalls; it understands plain answers (haan / nahi / le li / numbers / common reasons) in all four languages but not free-form ones.
`SARVAM_API_KEY` is strongly recommended for listening and voice; without it the browser listens and speaks.

| Variable | Used for | Get it |
|---|---|---|
| `SARVAM_API_KEY` | **Sarvam AI** — speech-to-text (`saaras:v3`) and Anvaya's voice (`bulbul:v3`, default voices Priya / Kavitha) | https://dashboard.sarvam.ai |
| `GEMINI_API_KEY` | Understanding answers as strict JSON, translating patient quotes for the doctor, fallback speech-to-text | https://aistudio.google.com → Get API key |
| `GEMINI_MODEL` | override (default `gemini-3.1-flash-lite`; falls back to other Flash models automatically when one is overloaded) | |
| `GEMINI_TTS_MODEL` | Gemini's voice model (default `gemini-3.1-flash-tts-preview`). Empty = Gemini is skipped for the voice. Voices per service: `SARVAM_TTS_VOICE`, `SARVAM_TTS_VOICE_TA`, `GEMINI_TTS_VOICE`, `OPENAI_TTS_VOICE` | |
| `OPENAI_API_KEY` | **OpenAI** (optional, alternative to the above): speech-to-text `gpt-4o-transcribe` (prompted only with how to write the language: given the question it echoed answers on silence), voice `gpt-4o-mini-tts`, understanding `gpt-5.4-nano` | https://platform.openai.com/api-keys |
| `STT_PROVIDERS` / `TTS_PROVIDERS` / `LLM_PROVIDERS` | **Provider switch**, tried in order, comma-separated from `sarvam`, `openai`, `gemini`. Defaults (best per task from real Hindi calls): `sarvam,openai,gemini` / `sarvam,gemini,openai` / `openai,gemini`. Sarvam listens first because it returns nothing on silence/noise — OpenAI transcription invents answers ("Haan, le li") from any prompt context, so it is only a fallback. Sarvam has the most natural Indian voices; OpenAI `gpt-5.4-nano` understands answers, asking the next model when unsure. E.g. `STT_PROVIDERS=openai` to use only OpenAI. A provider without its key is skipped. `LLM_PROVIDERS` also accepts `ollama`, a local model (no internet, no bill). It is not in the default chain because it scored below the offline classifier (see [backend/eval/RESULTS.md](backend/eval/RESULTS.md)). | |
| `OLLAMA_URL` / `OLLAMA_MODEL` | only with `ollama` in `LLM_PROVIDERS`: default `http://localhost:11434` / `qwen2.5:7b`. In Docker use `http://host.docker.internal:11434` | https://ollama.com |

Check what is active: `curl localhost:8000/health/providers`. The call screen also shows badges ("Listening: Sarvam AI · Voice: Sarvam AI").

**Fallback chain** (the spec's "STT or LLM failure" rule; order set by the provider switch above — defaults shown):
- Listening: Sarvam `saaras:v3` (romanized Hindi/Marathi, Tamil script) → OpenAI → Gemini audio → browser speech recognition
- Understanding: LLM chain (OpenAI → Gemini); if one model is unsure the next is asked, else Anvaya re-asks. If no model answers at all (no key, network down, all failed), the offline keyword classifier answers instead. A model that answered "unclear" is never overridden. A fixed emergency check (red-flag phrases, dangerous sugar/BP readings) runs on every answer regardless.
- Voice: Sarvam `bulbul:v3` (cached per line) → Gemini TTS → OpenAI TTS → browser speech synthesis
- The emergency check (red-flag phrases, dangerous sugar/BP readings) is a fixed rule that runs on every answer, so it never depends on an LLM.

## Real phone calls (Twilio)

Anvaya can ring the patient's real phone and alert the family by WhatsApp and an urgent voice call. Without Twilio settings everything stays browser-only.

1. **Twilio account**: upgrade out of trial (trial accounts can only call verified numbers) and enable **Voice > Geo permissions > India** (and any other country you call).
2. **API key**: Console > Account > API keys > Create (Standard). Put the `SK...` SID in `TWILIO_API_KEY_SID` and the secret (shown once) in `TWILIO_API_KEY_SECRET`; also set `TWILIO_ACCOUNT_SID` (`AC...`). `TWILIO_AUTH_TOKEN` is optional and only turns on webhook signature checks.
3. **Number**: buy or reuse a voice-capable number and set it as `TWILIO_FROM_NUMBER` (E.164, `+1...`).
4. **WhatsApp sandbox**: Console > Messaging > Try it out > WhatsApp. Set `TWILIO_WHATSAPP_FROM=whatsapp:+14155238886` (the sandbox number shown there). Every caregiver phone must first send the sandbox join code (`join <two-words>`) to that number; re-do it if the sandbox session lapses.
5. **`PUBLIC_API_URL`**: the https address Twilio can reach (webhooks `/twilio/voice`, `/twilio/status` and the `wss` media stream), e.g. `https://anvaya-api.onrender.com`, no trailing slash.
6. **Demo phones** (optional): `DEMO_PATIENT_PHONE` / `DEMO_CAREGIVER_PHONE` (`+91XXXXXXXXXX`) are applied to Kamla and Rohan at start-up and switch Kamla to "Real phone".

**Local dev**: `cloudflared tunnel --url http://localhost:8000`, then set `PUBLIC_API_URL` to the printed `https://...trycloudflare.com`. For testing with no Twilio at all set `TWILIO_FAKE=1`: calls and messages are logged instead of sent.

The scheduler loop (scheduled calls, retries) holds a long-lived connection, so on Supabase use the direct or **session-mode** Postgres URL, not the transaction pooler on port 6543.

Check readiness: `curl $PUBLIC_API_URL/health/providers` (`telephony`, `whatsapp`, `public_url`, `signature_check` should be true / set). Stage procedure: [docs/finale-runbook.md](docs/finale-runbook.md).

## How it works

```
Browser (Next.js)                         FastAPI                               Postgres
 phone screen: mic + VAD + barge-in ──▶ /calls/{id}/turn  (16 kHz WAV)
   plays Anvaya's voice ◀────────────    STT: Sarvam → Gemini → (browser)
 family dashboard / doctor report ──▶   NLU: OpenAI → Gemini (+ fixed emergency check)
                                         CallEngine (deterministic script) ──▶ dose_events, symptoms,
                                         TTS: Sarvam → (browser)                alerts, calls, medicines
```

**The engine decides every question; the LLM only reads answers.** Each answer becomes
`{intent, medicine_id, status, reason, symptoms[], value, confidence}`. Every line Anvaya speaks is a fixed
template in the patient's language, so it can never diagnose, change a dose or tell a patient a symptom is fine.

Call script: greeting → each medicine due now (name + look) → reason if missed (→ "since when?" for side effects)
→ sleep → appetite (one follow-up only if not fine) → stock count when under 5 days left (number read back) → summary read-back → "next call at 8 pm".

**Scheduled calls.** Each patient has a morning and evening call time (editable). At that time the patient's
phone rings by itself (a scheduler loop on the API checks every 15 s; one instance dials, under a Postgres advisory lock). An unanswered
ring times out after 2 minutes → retry at +15, then +30 minutes → after 3 misses the family is alerted. The
dashboard shows each patient's **Treatment** (medicines, dose, purpose, when, how they look), the **doctor's
instructions** from the last visit, and the **next call**. Medicines, conditions, instructions, call times and
sugar/BP alert limits are edited under **Schedule & medicines**.

Safety and failure handling built in:
- **Red flags** (chest pain, breathlessness, fainting, confusion, blood in cough, or a spoken sugar/BP reading outside caregiver limits): one confirming question ("is it happening right now?"); on yes or silence, fixed safety line, "call 108", URGENT alert (WhatsApp and a call to the family when Twilio is set up), call ends.
- **Low confidence (< 0.6)**: asks once more, more simply ("Sirf haan ya na boliye"); still unclear → saved as *unclear* and the family is told. Never guesses.
- **Corrections** ("nahi nahi, metformin nahi li") overwrite the earlier answer and read it back.
- **Barge-in**: Anvaya stops talking when the patient speaks. **8 s silence** → "Aap sun rahe hain?"; twice → polite goodbye and retry.
- **Noise**: browser noise suppression; a noisy room → "Thoda phone ke paas aaiye".
- **"Baad mein"** → retry in 30 min. **"Abhi leta hoon"** → re-ask in 20 min. **Unanswered** → retry at +15 and +30 min; 3 misses → family alert.
- Stock is decremented per dose taken; low stock alerts the family days ahead.
- **Missed dose:** Anvaya asks why. A vague or unrelated answer gets one follow-up; a second missed medicine is asked
  "same reason?". Sleep and appetite are asked on the morning call only (`WELLBEING_EVERY_CALL=true` asks every call).
- **Refill alerts** come from the tracked pill count; the patient is never asked how many tablets are left.
- **Patterns to watch** (dashboard and doctor report, last 14 days, plain rules, no LLM): a medicine repeatedly skipped
  because of a side effect, the same symptom on 3+ days in a week, a pill count that doesn't match, adherence falling
  week on week, unanswered calls, one time of day missed far more often, and answers Anvaya couldn't understand.
  Each one states what was observed and when; none is a diagnosis.

## Demo script (≈3 minutes)

1. Open **Family dashboard** — Kamla Sharma (Hindi, Indore; son Rohan in Pune) and Lakshmi Iyer (Tamil, Madurai). Note the low-stock Amlodipine and last week's side-effect misses.
2. Click **📞 Ring now** for Kamla, open **Their phone**, press **Accept**.
3. Speak: "Haan bolo" → "Haan le li" (Metformin) → "Nahi li" (Amlodipine) → "Chakkar aata hai isse" → "Do din se" → "Haan le li" (Thyroxine) → "Theek" → "Theek" (call ends).
   (Amlodipine has 4 tablets left, so the family gets a low-stock alert.)
4. Back on the dashboard: today's statuses, the side-effect reason, updated stock forecast, and **Patterns to watch** ("Amlodipine skipped 4 times because of dizziness").
5. On Lakshmi's phone press **Call Anvaya** and say (Tamil) "மூச்சு வாங்குது", then "ஆமா" to the confirming question → URGENT alert appears on the dashboard within 5 s.
6. Open **Doctor report** → print.

## Development

```bash
cd backend && uv venv -p 3.12 .venv && uv pip install -p .venv -r requirements.txt
.venv/bin/pytest -q                                   # ~430 tests, a few seconds, no API keys or credits used
.venv/bin/uvicorn app.main:app --reload               # uses SQLite locally unless DATABASE_URL is set
cd ../frontend && npm install && npm run dev
```

**Accuracy eval.** 387 written patient answers (Hindi, Hinglish, Tamil, Marathi, English), each with its expected
reading. A held-out set of 100 is never tuned on. Results and the honest numbers are in
[backend/eval/RESULTS.md](backend/eval/RESULTS.md).

```bash
cd backend
.venv/bin/python -m eval.run_nlu --set heldout --out report.md      # offline keyword classifier, free
.venv/bin/python -m eval.run_nlu --llm ollama --model qwen2.5:7b    # a local model via Ollama, free
.venv/bin/python -m eval.run_nlu --llm openai --allow-paid          # spends API credits
```

## Known limitations (prototype)

- Real phone calls go through Twilio (see above); without Twilio settings the call runs in the browser. Dialling is limited to `ALLOWED_DIAL_PREFIXES` (default `+91`).
- No login on the API yet: anyone with the URL can read the demo patients. Production adds per-family auth, rate limits and an audio retention policy (see `docs/review/2026-12-13-finale-review.md`).
- No login: the dashboard is a single demo family.
- Turn-based audio (~2–3 s per turn), not streaming.
- Marathi and English work but are less tested than Hindi and Tamil.
- Answer understanding is measured on written answers, not on real call audio. Offline (no LLM), the held-out score is 81% correct, 13% re-asked and 6% wrong, with no doses falsely recorded as taken. The cloud models have not been measured on this set yet ([backend/eval/RESULTS.md](backend/eval/RESULTS.md)).
- Self-reported adherence: mitigated by per-medicine questions and pill-count checks, but should be validated against clinic readings in a pilot.

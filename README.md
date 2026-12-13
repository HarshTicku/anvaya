# Anvaya — a voice-first companion for patients on long-term treatment

**Live demo:** https://anvaya-amber.vercel.app (dashboard: `/dashboard`) · API: https://anvaya-api-z95i.onrender.com/health/providers
Hosted on Vercel (frontend) + Render (FastAPI, Docker) + Supabase Postgres. The API is on Render's free tier, so the
first request after ~15 idle minutes can take ~50 s while it wakes. Use Chrome and allow the microphone.

Anvaya **calls elderly patients in their own language** (Hindi, Tamil, Marathi, English), checks each medicine
**by name and appearance** ("Metformin, safed gol goli, le li?"), records why doses were missed, symptoms,
sleep and appetite, and pill stock, and **alerts their family the same day**. Before an appointment it produces a
one-page **doctor report**. Patients only speak: no app, no typing. In this prototype the phone call is simulated
in the browser.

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

**At least one AI key is required** (`OPENAI_API_KEY` or `GEMINI_API_KEY`): answers are understood only by an LLM.
`SARVAM_API_KEY` is strongly recommended for listening and voice; without it the browser listens and speaks.

| Variable | Used for | Get it |
|---|---|---|
| `SARVAM_API_KEY` | **Sarvam AI** — speech-to-text (`saaras:v3`) and Anvaya's voice (`bulbul:v3`, default voices Priya / Kavitha) | https://dashboard.sarvam.ai |
| `GEMINI_API_KEY` | Understanding answers as strict JSON, translating patient quotes for the doctor, fallback speech-to-text | https://aistudio.google.com → Get API key |
| `GEMINI_MODEL` | override (default `gemini-3.1-flash-lite`; falls back to other Flash models automatically when one is overloaded) | |
| `GEMINI_TTS_MODEL` | Gemini's voice model (default `gemini-3.1-flash-tts-preview`). Empty = Gemini is skipped for the voice. Voices per service: `SARVAM_TTS_VOICE`, `SARVAM_TTS_VOICE_TA`, `GEMINI_TTS_VOICE`, `OPENAI_TTS_VOICE` | |
| `OPENAI_API_KEY` | **OpenAI** (optional, alternative to the above): speech-to-text `gpt-4o-transcribe` (given Anvaya's question as context), voice `gpt-4o-mini-tts`, understanding `gpt-5.4-nano` | https://platform.openai.com/api-keys |
| `STT_PROVIDERS` / `TTS_PROVIDERS` / `LLM_PROVIDERS` | **Provider switch**, tried in order, comma-separated from `sarvam`, `openai`, `gemini`. Defaults (best per task from real Hindi calls): `sarvam,openai,gemini` / `sarvam,gemini,openai` / `openai,gemini`. Sarvam listens first because it returns nothing on silence/noise — OpenAI transcription invents answers ("Haan, le li") from any prompt context, so it is only a fallback. Sarvam has the most natural Indian voices; OpenAI `gpt-5.4-nano` understands answers, asking the next model when unsure. E.g. `STT_PROVIDERS=openai` to use only OpenAI. A provider without its key is skipped. | |

Check what is active: `curl localhost:8000/health/providers`. The call screen also shows badges ("Listening: Sarvam AI · Voice: Sarvam AI").

**Fallback chain** (the spec's "STT or LLM failure" rule; order set by the provider switch above — defaults shown):
- Listening: Sarvam `saaras:v3` (romanized Hindi/Marathi, Tamil script) → OpenAI → Gemini audio → browser speech recognition
- Understanding: LLM chain (OpenAI → Gemini); if one model is unsure the next is asked, else Anvaya re-asks. A fixed emergency check (red-flag phrases, dangerous sugar/BP readings) runs on every answer regardless.
- Voice: Sarvam `bulbul:v3` (cached per line) → Gemini TTS → OpenAI TTS → browser speech synthesis
- The emergency check (red-flag phrases, dangerous sugar/BP readings) is a fixed rule that runs on every answer, so it never depends on an LLM.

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
phone rings by itself (no cron: the schedule is evaluated whenever the phone or dashboard polls). An unanswered
ring times out after 2 minutes → retry at +15, then +30 minutes → after 3 misses the family is alerted. The
dashboard shows each patient's **Treatment** (medicines, dose, purpose, when, how they look), the **doctor's
instructions** from the last visit, and the **next call**. Medicines, conditions, instructions, call times and
sugar/BP alert limits are edited under **Schedule & medicines**.

Safety and failure handling built in:
- **Red flags** (chest pain, breathlessness, fainting, confusion, blood in cough, or a spoken sugar/BP reading outside caregiver limits): fixed safety line, "call 108", instant URGENT alert, call ends.
- **Low confidence (< 0.6)**: asks once more, more simply ("Sirf haan ya na boliye"); still unclear → saved as *unclear* and the family is told. Never guesses.
- **Corrections** ("nahi nahi, metformin nahi li") overwrite the earlier answer and read it back.
- **Barge-in**: Anvaya stops talking when the patient speaks. **8 s silence** → "Aap sun rahe hain?"; twice → polite goodbye and retry.
- **Noise**: browser noise suppression; a noisy room → "Thoda phone ke paas aaiye".
- **"Baad mein"** → retry in 30 min. **"Abhi leta hoon"** → re-ask in 20 min. **Unanswered** → retry at +15 and +30 min; 3 misses → family alert.
- Stock is decremented per dose taken; low stock alerts the family days ahead.

## Demo script (≈3 minutes)

1. Open **Family dashboard** — Kamla Sharma (Hindi, Indore; son Rohan in Pune) and Lakshmi Iyer (Tamil, Madurai). Note the low-stock Amlodipine and last week's side-effect misses.
2. Click **📞 Ring now** for Kamla, open **Their phone**, press **Accept**.
3. Speak: "Haan bolo" → "Haan le li" (Metformin) → "Nahi li" (Amlodipine) → "Chakkar aata hai isse" → "Do din se" → "Haan le li" (Thyroxine) → "Theek" → "Theek" → "Das" → "Haan" → "Haan".
4. Back on the dashboard: today's statuses, the side-effect reason, updated stock forecast.
5. On Lakshmi's phone press **Call Anvaya** and say (Tamil) "மூச்சு வாங்குது" → URGENT alert appears on the dashboard within 5 s.
6. Open **Doctor report** → print.

## Development

```bash
cd backend && uv venv -p 3.12 .venv && uv pip install -p .venv -r requirements.txt
.venv/bin/pytest -q                                   # ~100 unit tests, <1 s, no API keys or credits used
.venv/bin/uvicorn app.main:app --reload               # uses SQLite locally unless DATABASE_URL is set
cd ../frontend && npm install && npm run dev
```

## Known limitations (prototype)

- Calls are simulated in the browser; production would dial real numbers through a telephony provider (e.g. Exotel).
- No login: the dashboard is a single demo family.
- Turn-based audio (~2–3 s per turn), not streaming.
- Marathi and English work but are less tested than Hindi and Tamil.
- Self-reported adherence: mitigated by per-medicine questions and pill-count checks, but should be validated against clinic readings in a pilot.

# Anvaya — Finale Build Design (real phone calls)

Date: 2026-12-10 · Finale: **13 Dec 2026, live stage demo**.
Builds on the prototype (`docs/superpowers/specs/2026-11-30-anvaya-design.md`, brief at `docs/brief.md`).
Work is done by coding agents, so calendar days are not the constraint; **demo reliability is**.

**Current state:** all of Harsh's finale branches (team CLAUDE.md + CI, pill-count
check + insights, offline keyword fallback, accuracy eval + red-flag fixes, dashboard date, browser voice) and the review
fixes are merged to `main` (PRs #7–#9); CI is green; Vercel now deploys `frontend/` from `main` and Render deploys the
backend from `main`. **Work for this design branches off `main`** (branch `ayush/finale-phone`) and merges back to `main`.
None of the phone, scheduler, WhatsApp or projector work exists yet.

## 1. Intent and why

The prototype simulates the phone call in the browser. For the finale we want judges to see that
Anvaya is a real product: **a real phone rings on its own at the scheduled time, someone answers,
and Anvaya runs the Hindi check-in over the phone line.** When a red flag is spoken, the family is
told on their real phone: a WhatsApp message, plus a voice call for URGENT alerts.

The stage moment, in order:
1. Presenter sets Kamla's evening call time ~2 minutes ahead on the dashboard ("she's called twice a day").
2. Presenter talks through dashboard and history; mid-sentence, the patient phone rings by itself.
3. Someone answers on stage and does the Hindi check-in (taken / missed + reason / sleep / appetite / stock).
4. A projector view shows the live call: Anvaya's line, the patient's words, each medicine flipping to taken/missed.
5. A red-flag sentence → URGENT alert on the dashboard, a WhatsApp buzz on the son's phone, and the son's phone rings with Anvaya's urgent message.
6. Doctor report.

## 2. Goals, non-goals, anti-goals

**Goals**
- G1. Outbound check-in calls to a real phone via **Twilio**, using **Twilio Media Streams** (bidirectional audio over WebSocket). Same engine, same script, same Sarvam listening and voice.
- G2. Natural listening on the phone line equal to the browser today: speech detection (Silero), 1.5 s end-of-turn, 8 s silence handling, short "Achha" ack while thinking, barge-in, and "amend" (patient keeps talking after a pause → drop the prepared reply and resend the whole sentence).
- G3. **Real scheduler**: a server-side loop places calls at the set times without any browser open. Unanswered/busy/failed → retry +15, +30 min → after 3 misses, family alert (existing rules).
- G4. **Family alerts on WhatsApp** for every alert (Twilio WhatsApp sandbox), and an **automated voice call to the caregiver for URGENT (red) alerts**.
- G5. **Projector view**: a full-screen live-call page readable from the back of a hall.
- G6. **Stage-proofing**: always-on backend, browser phone kept as a working backup, tested with phone-quality audio and crowd noise, dry run on a mobile hotspot.
- G7. Per-turn timing log (STT / understanding / TTS ms per turn), env-gated, for both browser and phone calls (the old uncommitted `TEMP-LOG` hack never reached `main`).

**Non-goals**
- Inbound phone calls (patient dials Anvaya's number). "Call Anvaya" stays in the browser phone. (Nice-to-have only if everything else is done.)
- Real login / multi-family accounts. SMS (needs DLT registration). Exotel/Indian number.
- Changing the conversation script, templates, NLU, dashboard or report beyond what's listed here.

**Anti-goals (failure even if it "works")**
- A demo that breaks live: a stuck call, silent dead air, Anvaya talking over herself, a trial-account announcement on the call.
- Real phone numbers committed to the repo.
- The phone path diverging from the browser path in behaviour (two engines). There must be one turn pipeline used by both.
- Anvaya saying anything unsafe (unchanged rule: every line is a template; LLM only reads answers).

## 3. Constraints and facts

- **Twilio account must be upgraded (paid; a ~$20 top-up is enough) and India enabled under Voice geographic permissions**. Trial accounts play "You have a trial account…" and require a keypress before the call connects, and can only dial verified numbers. Outbound to Indian mobiles works from a Twilio number; caller ID will be foreign. Indian DND rarely blocks voice from international numbers, but test with the exact stage SIMs.
- **WhatsApp sandbox**: every recipient phone must send `join <code>` to the sandbox number first, and free-form messages are only delivered within 24 h of the recipient's last message to the sandbox. → Each caregiver phone used on stage must message the sandbox on the morning of the demo (put this in the runbook).
- Media Streams audio: 8 kHz μ-law mono, 20 ms frames, base64 in JSON over WebSocket; outbound audio sent the same way; `clear` message flushes queued audio (used for barge-in); `mark` messages tell us when playback finished.
- Twilio needs a public HTTPS/WSS URL for webhooks and the stream. Hosting must allow long-lived WebSockets and must not sleep. Local development uses a tunnel (cloudflared or ngrok).
- Sarvam STT accepts WAV; feed it 16 kHz (upsampled from 8 kHz) or 8 kHz — builder to measure which transcribes phone audio better. Sarvam TTS can return 8 kHz; otherwise resample. TTS disk cache key must include the output format.
- Python 3.12 backend (FastAPI, sync SQLAlchemy). Existing browser listening logic lives in `frontend/lib/audio.ts` (constants at top of file) and the call loop in `frontend/app/call/[id]/page.tsx`.

## 4. Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | **Twilio Media Streams**: stream audio both ways; server does speech detection, barge-in and amend; Sarvam STT/TTS as today | Keeps all the listening work and Sarvam voice; most work (port listening logic to server, retune for 8 kHz) | **Chosen (user)** |
| B | Twilio `<Play>` + `<Record>` per turn via TwiML webhooks | ~1 day, reuses `/turn` almost as-is; no barge-in, 3–4 s walkie-talkie turns | Fallback only, if A is unstable |
| C | Twilio `<Gather input="speech">` | Simplest; drops Sarvam, weaker on accented Hindi, against the "built for the way India talks" pitch | Rejected |

Hosting (my call): Render, keeping Supabase Postgres. Either **Render Starter** (always on, safest) or the **free tier plus an
external uptime pinger** hitting `/health` every 5 minutes (keeps the instance awake, so the scheduler loop keeps running;
free instances can still restart occasionally — the scheduler must tolerate restarts by deriving everything from the DB).
WebSockets work on both. The user chooses before the show; the code is the same. Also: Supabase free projects pause after a week idle — make sure it is active before the finale.

## 5. Design

### 5.1 One turn pipeline (refactor first)
Extract the body of `POST /calls/{cid}/turn` (`backend/app/routers/calls.py`: amend/undo, STT, no-words ignore, journal, `CallEngine` step, translate-later, TTS) into a service function, e.g. `services/turns.py: run_turn(db, call, wav|text|event, speech_score, amend) -> TurnOut`. The HTTP route and the phone session both call it. Same for start/accept (`CallEngine(db, c).start()` + TTS). Behaviour of the browser path must not change; existing tests keep passing.

### 5.2 Phone call flow (Twilio)
- **Placing a call**: `services/telephony.py: place_call(call)` → Twilio REST `calls.create(to=patient.phone, from=TWILIO_NUMBER, url=<API>/twilio/voice?call_id=…, status_callback=<API>/twilio/status?call_id=…, status_callback_event=[initiated, ringing, answered, completed], timeout=45, machine_detection` off). Store Twilio `CallSid` on `Call` (new column `twilio_sid`) and `channel = "phone"|"browser"`.
- **`POST /twilio/voice`** (answered) → TwiML `<Connect><Stream url="wss://<API>/twilio/stream?call_id=…"/></Connect>`. Validate Twilio request signatures on all `/twilio/*` webhooks when `TWILIO_AUTH_TOKEN` is set.
- **`POST /twilio/status`** → `no-answer | busy | failed | canceled` → `retries.register_miss(db, call, outcome=<twilio status>)`; `completed` while our call is still `in_progress` → mark completed, outcome `hung_up` (same as browser End call).
- **`WS /twilio/stream`** → a `PhoneSession` per call (asyncio): on `start`, mark call `in_progress`, supersede other ringing calls for the patient (as `/accept` does), run the start turn, speak it. Then loop: inbound frames → listener (5.3) → on utterance: play an ack from the cached ack set (same rule as browser: only if speech ≥ 600 ms), run `run_turn` in a worker thread, stream the reply, listen again. On `ended`: hang up via Twilio REST after the goodbye audio's `mark` arrives. On WebSocket close/stop: end the call like `/end`.
- Silence (8 s) and noisy-room events map to the same `event="silence" | "noisy"` turns the browser sends.
- Outbound audio: TTS WAV → 8 kHz μ-law frames; send with a `mark` per line; "speaking" state lasts until the mark returns. Barge-in → send `clear`, stop, start recording (keep pre-roll), exactly like the browser.

### 5.3 Server-side listener (port of `frontend/lib/audio.ts`)
A pure, unit-testable state machine fed 20 ms frames: loudness + Silero VAD (python `silero-vad` / onnxruntime at 8 kHz) with the same concepts and constants as the browser (START_MS 150, END_MS 1500, SILENCE_MS 8000, RESUME_MS 300, MAX_UTTER_MS 60000, BARGE_MS 400, SPEECH_VERIFY/SPEECH_OFF 0.35, BARGE_PEAK 0.6, NOISE_GIVEUP_MS 1200, PREROLL_MS 800). Thresholds are config values because 8 kHz phone audio scores differently; retune them from recorded phone calls (save every phone utterance WAV under `AUDIO_DIR` as today, so tuning uses real data). Amend: while a reply is being prepared, ≥ RESUME_MS of confirmed speech = same sentence → discard the pending reply, keep listening, resend the joined audio with `amend=True`.
- A config flag `PHONE_BARGE_IN` (default on) so barge-in can be turned off on stage if the hall's PA echo causes false interruptions.

### 5.4 Scheduler
- A background task started in FastAPI lifespan, ticking every ~15 s, single instance (guard with a Postgres advisory lock or a simple DB lease row so a second process never double-dials).
- Each tick: for each patient, run the existing `scheduler.ensure_due_calls` (creates the due slot call, times out stale rings) and promote due `scheduled` retries to `ringing` (logic currently in `GET /patients/{pid}/incoming` — move it into the scheduler service so both use it).
- New ringing call with `patient.call_channel == "phone"` and a phone number → `place_call`. Phone calls' ring timeout comes from Twilio's status callback, not the 2-minute timer (skip `ring timeout` for phone calls that have a `twilio_sid`).
- "Ring now" on the dashboard uses the same path (phone or browser per patient channel).
- Browser channel keeps working exactly as today (phone page polls `/incoming`).
- New per-patient setting `call_channel: "phone" | "browser"` editable in **Schedule & medicines**; dashboard shows the next call with a phone/browser icon. This toggle is the on-stage fallback switch.

### 5.5 Family alerts (WhatsApp + urgent call)
- Single hook: every `Alert` insert (`engine/call_engine.py:_alert`, `services/retries.register_miss`) also enqueues a notification after commit (`services/notify.py`), run off the request thread so a slow Twilio never stalls a call turn.
- For each caregiver with a phone and `alert_prefs.priority` (red/high) or `daily_summary` (normal): send a WhatsApp message via Twilio sandbox: `"[URGENT] Kamla Sharma: <alert message> — Anvaya"` plus a dashboard link. English text (the alert messages are English today). Builder's call on adding a Hindi line.
- `priority == "red"`: also place a voice call to each caregiver: TwiML `<Play>` of a Sarvam-voiced template in the patient's language (new template key `caregiver_urgent`, e.g. Hindi: "Namaste, main Anvaya. Kamla ji ne abhi saans phoolne ki baat ki hai. Kripya unhe turant call karein.") played twice; no conversation. Fallback `<Say>` if TTS fails.
- Record delivery on the alert (new columns: `notified_at`, `notify_log` JSON: channel, to-name, status/sid/error). Dashboard alert row shows "WhatsApp ✓ · Call ✓ Rohan" or the error.
- Dedupe: never notify the same alert twice; at most one urgent call per patient per 10 minutes.

### 5.6 Projector view
- New page `/live` (or `/live/[patientId]`): dark, very large type. Shows the patient currently in a call (or "Waiting for next call · Kamla Sharma · 19:42"), Anvaya's current line (+ English below), the patient's last words, the medicine list with status chips updating live, and an URGENT banner + "WhatsApp sent / calling Rohan" when a red alert fires. Polls `GET /calls/{id}` and today's status every ~1 s.
- Works for both phone and browser calls.

### 5.7 Data and config
- `calls`: `channel`, `twilio_sid`. `patients`: `call_channel`. `alerts`: `notified_at`, `notify_log`. Add with the existing startup create/migrate approach (builder checks how the app currently migrates; Supabase has live data).
- **Real phone numbers never in the repo**: seed reads `DEMO_PATIENT_PHONE`, `DEMO_CAREGIVER_PHONE` (and per-patient overrides) from env; otherwise numbers are editable in the dashboard.
- New env: `TWILIO_ACCOUNT_SID`, `TWILIO_API_KEY_SID` + `TWILIO_API_KEY_SECRET` (the user has an API key pair), `TWILIO_AUTH_TOKEN` (optional: only for webhook signature checks), `TWILIO_FROM_NUMBER`, `TWILIO_WHATSAPP_FROM` (sandbox number), `PUBLIC_API_URL` (for webhooks/stream URL), `PHONE_BARGE_IN`. Without Twilio keys everything falls back to today's browser behaviour (`docker compose up` still works keyless). `/health/providers` reports telephony + WhatsApp readiness.

### 5.8 Stage-proofing
- Always-on Render instance; warm TTS cache on startup already exists — extend warm-up to the 8 kHz phone format and the `caregiver_urgent` lines.
- **Fallbacks, in order**: phone call fails to ring → "Ring now" again → switch patient to browser channel and use the browser phone (same story, same dashboard). WhatsApp fails → dashboard still shows the alert.
- Testing: unit tests for listener state machine (synthetic and recorded 8 kHz fixtures: "haan", long answer with pause, fan noise, barge-in), μ-law/resample, scheduler tick (fake clock, fake Twilio), status-callback → retry, notify dedupe. Then **real-call tests** on the actual stage SIMs: full Hindi demo script ×5, red-flag path, no-answer → retry, phone on speaker near a loud speaker playing crowd noise.
- **Runbook** (`docs/finale-runbook.md`): pre-show checklist (Twilio balance, WhatsApp sandbox join on caregiver phones that morning, Supabase awake, `/health/providers` green, patient channel set, call time set), demo script with exact lines, and the fallback switch steps.

## 5.9 Decisions from the builder check (my calls — user to confirm while reading)
- **Re-arming a slot**: editing a slot's time on the dashboard re-arms that slot for today if the new time is still ahead, even if a call for that slot already happened today (rehearsals must not block the stage ring). The runbook also says: rehearse with Ring now, or re-set the time.
- **Option B trigger**: if the Media Streams path cannot pass the full Hindi demo script on a real phone 3 times in a row, build B (`<Play>`/`<Record>`) as the phone path for the stage and keep A as a stretch goal. Decided by whoever runs the build, reported to the user.
- **Channel exclusivity**: a call for a phone-channel patient is never returned by `/incoming` (no two devices answer the same call). Flipping a patient's channel hangs up any ringing or live Twilio call for them (REST hang-up, outcome `switched_channel`, not counted as a miss) so the browser phone can take over.
- **No overlapping calls**: while a patient has a call `in_progress` (or a phone call ringing), due slot calls and retries wait until it ends; waiting is not a miss.
- **WhatsApp link**: no dashboard link in WhatsApp messages (there is no login, and the dashboard would be open to anyone with the link). Message text only.

## 6. Left to the builder
- Exact module layout, WebSocket framework details, threading between the asyncio session and sync DB/STT calls.
- 8 vs 16 kHz into Sarvam, Sarvam 8 kHz TTS vs resampling; threshold values after measurement.
- Scheduler locking mechanism; migration mechanics.
- Projector page visual design within "dark, huge text, live chips".
- Whether to clean or keep (env-gated) the turn timing log.
- Inbound phone calls, only if everything above is done and tested.

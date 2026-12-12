# Anvaya Finale (Real Phone Calls) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Anvaya places real phone calls through Twilio on a schedule, runs the same check-in over the phone line, alerts the family on WhatsApp and with an urgent voice call, and shows the live call on a projector page.

**Architecture:** Twilio Media Streams carries 8 kHz μ-law audio both ways over a WebSocket. A server-side `PhoneSession` ports the browser's listening logic (Silero VAD, end-of-turn, barge-in, amend) and feeds whole utterances into the *same* turn pipeline the browser uses (extracted into `services/turns.py`). A lifespan background loop places due calls; alerts fan out to WhatsApp and (red) caregiver voice calls after commit.

**Tech Stack:** FastAPI (sync SQLAlchemy, Python 3.12), `twilio` Python SDK, `onnxruntime` + Silero VAD v5 ONNX, `audioop` (stdlib in 3.12), Next.js 14 + Tailwind.

**Spec:** `docs/superpowers/specs/2026-12-10-anvaya-finale-design.md`

## Global Constraints

- One engine: phone and browser both go through `services/turns.py`; never fork `CallEngine` (CLAUDE.md "New call channel").
- Every spoken line is a template (`engine/templates.py`); the LLM only classifies. New line `caregiver_urgent` is a template in hi, ta, mr, en.
- Tests never call paid APIs (Twilio, Sarvam, OpenAI, Gemini are faked). Write tests only where noted; the existing suite must stay green.
- No real phone numbers or secrets in git. Real numbers come from env (`DEMO_PATIENT_PHONE`, `DEMO_CAREGIVER_PHONE`) or the dashboard.
- Without Twilio settings the app behaves exactly as today (browser phone, keyless `docker compose up`).
- Twilio credentials (env): `TWILIO_ACCOUNT_SID` (AC…), `TWILIO_API_KEY_SID` (SK…), `TWILIO_API_KEY_SECRET`, `TWILIO_AUTH_TOKEN` (optional; enables webhook signature checks), `TWILIO_FROM_NUMBER` (E.164), `TWILIO_WHATSAPP_FROM` (sandbox, e.g. `whatsapp:+14155238886`), `PUBLIC_API_URL` (https base used for webhooks and `wss` stream), `PHONE_BARGE_IN` (default true). The user's API key pair lives in `~/.config/twillio` as `SID=` / `CLIENT_SECRET=`; map them to `TWILIO_API_KEY_SID` / `TWILIO_API_KEY_SECRET` in `.env` (never commit `.env`).
- Listener constants (from `frontend/lib/audio.ts`, as config defaults): START_MS 150, END_MS 1500, SILENCE_MS 8000, RESUME_MS 300, MAX_UTTER_MS 60000, BARGE_MS 400, SPEECH_VERIFY 0.35, SPEECH_OFF 0.35, BARGE_PEAK 0.6, NOISE_GIVEUP_MS 1200, PREROLL_MS 800; ack only when speech ≥ 600 ms.
- Retries: existing rules (`services/retries.py`): +15, +30 min, alert after 3 misses. Twilio dial `timeout=45` s.
- Notifications: at most one urgent caregiver call per patient per 10 min; never notify the same alert twice; WhatsApp text has no dashboard link.
- Team workflow: branch `ayush/finale-phone` off `main`, PR into `main`; PRs touching `backend/app/engine/` are reviewed by Ayush.

## Review Focus

1. **Duplicate or late Twilio status callbacks** (Twilio retries; `no-answer` arriving after the stream started) → a miss is registered once, and only for a call that never went `in_progress`. Test in Task 5.
2. **Phone-channel patient with no usable phone number** → the call is marked `missed` with outcome `no_phone`, a `high` alert says the number is missing, and nothing is dialled. Test in Task 7.
3. **Patient hangs up while a reply is being prepared** → the session ends the call once (`hung_up`), the in-flight turn's result is discarded without writing audio to a closed socket, no exception escapes. Test in Task 4 (listener-level) and manual check in Task 11.
4. **Server restart while a phone call is ringing or live** → the scheduler never re-dials it: a `ringing`/`in_progress` call with a `twilio_sid` older than 5 min is closed (`missed`/`dropped`) instead of being re-placed. Test in Task 7.
5. **Anvaya's own voice echoing back on speakerphone** → it never counts as barge-in unless BARGE_PEAK and BARGE_MS are met; `PHONE_BARGE_IN=false` disables barge-in entirely. Test in Task 4.

## Parallel execution

Tasks run in batches. Inside a batch every task owns a disjoint set of files (listed under **Files**) and codes only
against the **Interfaces** of other tasks, so agents work concurrently in the same worktree
(`/Users/ayush/dev/hackathon-finale`, branch `ayush/finale-phone`). Agents never run `git commit` and never edit a
file another task in the batch owns; the coordinator commits once per batch after a code review of that batch's diff.
Shared files (`main.py`, `config.py`, `models.py`, `.env.example`, `requirements.txt`) are edited only in Batch 0.

| Batch | Tasks (parallel) | Needs |
|---|---|---|
| 0 | Task 1 (coordinator, alone): data, config, deps, router/loop stubs wired into `main.py` | — |
| A | Task 2+3 (turn pipeline + codec, one agent) · Task 4 (listener) · Task 5 (telephony + webhooks) · Task 9 (dashboard) · Task 10 (projector) | Batch 0 |
| B | Task 6 (phone session) · Task 7 (scheduler + channel rules) · Task 8 (family alerts) | Batch A |
| C | Task 11 (stage readiness) | Batch B |
| — | Final whole-branch review, then fixes | Batch C |

After each batch: run the full backend suite and `npm run build`, dispatch a reviewer on the batch diff, fix what it
finds, commit.

---

### Task 1: Data, config and dependencies

**Files:**
- Modify: `backend/app/models.py`, `backend/app/db.py`, `backend/app/config.py`, `backend/app/seed.py`, `backend/requirements.txt`, `.env.example`
- Create: `backend/app/assets/silero_vad_v5.onnx` (copy of `frontend/node_modules/@ricky0123/vad-web/dist/silero_vad_v5.onnx`)
- Create stubs (bodies filled by later tasks): `backend/app/routers/twilio.py` (`router = APIRouter()`), `backend/app/routers/twilio_stream.py` (`router`), `backend/app/routers/live.py` (`router`), `backend/app/services/scheduler_loop.py` (`start(app) -> None`, `stop() -> None`, no-ops), `backend/app/services/telephony.py` (signatures from Task 5 raising `NotImplementedError`)
- Modify: `backend/app/main.py` (include the three routers; call `scheduler_loop.start(app)` / `stop()` in lifespan)

**Interfaces:**
- Produces: `Call.channel: str` (`"browser"|"phone"`, default `"browser"`), `Call.twilio_sid: str | None`; `Patient.call_channel: str` (default `"browser"`); `Alert.notified_at: datetime | None`, `Alert.notify_log: list` (JSON, default `[]`); settings fields named as in Global Constraints plus listener constants as `listen_*` floats (ms); `settings.twilio_ready() -> bool` (account SID, key pair and from-number all set); `settings.whatsapp_ready() -> bool`.

- [ ] **Step 1:** Add the columns and settings above. `requirements.txt`: add `twilio`, `onnxruntime`, `numpy` (pinned to current releases).
- [ ] **Step 2:** In `db.init_db()`, after `create_all`, add missing columns to existing tables: inspect each mapped table with `sqlalchemy.inspect(engine)` and run `ALTER TABLE <t> ADD COLUMN <c> <type>` for columns absent in the DB (works on SQLite and Supabase Postgres; live Supabase already has the old tables).
- [ ] **Step 3:** In `seed.py`, after seeding (also on an already-seeded DB): if `DEMO_PATIENT_PHONE` is set, set Kamla's `phone` to it and `call_channel="phone"`; if `DEMO_CAREGIVER_PHONE` is set, set Rohan's `phone` to it.
- [ ] **Step 4:** `.env.example`: document every new variable with a one-line comment.
- [ ] **Step 5:** Run `cd backend && .venv/bin/pytest -q` → all pass. Start the API on a copy of an old SQLite DB → new columns present.
- [ ] **Step 6:** (coordinator) Commit `"data: phone channel, twilio sid, alert delivery log; twilio + listener settings"`.

### Task 2: One turn pipeline

**Files:**
- Create: `backend/app/services/turns.py`
- Modify: `backend/app/routers/calls.py`, `backend/app/routers/call_audio.py`

**Interfaces:**
- Consumes: `CallEngine(db, call).start() / .handle(text, event, confidence) -> TurnOut`, `undo.undo_last`, `undo.TurnJournal`, `translate_later.schedule`, `speech.tts(text, lang) -> (b64 | None, provider | None)`.
- Produces:
  - `start_call_turn(db, call, *, tts_format: str = "wav") -> TurnOut` — supersedes other ringing calls of the patient (as `/accept` does today), runs `start()`, attaches TTS.
  - `run_turn(db, call, *, wav: bytes | None = None, text: str | None = None, stt_provider: str | None = None, event: str = "speech", speech_score: float | None = None, amend: bool = False, tts_format: str = "wav") -> TurnOut` — exactly today's `/turn` body (amend→undo, 409 becomes `CallNotActive` exception, STT via `call_audio.resolve_text` taking raw `wav` bytes, no-words ignore, journal, engine, translate-later, TTS).
  - `class CallNotActive(Exception)`.
  - Per-turn timing log (G7): one `logging` INFO line per turn with stt/understand/tts ms, logger `anvaya.turns`, emitted only when `settings.turn_log` is true (env `TURN_LOG`).
  - `tts_format="ulaw8k"` returns audio as raw μ-law 8 kHz bytes base64 (Task 3 codec), cached under a format-specific key.

- [ ] **Step 1:** Move the bodies; `/turn`, `/calls` (start inbound) and `/accept` call these functions. `/turn` maps `CallNotActive` → HTTP 409, `ProviderError("no_server_stt")` → 424 as today.
- [ ] **Step 2:** Run the full suite → all pass unchanged (behaviour must not change).
- [ ] **Step 3:** (coordinator) Commit `"refactor: one turn pipeline (services/turns.py) for browser and phone"`.

### Task 3: Phone audio codec

**Files:**
- Create: `backend/app/services/phone_audio.py`
- Modify: `backend/app/providers/speech.py`

**Interfaces:**
- Produces:
  - `ulaw_to_pcm16(ulaw: bytes) -> bytes` (8 kHz, 16-bit mono)
  - `pcm16_8k_to_wav(pcm: bytes, rate: int = 16000) -> bytes` (resamples 8→16 kHz for STT when `rate=16000`; `rate=8000` keeps 8 kHz — Sarvam accuracy decides the default, measured in Task 11)
  - `wav_to_ulaw8k(wav: bytes) -> bytes` (any rate/width WAV from TTS → 8 kHz μ-law)
  - `ulaw_frames(ulaw: bytes, frame: int = 160) -> list[bytes]` (20 ms frames, last frame padded with 0xFF)
  - `speech.tts(text, lang, fmt="wav")` — `fmt="ulaw8k"` converts after synthesis; cache key includes `fmt`.

- [ ] **Step 1:** Implement with `audioop.ulaw2lin`, `audioop.ratecv`, `audioop.lin2ulaw`, `wave`.
- [ ] **Step 2:** Quick check in a REPL: a cached Sarvam WAV → `wav_to_ulaw8k` → length ≈ duration × 8000 bytes.
- [ ] **Step 3:** (coordinator) Commit `"phone audio: mu-law 8 kHz <-> WAV, TTS in phone format"`.

### Task 4: Server-side listener

**Files:**
- Create: `backend/app/services/listener.py`, `backend/app/services/vad.py`
- Test: `backend/tests/test_listener.py`

**Interfaces:**
- Produces:
  - `class SileroVAD` in `vad.py`: `score(pcm16_8k: bytes) -> float` over 256-sample windows with carried state (onnxruntime session on `app/assets/silero_vad_v5.onnx`, `sr=8000`); `reset()`. Falls back to an energy score if onnxruntime fails to load.
  - `class Listener` in `listener.py`, pure and clock-free: `__init__(self, scorer: Callable[[bytes], float], barge_in: bool)`; `feed(frame_pcm16: bytes, ms: int = 20) -> list[ListenEvent]`; `set_speaking(bool)`; `set_preparing(bool)` (Anvaya is preparing a reply: speech ≥ RESUME_MS emits `Resume`); `reset()`.
  - `ListenEvent` = one of dataclasses `Utterance(pcm: bytes, ms: int, peak: float)`, `Silence()`, `Noisy()`, `BargeIn()`, `Resume()`.
  - Semantics mirror `frontend/lib/audio.ts`: loudness opens a segment, peak score ≥ SPEECH_VERIFY confirms speech, END_MS of quiet (score < SPEECH_OFF) ends it, PREROLL_MS kept before the segment, SILENCE_MS with no speech → `Silence`, NOISE_GIVEUP_MS loud without a speech peak → dropped, MAX_UTTER_MS of non-speech sound → `Noisy`; while speaking, BARGE_MS of speech with peak ≥ BARGE_PEAK → `BargeIn` (never when `barge_in=False`).

- [ ] **Step 1: Write the failing tests** (scorer is a fake returning scripted scores; frames are 20 ms of silence or a loud tone):

```python
def test_short_haan_is_an_utterance(): ...          # 300 ms loud, peak 0.54, then 1500 ms quiet -> one Utterance, ms≈300+preroll
def test_pause_under_end_ms_is_one_utterance(): ...  # speech, 1000 ms quiet, speech, 1500 ms quiet -> one Utterance
def test_fan_noise_is_dropped(): ...                 # 3 s loud, peak 0.15 -> no Utterance, no Noisy before MAX_UTTER_MS
def test_eight_seconds_of_nothing_is_silence(): ...  # 8000 ms quiet -> Silence
def test_echo_does_not_barge_in(): ...               # speaking, 1 s loud with peak 0.5 -> no BargeIn
def test_real_speech_barges_in(): ...                # speaking, 400 ms peak 0.7 -> BargeIn; barge_in=False -> none
def test_resume_while_preparing(): ...               # set_preparing(True), 300 ms speech peak 0.6 -> Resume
```

- [ ] **Step 2:** Run `pytest tests/test_listener.py -v` → FAIL (module missing).
- [ ] **Step 3:** Implement `Listener` and `SileroVAD`.
- [ ] **Step 4:** Run → PASS. Also feed one recorded phone-quality WAV from `AUDIO_DIR` through `SileroVAD` and check a spoken "haan" peaks above 0.35.
- [ ] **Step 5:** (coordinator) Commit `"phone listener: Silero VAD at 8 kHz, end-of-turn, barge-in, amend (port of the browser detector)"`.

### Task 5: Telephony and webhooks

**Files:**
- Modify: `backend/app/services/telephony.py`, `backend/app/routers/twilio.py` (stubs from Task 1)
- Test: `backend/tests/test_twilio_status.py`

**Interfaces:**
- Consumes: `retries.register_miss(db, call, outcome)`, settings from Task 1.
- Produces:
  - `telephony.e164(phone: str) -> str | None` (strip spaces/dashes; `+` and 10–15 digits else None)
  - `telephony.place_call(call: Call, to: str) -> str` (returns CallSid; `calls.create(to, from_=TWILIO_FROM_NUMBER, url=f"{PUBLIC_API_URL}/twilio/voice?call_id={id}", status_callback=f"{PUBLIC_API_URL}/twilio/status?call_id={id}", status_callback_event=["initiated","ringing","answered","completed"], timeout=45)`; client = `Client(api_key_sid, api_key_secret, account_sid)`)
  - `telephony.hangup(sid: str) -> None` (`calls(sid).update(status="completed")`, errors logged not raised)
  - `telephony.play_call(to: str, twiml: str) -> str` (outbound call with inline TwiML, used by Task 8)
  - `POST /twilio/voice?call_id=` → TwiML `<Response><Connect><Stream url="wss://…/twilio/stream"><Parameter name="call_id" value="…"/></Stream></Connect></Response>` (query strings are not passed to the stream; use `<Parameter>`)
  - `POST /twilio/status?call_id=` → `no-answer|busy|failed|canceled` → `register_miss(db, call, outcome=<status>)` only if `call.status == "ringing"`; `completed` while `in_progress` → `completed/hung_up`; anything else ignored.
  - Signature check dependency: if `TWILIO_AUTH_TOKEN` is set, validate `X-Twilio-Signature` with `RequestValidator` against `PUBLIC_API_URL + path + query`; reject 403. If unset, log a warning once and accept.

- [ ] **Step 1: Write the failing tests** (TestClient, no Twilio network):

```python
def test_no_answer_registers_one_miss_and_a_retry(client, db): ...   # ringing call + no-answer twice -> status missed, exactly one scheduled retry
def test_no_answer_after_answer_is_ignored(client, db): ...          # in_progress call + no-answer -> still in_progress
def test_completed_while_live_is_hung_up(client, db): ...
def test_voice_returns_stream_twiml_with_call_id(client, db): ...     # contains <Stream url="wss://…/twilio/stream"> and Parameter call_id
def test_bad_signature_rejected_when_token_set(client, monkeypatch): ...
```

- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** (coordinator) Commit `"telephony: Twilio dialing, TwiML stream hand-off, status callbacks -> retries"`.

### Task 6: Phone session (Media Streams WebSocket)

**Files:**
- Modify: `backend/app/routers/twilio_stream.py` (stub from Task 1)

**Interfaces:**
- Consumes: `turns.start_call_turn`, `turns.run_turn` (with `tts_format="ulaw8k"`), `turns.CallNotActive`, `Listener`, `SileroVAD`, `phone_audio.*`, `telephony.hangup`, `/ack/{lang}` lines via `speech.tts(text, lang, fmt="ulaw8k")` for `templates.ACKS[lang]`.
- Produces: `WS /twilio/stream` handling Twilio events `connected`, `start` (`start.streamSid`, `start.callSid`, `start.customParameters.call_id`), `media` (`media.payload` base64 μ-law), `mark` (`mark.name`), `stop`. Sends `{"event":"media","streamSid":…,"media":{"payload":…}}`, `{"event":"mark","streamSid":…,"mark":{"name":…}}`, `{"event":"clear","streamSid":…}`.

- [ ] **Step 1:** On `start`: load the call, set `channel="phone"`, `twilio_sid`, `status="in_progress"`, `started_at`; `await asyncio.to_thread(start_call_turn, …)`; speak it (frames + mark `line-<n>`; `listener.set_speaking(True)` until that mark returns).
- [ ] **Step 2:** Main loop: `media` → `ulaw_to_pcm16` → `listener.feed`. `Utterance` → maybe play an ack (≥ 600 ms), `set_preparing(True)`, start `to_thread(run_turn, wav=pcm16_8k_to_wav(...), speech_score=peak)` as a task. `Resume` while preparing → cancel interest in that task's result, keep listening, join the previous PCM with the next `Utterance` and send it with `amend=True` after the first task finished. `BargeIn` → send `clear`, stop speaking. `Silence`/`Noisy` → `run_turn(event="silence"|"noisy")`. Turn result: empty `line` → keep listening; `ended` → speak, wait for its mark, `telephony.hangup`, close.
- [ ] **Step 3:** On `stop` or socket close: if the call is still `in_progress`, mark `completed/hung_up` (once); drop any in-flight result without sending.
- [ ] **Step 4:** Each DB operation uses its own `SessionLocal()` inside the worker thread (never share a session across threads).
- [ ] **Step 5:** Manual check with a tunnel (`cloudflared tunnel --url http://localhost:8000`, `PUBLIC_API_URL` set) and a real phone: greeting heard, "Haan bolo" → first medicine asked. Phone utterance WAVs appear under `AUDIO_DIR/<call_id>/`.
- [ ] **Step 6:** (coordinator) Commit `"phone session: Twilio Media Streams <-> listener <-> turn pipeline"`.

### Task 7: Scheduler loop and channel rules

**Files:**
- Modify: `backend/app/services/scheduler_loop.py` (stub from Task 1), `backend/app/services/scheduler.py`, `backend/app/routers/calls.py` (`/ring`, `/incoming` only), `backend/app/routers/patients.py` (`PatchPatient` + `patch_patient` only)
- Test: `backend/tests/test_scheduler_loop.py`

**Interfaces:**
- Consumes: `scheduler.ensure_due_calls`, `telephony.place_call`, `telephony.e164`, `telephony.hangup`, `retries.register_miss`.
- Produces:
  - `scheduler.promote_due_retries(db, p) -> Call | None` (moved out of `GET /patients/{pid}/incoming`)
  - `scheduler.has_live_call(db, p) -> bool` (`in_progress`, or `ringing` with a `twilio_sid`); `ensure_due_calls` and `promote_due_retries` create/promote nothing while it is true.
  - `scheduler_loop.tick(db) -> None` — per patient: close stale phone calls (Review Focus 4: `ringing`/`in_progress` with `twilio_sid`, older than 5 min → `missed` / `completed` outcome `dropped`), `ensure_due_calls`, `promote_due_retries`; for each new `ringing` call of a `call_channel=="phone"` patient without `twilio_sid`: `e164(patient.phone)` → `place_call` (store sid, `channel="phone"`) or, if None, `register_miss(outcome="no_phone")` + `high` alert "Phone number missing for <name>". Ring-timeout logic in `ensure_due_calls` skips calls with a `twilio_sid`.
  - `scheduler_loop.start(app) / stop()` — asyncio task every 15 s, runs `tick` in a thread; single runner guarded by a Postgres advisory lock (`pg_try_advisory_lock(7231)`; on SQLite always run).
  - `POST /patients/{pid}/ring` uses the same placement path for phone-channel patients.
  - `GET /patients/{pid}/incoming` never returns a call for a phone-channel patient.
  - `PATCH /patients/{pid}`: accepts `phone`, `call_channel`; a changed `call_times[slot]` that is still ahead today re-arms that slot (marks today's earlier outbound call for that slot so `ensure_due_calls` creates a new one, e.g. `slot` stored as `"<slot>:rearmed"` on the old row — builder may choose the mechanism); switching `call_channel` hangs up any ringing/live Twilio call of the patient (outcome `switched_channel`, not a miss).

- [ ] **Step 1: Write the failing tests** (fake `telephony` module, pinned clock as in `test_scheduler.py`):

```python
def test_due_slot_places_one_twilio_call(db): ...            # two ticks -> place_call called once, call has twilio_sid
def test_no_phone_number_is_a_miss_with_alert(db): ...        # call_channel=phone, phone="" -> missed/no_phone + high alert, no dial
def test_nothing_is_dialled_during_a_live_call(db): ...       # in_progress call + due retry -> no new call
def test_stale_phone_call_closed_not_redialled(db): ...       # ringing with sid 6 min old -> missed, place_call not called
def test_rearming_a_slot_rings_again_today(client, db): ...   # completed evening call today, PATCH evening to now+1 min, tick at that time -> new call
def test_phone_patient_not_offered_to_browser(client, db): ...# /incoming -> null
```

- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS; full suite → PASS.
- [ ] **Step 5:** (coordinator) Commit `"scheduler: server-side loop places phone calls; no overlap; re-arm on time change; channel switch"`.

### Task 8: Family alerts (WhatsApp + urgent call)

**Files:**
- Create: `backend/app/services/notify.py`
- Modify: `backend/app/engine/call_engine.py` (`_alert` only), `backend/app/services/retries.py`, `backend/app/engine/templates.py`, `backend/app/services/warmup.py`
- Create: `backend/app/routers/tts_files.py` (`GET /tts/{key}.wav`; register in `main.py` — the one `main.py` edit outside Batch 0)
- Test: `backend/tests/test_notify.py`

**Interfaces:**
- Consumes: `telephony.e164`, `telephony.play_call`, Twilio `messages.create(from_=TWILIO_WHATSAPP_FROM, to="whatsapp:+…", body=…)`, `speech.tts`.
- Produces:
  - `notify.alert_created(alert_id: int) -> None` — enqueue; registered with `sqlalchemy.event.listen(session, "after_commit")` so delivery happens only for committed alerts, run in a background thread.
  - `notify.deliver(db, alert) -> None` — per caregiver with a valid phone: WhatsApp if `priority in ("red","high")` and `alert_prefs.priority`, or `priority=="normal"` and `alert_prefs.daily_summary`. Body: `"[URGENT] Kamla Sharma: <message> — Anvaya"` (`[URGENT]` for red, `[Important]` for high, none for normal). `red` → also `play_call` with `<Play>` of `{PUBLIC_API_URL}/tts/<key>.wav` (template `caregiver_urgent` in the patient's language, played twice; `<Say>` fallback if TTS fails), max one per patient per 10 min. Sets `notified_at`, appends `{"channel","to","status","sid"|"error"}` to `notify_log`. Skips if `notified_at` is set.
  - `GET /tts/{key}.wav` serving cached TTS files (key = sha1 hex only; 404 otherwise).
  - Template `caregiver_urgent`, hi: "Namaste, main Anvaya. {honorific} ne abhi {symptom_word} ki baat ki hai. Kripya unhe turant call karein." (ta, mr, en equivalents; `symptom_word` from the red-flag kind).

- [ ] **Step 1: Write the failing tests** (fake Twilio client):

```python
def test_red_alert_sends_whatsapp_and_one_call(db): ...    # 1 message to whatsapp:+91…, 1 play_call; notify_log has both
def test_same_alert_never_sent_twice(db): ...
def test_second_red_within_10_min_no_second_call(db): ...   # WhatsApp yes, call no
def test_missing_twilio_settings_noop(db): ...              # no exception, notify_log empty
```

- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement; add `caregiver_urgent` lines to warm-up. **Step 4:** Run → PASS; full suite → PASS.
- [ ] **Step 5:** (coordinator) Commit `"alerts reach the family: WhatsApp for every alert, voice call for urgent ones"`.

### Task 9: Dashboard changes

**Files:**
- Modify: `frontend/lib/api.ts`, `frontend/components/MedicineEditor.tsx`, `frontend/components/AlertsInbox.tsx`, `frontend/app/dashboard/page.tsx`, `backend/app/routers/patients.py` (`patient_dict` adds `phone`, `call_channel`; also `PatchPatient` accepts them — Task 7 later adds the side effects), `backend/app/routers/alerts.py` (`alert_dict` adds `notified_at`, `notify_log`)

**Interfaces:**
- Consumes: `PATCH /patients/{pid}` fields `phone`, `call_channel` (Task 7); alert fields (Task 8).
- Produces: `Patient.phone: string`, `Patient.call_channel: "phone" | "browser"`; `Alert.notify_log: {channel: string; to: string; status: string; error?: string}[]`.

- [ ] **Step 1:** Editor: "Calls go to" toggle (Real phone / Browser phone) and a phone number field (E.164 hint). Patient card: next call shows a phone or browser icon; "Ring now" label reads "Calling their phone…" for phone channel. Alerts: a line like "WhatsApp ✓ Rohan · Call ✓ Rohan" or the error.
- [ ] **Step 2:** `cd frontend && npm run build` → passes. Check in the browser against a local API.
- [ ] **Step 3:** (coordinator) Commit `"dashboard: call channel + phone number, delivery status on alerts"`.

### Task 10: Projector view

**Files:**
- Create: `frontend/app/live/[id]/page.tsx`, `frontend/lib/live.ts` (`getLive` + types; keeps `api.ts` owned by Task 9)
- Modify: `backend/app/routers/live.py` (stub from Task 1)

**Interfaces:**
- Produces: `GET /patients/{pid}/live` → `{patient: {name, language}, call: {id, status, channel, step} | null, next_call, lines: [{speaker, text, text_en}] (last 6), meds: [{name, status}] (today's slot), alert: {priority, message, notify_log} | null (latest red, < 30 min)}`; `getLive(pid)` in `frontend/lib/live.ts`. Reads `Call.channel` / `Alert.notify_log` defensively (`getattr` default) — the fields exist after Batch 0.

- [ ] **Step 1:** Endpoint built from existing transcript, `today` service and alerts.
- [ ] **Step 2:** Page: black background, Anvaya's current line ~6xl with English below, patient's last words, medicine chips (taken green / missed red / pending grey / unclear amber), "Waiting for next call · Kamla Sharma · 19:42" when idle, full-width red URGENT banner with "WhatsApp sent · calling Rohan" from `notify_log`. Poll every 1 s.
- [ ] **Step 3:** `npm run build` → passes; open `/live/1` during a browser call and watch chips update.
- [ ] **Step 4:** (coordinator) Commit `"projector view: live call, medicine chips, urgent banner"`.

### Task 11: Stage readiness

**Files:**
- Modify: `backend/app/routers/health.py`, `backend/app/services/warmup.py`, `render.yaml`, `README.md`
- Create: `docs/finale-runbook.md`

**Interfaces:**
- Produces: `/health/providers` adds `"telephony": bool`, `"whatsapp": bool`, `"public_url": str | null`, `"signature_check": bool`.

- [ ] **Step 1:** Warm-up also renders phone-format (`ulaw8k`) audio for every line it already warms, plus acks.
- [ ] **Step 2:** `render.yaml`: add the new env vars (`sync: false`). README: phone setup section (Twilio upgrade + India geo permission, API key, number, WhatsApp sandbox join, `PUBLIC_API_URL`, tunnel for local dev).
- [ ] **Step 3:** Runbook: pre-show checklist (Twilio balance; each caregiver phone sends any message to the WhatsApp sandbox the same morning; Supabase awake; `/health/providers` all true; Kamla on Real phone; call time set two minutes ahead), the exact demo lines, and fallbacks in order (Ring now → switch to Browser phone → dashboard-only alert).
- [ ] **Step 4:** Real-call runs on the stage SIMs, recorded in the runbook: full Hindi demo script ×5; red-flag sentence → WhatsApp + son's phone rings; decline the call → retry scheduled; phone on speaker next to crowd noise (tune `listen_*` / `PHONE_BARGE_IN` from these runs); compare Sarvam accuracy at 8 vs 16 kHz on the saved utterances and set the default.
- [ ] **Step 5:** (coordinator) Commit `"stage readiness: health flags, phone-format warm-up, deploy env, runbook"`; open PR `ayush/finale-phone` → `main`.

### Final: End-to-end test in a real browser

After the final review's fixes are in. Run the stack locally (API on SQLite, `npm run dev`), Twilio faked by an env
switch (`TWILIO_FAKE=1`: `place_call`/`play_call`/WhatsApp record to a log instead of calling Twilio), and drive the
real pages in a browser (built-in browser pane; Playwright MCP if connected):
1. Dashboard: switch Kamla to Real phone, enter a number, set the evening call to one minute ahead → at that time the
   scheduler "places" a call (fake log) and the card shows it ringing on the phone channel.
2. Simulate the answered phone call through the API (`run_turn` with text) and watch `/live/1`: lines and medicine
   chips update within 1–2 s.
3. Red-flag sentence → URGENT banner on `/live/1`, alert row shows WhatsApp + Call delivery (fake), dashboard shows it.
4. Switch Kamla back to Browser phone → `/call/1` rings on "Ring now"; the browser call still works end to end (text path).
5. Doctor report renders. Screenshot each step; fix anything broken, rerun.
The real Twilio call on stage SIMs stays in Task 11.

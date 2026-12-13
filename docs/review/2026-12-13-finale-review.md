# Finale review: scalability, safety and stage readiness (13 Dec 2026)

Six reviewers ran in parallel, read-only, each on one area: backend scalability, call-engine safety, telephony and latency, security and privacy, frontend demo UX, and pitch readiness. Every finding below was checked in the code. **Fixed** means it was changed on this branch. **Ops** means a setting or step for the team on stage day. **Later** means it is part of the post-finale story.

## 1. Stage blockers (do these before going on)

| # | Finding | Where | Status |
|---|---|---|---|
| S1 | **"Ring now" after 15:00 starts an *evening* call.** In the seed data only Metformin is an evening medicine, and sleep and appetite are skipped in the evening, so the call ends after the second answer. | `routers/calls.py:25`, `call_engine.py:362` | **Ops**: set `WELLBEING_EVERY_CALL=true` on Render, and move Kamla's *morning* time when scheduling. Runbook updated. |
| S2 | **Runbook lines 9–11 ("Chaar", "Haan", "Haan") no longer exist.** There is no stock question any more, so the call says goodbye after line 8. | `docs/finale-runbook.md` | **Fixed** (runbook) |
| S3 | **A red flag asks a confirmation first** ("…kya abhi aisa ho raha hai?"). The alert, WhatsApp and the family call fire only after "Haan" or silence. | `call_engine.py:315-337` | **Fixed** (runbook and README) |
| S4 | **The daily dial cap of 12 per patient includes rehearsals and retries.** The finale call can be refused with `dial_cap`. | `services/scheduler.py:17` | **Fixed**: `DAILY_DIAL_CAP` env setting. **Ops**: raise it today. |
| S5 | **Render free tier sleeps.** The scheduler loop sleeps with it, and the TTS cache in `/tmp` is wiped, which adds about 2 s per turn for minutes after a wake. | `render.yaml`, `warmup.py` | **Ops**: open `/dashboard` at T-15 min and keep it open (it polls every 5 s). Make one throwaway browser call. Use "Ring now" as the main path. |
| S6 | **"Hello?" on pickup can cut the greeting.** Twilio frames queue while the greeting is prepared, then count as barge-in. | `routers/twilio_stream.py:234` | **Fixed**: the caller is not heard until the first line has started. **Ops**: answer and wait anyway. |
| S7 | **Twilio signature check is off on the live API** (`/health/providers` reports `signature_check:false`). | Render env | **Ops**: set `TWILIO_AUTH_TOKEN`, then do one real test call. If it fails, unset the token (runbook fallback). |

## 2. Safety (CLAUDE.md rules 1–4)

Verified correct: no LLM text reaches the patient as speech. The red-flag check runs on every turn, even when no LLM is available. Below 0.6 confidence there is one re-ask, then `unclear` is saved and the family is alerted. There are no stuck states. 407 tests pass.

| # | Finding | Status |
|---|---|---|
| R1 | BP written with a slash ("BP 180/110") raised nothing, because "180/110" was one token. | **Fixed** with tests |
| R2 | Sugar below 30 ("sugar 25") was dropped as a "tablet count". | **Fixed** with tests: after the word sugar, values from 15 up count |
| R3 | Breathlessness missed in Marathi ("shwas gheta yet nahi") and romanized Tamil ("moochu vida mudiyala"). "heart mein pain" was missed. | **Fixed** with tests |
| R4 | Nothing stops two turns for the same call running at once (a network retry gives last-write-wins, or a 500 on the unique constraint). | Later: `SELECT … FOR UPDATE` on the call row |
| R5 | A second miss on sleep, appetite or "since when" moves on without saving `unclear`. | Later |

## 3. Scalability

**What is already right:** every route is a sync `def`, so it runs in the thread pool. The phone WebSocket moves blocking work off the event loop. `pool_pre_ping` is on. The scheduler holds a Postgres advisory lock, so only one instance dials. Every httpx provider call has a timeout. Stale calls are closed after a restart.

| # | Finding | Status |
|---|---|---|
| B1 | Twilio REST client had **no HTTP timeout**. One hung request froze the scheduler thread and the single alert worker, while holding `_place_lock`. | **Fixed**: 10 s timeout |
| B2 | A DB connection stays checked out across STT → LLM → TTS (pool 5+5). About 10 turns at once starve the dashboard. | Later: commit before calling providers |
| B3 | Undelivered red-flag alerts live in an in-memory queue. A restart loses them. | **Fixed**: re-queued on startup |
| B4 | `GET /patients` writes (`ensure_due_calls`) and runs about 8 queries per patient on every 5 s poll. | Later |
| B5 | No indexes on `calls/dose_events/alerts(patient_id, status, created_at)`. | Later (needs a migration on Supabase) |
| B6 | Boot warm-up voices about 40 lines × 2 formats per patient into `/tmp`. | Later: object storage, warm per patient before their call |
| B7 | Per-process state (`_place_lock`, TTS files on local disk) breaks with more than one instance. | Later |

**Scale story for judges.** The engine is deterministic and stateless per turn. Call state is a Postgres row, and one advisory-locked scheduler is the only place a call is placed, so the API scales out behind a load balancer. To go from hundreds to 100k patients:
- the scheduler queries only due calls through an indexed `next_call_at`;
- dialling moves onto a queue with idempotency keys;
- audio and the TTS cache move to object storage.

The red-flag rule makes no network call, so it scales for free. The real cost is per-call AI and telephony, not our compute.

## 4. Security and privacy

| # | Finding | Status |
|---|---|---|
| P1 | **No auth on any route.** Anyone can read patients, transcripts and phone numbers. Anyone can PATCH a phone number and hit `/ring`, which is toll fraud on our Twilio account. | **Fixed (partial)**: dialled numbers are limited to `ALLOWED_DIAL_PREFIXES` (default `+91`). Later: a token on every route. |
| P2 | Twilio webhooks are unsigned when `TWILIO_AUTH_TOKEN` is unset. | **Ops** (S7) |
| P3 | The LLM's free-text `extra` field can reach the family on WhatsApp. | **Fixed**: capped at 200 characters, URLs stripped |
| P4 | Verbatim patient text was written to logs. | **Fixed**: redacted in `nlu.py` |
| P5 | CORS allows any `*.vercel.app`, with credentials. | Later: pin to the production origin |
| P6 | No rate limits on paid STT, LLM and TTS routes. Audio and transcripts are kept forever. | Later |

Checked and clean: file serving (`^[0-9a-f]{40}$`), secrets in git, `.env.example`, `render.yaml` (`sync:false`), and the frontend (only `NEXT_PUBLIC_API_URL`).

**Privacy answer for judges.** Every spoken line is a fixed template. The red-flag check is a fixed rule, and model output is held to a strict schema checked against the patient's own medicines. No secrets or recordings are in the public repo, and dialling is limited to Indian numbers. This demo has no login. Production adds per-family auth with roles, signed webhooks, rate limits, encryption at rest, audio retention limits, and DPDP-Act consent.

## 5. Frontend on stage

| # | Finding | Status |
|---|---|---|
| F1 | A cold backend left a tiny "Loading…" for about 50 s, because fetch had no timeout. | **Fixed**: 15 s timeout on reads, and a big "Waking up the server…" message after 4 s |
| F2 | "Ring now" had no error handling, and its label stayed "Ringing…" forever. | **Fixed** |
| F3 | A second call briefly showed the last call's final line. | **Fixed** |
| F4 | `/live/[id]` was a black screen until the first fetch. | **Fixed**: shows "Connecting…" |
| F5 | One failed turn ends the call ("Connection problem"). | Later (the turn loop is subtle) |
| F6 | Polls can overlap during a cold start. | **Fixed**: a tick is skipped while one is still running |
| F7 | Text from 10 to 13 px is hard to read on a projector. | **Ops**: zoom the browser to 125–150% |

## 6. Pitch

**Lead with:**
1. The engine picks every line; the LLM only classifies.
2. The red-flag rule needs no AI and confirms before ending the call.
3. Held-out eval (offline, 86 answers): 79% correct / 14% re-asked / 7% wrong, **0 false "taken"**, 11 of 12 red flags caught, 0 false red flags.
4. Works with no AI key at all.
5. A real phone rings, and the family gets WhatsApp plus a call.
6. A new language is one YAML file.
7. Measured latency: about 3 s per turn, with cached lines.

**Weak spots and answers:**
- **Wispr Flow.** The design named it as the primary STT, but there is no provider. Say: STT is pluggable by name in `STT_PROVIDERS`; Sarvam won on accented Hindi in our tests.
- **Cloud LLM accuracy is not measured.** Run `eval.run_nlu --llm openai --allow-paid` (costs cents).
- **No cost-per-call number.** Compute it from about 11 turns × (STT + LLM) + Twilio India per-minute + WhatsApp.

**Docs a judge could catch** (fixed):
- `engine/ack.py` does not exist.
- The test count was out of date.
- README said "calls are simulated" and "no cron".
- README said a red flag "ends the call" with no confirmation.

# Finale runbook: Anvaya on a real phone

Placeholders only: write real numbers on paper, never in this file. Patient phone = `+91XXXXXXXXXX`, caregiver phone(s) = `+91XXXXXXXXXX`.

## Pre-show checklist

- [ ] Twilio balance is enough for a dozen calls plus WhatsApp (Console > Billing).
- [ ] Each caregiver phone sent the WhatsApp sandbox join message (`join <code>`) to the sandbox number **this morning**.
- [ ] Supabase project is awake (open the dashboard; the DB answers) and `DATABASE_URL` is the direct/session URL, not port 6543.
- [ ] Render service is up (hit `/health` once to wake it).
- [ ] `GET <PUBLIC_API_URL>/health/providers` shows `telephony: true`, `whatsapp: true`, `public_url` set, `signature_check: true`, `twilio_fake: false`, an empty `warnings` list, and the expected `stt` / `tts` / `nlu`. `signature_check` must be `true` for a public URL (otherwise webhooks and the media stream are open to anyone).
- [ ] Fallback: if every phone stream is rejected after setting `TWILIO_AUTH_TOKEN`, unset `TWILIO_AUTH_TOKEN` and redeploy (the signature check on the WebSocket handshake is unverified against real Twilio).
- [ ] Kamla is on **Real phone** (patient settings), her number is the stage SIM.
- [ ] Render env: `WELLBEING_EVERY_CALL=true` (otherwise an *evening* call skips sleep and appetite and ends after Metformin; "Ring now" after 15:00 IST starts an evening call).
- [ ] Render env: `DAILY_DIAL_CAP=50` (the default 12 counts today's rehearsals and retries; the finale call would be refused with `dial_cap`). `ALLOWED_DIAL_PREFIXES` stays `+91`.
- [ ] **No deploys in the last 30 minutes** (a restart drops a live call and empties the voice cache).
- [ ] Open `/dashboard` at T-15 min and **keep the tab open**: its polling keeps the free Render instance (and its scheduler) awake. Make one throwaway browser call to fill the voice cache.
- [ ] Kamla's **morning** call time is set **two minutes ahead** of the planned start; the scheduler then rings by itself. Treat **Ring now** as the main path, the scheduler as a bonus.
- [ ] Phone volume up, speakerphone on, do-not-disturb off, test call answered once.

## Demo lines (Hindi, Kamla)

Same script as the README demo. **Pick up and stay silent until Anvaya speaks** (a "Hello?" said before the greeting is now ignored, but waiting is still cleaner). Then say in order:

1. "Haan bolo"
2. "Haan le li" (Metformin)
3. "Nahi li" (Amlodipine)
4. "Chakkar aata hai isse"
5. "Do din se"
6. "Haan le li" (Thyroxine)
7. "Theek" (sleep)
8. "Theek" (appetite) → Anvaya says goodbye. (There is no stock question any more: low Amlodipine stock goes straight to a family alert.)

Red-flag moment: during a call say "Seene mein dard ho raha hai". **Anvaya first asks whether it is happening right now: answer "Haan"** (silence also counts as yes). Then expect the WhatsApp alert and Rohan's phone ringing with the urgent message, and the URGENT alert on the dashboard.

## Fallbacks (in order)

1. **Ring now** from the dashboard if the scheduled call did not come.
2. **Browser phone**: set Kamla to "Browser phone", press Ring now, Accept on "Their phone", speak the same lines into the laptop mic.
3. **Dashboard-only alert**: say the red-flag sentence on the browser phone and show the alert on the dashboard; narrate that WhatsApp and the call go to the family in production.

## Step 4: real-call rehearsal log

Fill in by hand on the stage SIMs. Leave blank until run.

| Run | Date / time | Scenario | Result (pass / fail) | Notes (mis-hears, cut-offs, latency) |
|---|---|---|---|---|
| 1 | | Full Hindi script | | |
| 2 | | Full Hindi script | | |
| 3 | | Full Hindi script | | |
| 4 | | Full Hindi script | | |
| 5 | | Full Hindi script | | |
| 6 | | Red-flag sentence: WhatsApp arrives, son's phone rings | | |
| 7 | | Decline the call: retry scheduled | | |
| 8 | | Speakerphone next to crowd-noise speaker | | |

Tuning from the speakerphone runs:

| Setting | Default | Tried | Chosen | Why |
|---|---|---|---|---|
| `PHONE_BARGE_IN` | true | | | |
| `listen_barge_ms` | 400 | | | |
| `listen_barge_peak` | 0.6 | | | |
| other `listen_*` | | | | |

Sarvam accuracy on saved utterances (same recordings, both sample rates):

| Utterances compared | 8 kHz correct | 16 kHz correct | Default chosen |
|---|---|---|---|
| | | | |

# Anvaya: notes for Claude Code (and humans)

Anvaya is a voice companion that calls older patients about their medicines, records what they say and alerts their family. Build for the Scaler × Wispr Flow "India Runs on Voice" finale (13 Dec 2026). The product brief is `docs/brief.md`; the design is `docs/superpowers/specs/2026-11-30-anvaya-design.md`.

## Layout

- `backend/` FastAPI + SQLAlchemy. All logic lives here.
  - `app/engine/call_engine.py`: the deterministic call script (state machine). **It decides every question.**
  - `app/engine/nlu.py`: an LLM turns one patient answer into strict JSON `{intent, medicine_id, status, reason, symptoms[], value, confidence}`. Nothing else.
  - `app/engine/templates.py`: every line Anvaya speaks, per language (hi, ta, mr, en).
  - `app/engine/keywords.py`: the fixed red-flag and number rules.
  - `app/engine/offline_nlu.py`: keyword classifier used when no LLM can answer (no key, no internet, all failed).
  - `app/providers/`: speech-to-text, text-to-speech and LLM providers (Sarvam, OpenAI, Gemini, and opt-in local Ollama), tried in the order given by `STT_PROVIDERS`, `TTS_PROVIDERS` and `LLM_PROVIDERS`.
  - `eval/`: the accuracy eval. `nlu_cases.jsonl` is the tuning set, `nlu_heldout.jsonl` the held-out set (**never tune rules against it**), `run_nlu.py` the runner, and `RESULTS.md` the latest numbers.
  - `app/services/`: stock, retries, scheduler, report, today view.
  - `app/routers/`: REST API.
- `frontend/` Next.js 14 + Tailwind. UI only: phone screen `/call/[id]`, family dashboard `/dashboard`, doctor report `/report/[id]`.
- `docker-compose.yml`: db (Postgres 16), api (:8000), web (:3000).

## Commands

```bash
# backend
cd backend && uv venv -p 3.12 .venv && uv pip install -p .venv -r requirements.txt
.venv/bin/pytest -q                      # ~430 tests, <10 s, no API keys or credits used
.venv/bin/python -m eval.run_nlu --set heldout   # accuracy eval, offline, free (--llm openai needs --allow-paid)
.venv/bin/uvicorn app.main:app --reload  # SQLite unless DATABASE_URL is set

# frontend
cd frontend && npm ci && npm run build   # build also type-checks

# everything
docker compose up --build
```

## Rules every change must keep

1. **The engine picks every line Anvaya speaks.** The LLM only classifies answers. Never let LLM output reach the patient as free speech. Spoken lines are fixed templates in `app/locales/<code>.yaml`; acknowledgements come from the fixed `acks` table.
2. **Never diagnose, change a dose, or tell a patient a symptom is fine.**
3. **The red-flag check is a fixed rule** (`keywords.py` plus the reading limits). It must not depend on an LLM being up.
4. **Unsure means "unclear", never a guess.** Below confidence 0.6, re-ask once, then save `unclear` and tell the family.
5. **Tests never call paid APIs.** The `offline_llm` fixture in `tests/conftest.py` swaps in the offline keyword classifier (`app/engine/offline_nlu.py`). New behaviour comes with tests.
6. **No secrets or patient audio in git.** The repo is public. `.env`, recordings (`*.wav`, `*.webm`, `*.mp3`, `*.m4a`) and `eval/audio/` are ignored. CI fails if an audio file is committed.

## How we work

- **`harsh/finale` is the base branch for finale work, not `main`.** `main` is what the live site deploys; leave it alone.
- Branch off `harsh/finale` for each workstream (for example `harsh/ws1-wispr`, `ws3-eval`) and open PRs into `harsh/finale`.
- **Never push to `main`, never merge into `main`.** Harsh or Ayush decide when `harsh/finale` goes to `main`.
- PRs that touch `backend/app/engine/` need a review from Ayush.
- Each PR description says what changed, how it was tested, and includes a screenshot or recording for UI changes.
- CI (`.github/workflows/ci.yml`) runs the backend tests, the frontend build and the no-audio check on every PR and on every push to `harsh/**` and `ws*` branches.

## Integration points

- **New speech-to-text provider (for example Wispr Flow):** add a module in `app/providers/` and register it in `providers/speech.py`. It is selected by name in `STT_PROVIDERS`, and a provider without its key is skipped.
- **New call channel (for example a phone line):** convert audio to text and call `CallEngine.handle(text, event, confidence)`, exactly as `POST /calls/{id}/turn` in `routers/calls.py` does for the browser. Do not fork the engine.

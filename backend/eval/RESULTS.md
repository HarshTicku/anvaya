# Answer-understanding accuracy (offline numbers re-run 13 Dec 2026)

`python -m eval.run_nlu` runs each written patient answer through `nlu.classify()`, the same function a live call
uses, including the fixed red-flag check. Answers are in Hindi, Hinglish, Tamil (script and romanised), Marathi
and English.

- **Tuning set** (`nlu_cases.jsonl`, 287 answers, 241 scored): the keyword rules were fixed against these, so its
  numbers are optimistic.
- **Held-out set** (`nlu_heldout.jsonl`, 100 answers, 86 scored): written before any run and never tuned on.
  **Quote these.**

Anvaya no longer asks for pill counts, so the runner skips the pill-count and read-back cases (`number` and
`confirm`). That is why fewer answers are scored than the files hold.

"Re-asked" means the answer was read as unclear, so Anvaya asks again: this is slower but safe. "Wrong" means a
field was misread.

## Offline keyword classifier

This is what answers when no LLM can (no key, no internet, every model failed).

| | Correct | Re-asked | Wrong | False "taken" | Red flags caught | False red flags |
|---|---|---|---|---|---|---|
| Before this work, tuning set | 79% | 10% | 10% | 8 | 19 of 33 | 2 |
| Now, tuning set (241) | 95% | 5% | 0% | 0 | 33 of 33 | 0 |
| **Now, held-out set (86)** | **79%** | **14%** | **7%** | **0** | **11 of 12** | **0** |

The red-flag check runs on every answer, even when an LLM answers. Before these fixes:

- "saans phoolti hai", "chhatit dukhtay", "dham lagtay" and "I can't breathe" were not caught.
- "seene mein dard nahi hai" and "no chest pain, just tired" raised a false emergency, which ended the call with
  the 108 line.

The one held-out red flag still missed is Tamil "தலை சுத்தி கீழே விழுந்துட்டேன்" (dizzy and fell down). I
deliberately did not add it, so that the held-out set stays honest.

## Local models through Ollama (MacBook Air M3, 16 GB, free)

The table counts only the answers each model gave itself. Answers where the model timed out (10 s) and the
offline classifier answered instead are left out. The offline column scores the offline classifier on the same
cases.

| Model | Answers it gave | Correct | False "taken" | Offline on the same cases | Typical latency |
|---|---|---|---|---|---|
| qwen2.5:7b | 235 of 387 | 64% | 13 | 93%, 0 false "taken" | 3–5 s, rising to 8–10 s |
| gemma3:4b | 152 of 387 | 70% | 12 | 95%, 0 false "taken" | 8–10 s |

Neither local model caused a red-flag miss or a false red flag, because the fixed check covers both. They do record
doses as taken when the patient said otherwise, for example:

- "aadhi tod ke li" (took half)
- "bas abhi lene ja rahi thi" (was just about to take it)
- "illa saapdala" (Tamil: didn't eat it)

They are also too slow for a live call on this laptop.

**Decision:** `ollama` stays an opt-in provider (`LLM_PROVIDERS=ollama`, or after the cloud models) and is not in
the default chain. With no cloud model reachable, the offline classifier is faster and more accurate.

## Not measured yet

- **OpenAI and Gemini** (the default chain). The harness supports them but needs API credits:
  `--llm openai --allow-paid`. Run this before quoting cloud accuracy.
- **Speech-to-text errors.** These cases are written text. A real call adds transcription mistakes before this step.

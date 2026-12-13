# Languages

One file per language: `<code>.yaml`. Everything that differs between languages is in it.
To add a language, copy `en.yaml`, translate it, and add evaluation cases to `eval/`. No Python or TypeScript changes.

| Key | What it is |
|---|---|
| `code`, `order`, `name`, `native`, `bcp47` | Identity; `order` sorts the lists in the app |
| `stt_script`, `stt_mode`, `stt_hint` | How speech-to-text should write it down (`romanized` or `native`) |
| `voice`, `voice_fallback` | Optional TTS voice; a language whose browser voice can stand in |
| `family_marker` | Words in your lines that mean "I'll tell the family", so it is said once per reply |
| `time` | How a call time is spoken |
| `acks`, `words`, `lines` | Everything Anvaya says. `lines` are `[spoken, English gloss]` |
| `vocab` | What Anvaya listens for without AI, including the **emergency safety net** |
| `assistant` | Optional: the family dashboard in this language |
| `showcase` | Sample words the web app shows |

## Before using a new language with patients

- `vocab.red_flags` and `vocab.red_flag_pairs` decide whether an emergency is caught. Have a native speaker write
  them, with the ways people *deny* a symptom under `vocab.negation`, and add eval cases for both.
- Write lines without praise, sympathy or judgement (`tests/test_neutral.py` holds the banned phrases per language;
  add yours).
- Script: Indic scripts work as they are.
- Word lists are merged across languages, because patients mix them. Check a new word does not mean something else
  in another language.

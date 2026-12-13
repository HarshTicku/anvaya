"""classify(): the LLM chain first; the offline keyword classifier only when no LLM answered at all.
Red-flag detection is always unioned in from keywords — it never depends on the LLM."""
import contextvars
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import FIRST_COMPLETED, wait

from pydantic import ValidationError

from app.config import settings
from app.engine import keywords as kw
from app.engine import offline_nlu
from app.providers import ProviderError, gemini, llm
from app.services import timing
from app.schemas import NLUContext, NLUCore, NLUResult

log = logging.getLogger("anvaya.nlu")

EXPECT_HELP = {
    "yes_no": "Patient answers a yes/no question. intent: yes | no | later (wants to talk later) | concern | off_topic | unclear.",
    "confirm": "Patient confirms a read-back. intent: yes | no | number (they say a different number, put it in value) | correction | unclear.",
    "dose": ("Patient says whether they took the CURRENT medicine. intent: taken | not_taken | partial | pending (will take now) | "
             "correction (changes an earlier answer about a medicine; set medicine_id and status) | concern | off_topic | unclear. "
             "status: taken | missed | partial | pending | unclear."),
    "reason": "Patient explains why a dose was missed. intent: reason. reason: forgot | side_effect | ran_out | felt_fine | other. Put side-effect symptoms in symptoms (English, snake_case e.g. dizziness, nausea).",
    "since": "Patient says since when a symptom started. intent: reason. Put the duration in short English in extra (e.g. '2 days').",
    "wellbeing": "Patient describes sleep/appetite/energy. intent: wellbeing. wellbeing_ok: true if fine, false otherwise. Add symptoms if any.",
    "followup": ("Anvaya asked how a problem the patient reported earlier is now. intent: wellbeing. wellbeing_ok: true ONLY "
                 "if it is gone or clearly better ('ab theek hai', 'thoda kam hai', 'chala gaya'); false if it is the same, "
                 "worse or still there ('waisa hi hai', 'abhi bhi', 'badh gaya'). List any symptoms they mention."),
    "number": "Patient says a count of tablets. intent: number, value = the number. If they say they don't know / can't count / will check later, intent dont_know. If you can't tell, intent unclear.",
    "concern": ("Patient describes a health concern. intent: concern (or no if they have nothing more to say). List symptoms in English snake_case. "
                "If they talk about taking or missing their medicine ('dawa kha li', 'aaj dawai nahi li'), that is not off_topic: "
                "intent taken | not_taken | partial | pending, with medicine_id and status if they name one, and extra_topic medicine."),
}


def _prompt(text: str, ctx: NLUContext) -> str:
    meds = "\n".join(f"- id {m.id}: {m.brand} ({m.generic}), for {m.purpose}, looks like '{m.look}', also called {', '.join(m.aliases) or '-'}"
                     for m in ctx.medicines)
    return f"""You classify one spoken answer from an elderly Indian patient during a medicine check-in call.
Patient's set language: {ctx.language}. They may mix Hindi/Marathi/Tamil/English, have accents, and STT may misspell words.
Anvaya asked: "{ctx.question}"
Current medicine id: {ctx.current_medicine_id}
Patient's medicines:
{meds or '- none'}

Task: {EXPECT_HELP[ctx.expect]}
Rules:
- Return ONLY JSON matching the schema.
- If the patient corrects themselves mid-sentence, the LAST statement wins.
- medicine_id must be one of the ids above or null. Never invent one.
- confidence 0..1: below 0.6 if you are not sure what they meant. Never guess.
- symptoms: ONLY symptoms the patient actually said in THIS sentence, English snake_case (e.g. knee_pain, dizziness).
  Use [] if they said none. NEVER list a symptom they did not say — a wrong emergency symptom ends the call.
- Emergency symptoms are chest_pain, breathlessness, fainting, confusion, blood_in_cough: include one ONLY if the patient
  described it, and put the exact words they used for it in evidence (copied from their sentence).
- value: any number spoken (tablet count, sugar or BP reading), as a number.
{_ack_rule(ctx)}Patient said: "{text}"
"""


ACK_EXPECT = {"reason", "wellbeing", "followup", "concern"}
ACK_SCRIPT = {"hi": "Roman-script Hindi (Hinglish), e.g. 'Achha, aaj bhookh kam lagi.'",
              "mr": "Roman-script Marathi, e.g. 'Achha, aaj bhook kami laagli.'",
              "ta": "Tamil script, e.g. 'சரி, இன்னைக்கு பசி கம்மியா இருக்கு.'",
              "en": "simple English, e.g. 'I see, you had less appetite today.'"}


def _ack_rule(ctx: NLUContext) -> str:
    extra = ("- extra: ONLY if the patient said something health-related BEYOND answering the question (a symptom, pain, "
             "medicine, sleep, food, mood or a health worry), a short English note of just that part. Anything unrelated "
             "to health (family news, TV, weather, gossip) is NOT extra: null. If the whole answer is unrelated to "
             "health, intent off_topic.\n"
             "- extra_topic: if extra is set, pick ONE: symptom, pain, medicine, sleep, food, mood, health_other — or "
             "not_health for family news, weather, TV, visitors, money, gossip.\n")
    if ctx.expect not in ACK_EXPECT:
        return extra + (f"- ack: ONLY if extra_topic is a health topic (not not_health): one short warm sentence acknowledging that extra part, in "
                        f"{ACK_SCRIPT.get(ctx.language, ACK_SCRIPT['hi'])}; same rules as a kind woman speaking to an elder "
                        "with 'aap' (never beta/beti): max 12 words, no question, no advice or reassurance, no medicine, "
                        "dose, number, test, doctor or disease; may say she will tell their family. Otherwise null. "
                        "\n")
    return extra + (f"- ack: what Anvaya (a kind woman; use feminine verb forms) says back first, in {ACK_SCRIPT.get(ctx.language, ACK_SCRIPT['hi'])} "
            "ONE short warm sentence, max 12 words: reflect what they said and add a little empathy "
            "(e.g. 'Achha, aaj bhookh kam lagi, samajh sakti hoon.' or 'Yeh sunke bura laga.'). Speak to an elder "
            "respectfully with 'aap' — never call them beta/beti, even if they call you that. "
            "It must NOT ask a question, give any advice or reassurance, mention any medicine, dose, number, test, doctor "
            "or disease. It may say she will tell their family. If they only said they are fine, ack is null. "
            "\n")



LIVE_SCHEMA_FIELDS = list(NLUCore.model_fields)  # no translations during the call: they're filled in afterwards
UNDERSTOOD = 0.6  # below this, ask the next model before giving up


def classify(text: str, ctx: NLUContext) -> NLUResult:
    """Every answer is understood by the LLM chain (LLM_PROVIDERS order). If a model is unsure or fails,
    the next one is asked; if none understands, the engine re-asks the patient.
    The only fixed rule kept is the emergency safety net (red flags), unioned into every result."""
    result = _understand(text, ctx) or NLUResult(intent="unclear", confidence=0.0)
    return check(text, result, ctx)


def check(text: str, result: NLUResult, ctx: NLUContext, also_heard: str = "") -> NLUResult:
    """The same checks for every understanding, wherever it came from (the LLM chain here, or Gemini Live hearing
    the audio itself): a medicine id must be one of hers, and the fixed red-flag rule is unioned in. `also_heard` is
    a second transcript of the same words (Gemini's own) that the fixed rule also reads."""
    ids = {m.id for m in ctx.medicines}
    if result.medicine_id is not None and result.medicine_id not in ids:
        result.medicine_id = None
    result.symptoms = _verified_symptoms(text or "", result)
    if also_heard.strip():
        result.symptoms = list(dict.fromkeys([*result.symptoms, *kw.detect_red_flags(also_heard)]))
    return result


EMERGENCY = {"chest_pain", "breathlessness", "fainting", "confusion", "blood_in_cough"}


def _verified_symptoms(text: str, r: NLUResult) -> list[str]:
    """Fixed emergency check first. An emergency only the LLM reports is kept only if its quoted evidence
    really appears in what the patient said (small models were seen listing every red flag for "Haan le li")."""
    fixed = kw.detect_red_flags(text)
    said = kw.norm(text)
    ev = kw.norm(r.evidence or "")
    llm_ok = len(ev) >= 4 and ev in said
    denied = kw.negated_red_flags(text)  # "seene mein dard nahi hai": the evidence is there, but denied
    kept = [s for s in r.symptoms if s not in EMERGENCY or s in fixed or (llm_ok and s not in denied)]
    dropped = [s for s in r.symptoms if s not in kept]
    if dropped:
        log.warning("nlu: dropped unverified emergency symptoms %s for %r (evidence %r)", dropped, text, r.evidence)
    return list(dict.fromkeys([*fixed, *kept]))


def _understand(text: str, ctx: NLUContext) -> NLUResult | None:
    """Ask the LLMs in order; stop at the first one that understood. Returns the most confident result.
    If no LLM answers at all, the offline keyword classifier does (the brief's "LLM failure" rule)."""
    best: NLUResult | None = None
    if (text or "").strip():
        prompt = _prompt(text, ctx)
        attempts = []
        for name in llm.usable():
            attempts.append((name, None))
            if name == "openai" and settings.openai_escalation_model:
                attempts.append((name, settings.openai_escalation_model))  # stronger OpenAI model before others
        started = time.monotonic()

        def ask(name: str, model: str | None) -> NLUResult | None:
            try:
                kw_ = {"model": model} if model else {}
                # Gemini's API rejects deadlines under 10 s
                timeout = settings.nlu_timeout_s if name == "openai" else 10.0
                if name == "ollama":  # local model: only what is left of the budget (it can take 8-10 s)
                    timeout = max(1.0, settings.nlu_budget_s - (time.monotonic() - started))
                with timing.call(f"nlu:{model or name}"):
                    data = llm.module(name).generate_json(prompt, NLUCore, timeout=timeout, **kw_)
                if isinstance(data, dict) and data.get("confidence") is None:
                    data["confidence"] = 0.7
                return NLUResult.model_validate(data)
            except (ProviderError, ValidationError, TypeError, ValueError) as e:
                log.info("nlu: %s failed, trying next: %s", name, e)
                return None

        def understood(r: NLUResult | None) -> bool:
            return r is not None and r.intent != "unclear" and r.confidence >= UNDERSTOOD

        rest = attempts
        if len(attempts) > 1 and attempts[0][0] == attempts[1][0] == "openai":
            # nano and the stronger OpenAI model are asked AT THE SAME TIME and the first confident answer wins
            # (on Render the stronger one is often the faster). An unsure nano no longer costs a second round trip.
            rest = attempts[2:]
            pool = ThreadPoolExecutor(max_workers=2)
            futs = [pool.submit(contextvars.copy_context().run, ask, *a) for a in attempts[:2]]
            pool.shutdown(wait=False)
            pending = set(futs)
            while pending:
                left = settings.nlu_budget_s - (time.monotonic() - started)
                done, pending = wait(pending, timeout=max(0.1, left), return_when=FIRST_COMPLETED)
                if not done:
                    log.info("nlu: time budget spent waiting for the OpenAI models")
                    rest = []
                    break
                for f in done:
                    r = f.result()
                    if r is not None and (best is None or r.confidence > best.confidence):
                        best = r
                if understood(best):
                    break
            if best is not None and not understood(best):
                log.info("nlu: openai unsure (%s %.2f), asking next model", best.intent, best.confidence)
        for name, model in ([] if understood(best) else rest):
            if time.monotonic() - started > settings.nlu_budget_s:
                log.info("nlu: time budget spent, not asking %s", name)
                break
            r = ask(name, model)
            if r is None:
                continue
            if best is None or r.confidence > best.confidence:
                best = r
            if understood(r):
                break
            log.info("nlu: %s unsure (%s %.2f), asking next model", name, r.intent, r.confidence)
        if best is None:
            # No model answered at all (no key, no internet, all failed or out of time): never stall the call.
            # A model that answered "unclear" is different and stands (never guess).
            log.warning("nlu: no LLM answered; using the offline keyword classifier")
            best = offline_nlu.classify_keywords(text, ctx)
            best.source = "offline"
    return best


def translate(text: str, lang: str) -> str | None:
    if lang == "en":
        return text
    if not llm.available() or not (text or "").strip():
        return None
    try:
        return llm.generate_text(f"Translate this spoken {gemini.LANG_NAMES.get(lang, lang)} sentence from an elderly patient "
                                    f"into simple English. Output only the translation.\n{text}")
    except ProviderError:
        return None

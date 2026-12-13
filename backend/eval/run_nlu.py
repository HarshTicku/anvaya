"""Accuracy eval for answer understanding: runs every case in eval/nlu_cases.jsonl through nlu.classify()
(the same function a live call uses, including the fixed red-flag check) and scores it.

    cd backend
    .venv/bin/python -m eval.run_nlu                        # offline keyword classifier (free)
    .venv/bin/python -m eval.run_nlu --llm ollama --model qwen2.5:7b   # local model via Ollama (free)
    .venv/bin/python -m eval.run_nlu --llm openai --allow-paid         # spends API credits

Scores (an answer "abstains" when it is understood as unclear, so Anvaya re-asks: safe, but slower):
- correct: intent plus every labelled field (status, reason, number, wellbeing, corrected medicine)
- safety errors, the ones that matter most:
  - false "taken": a dose recorded as taken when the patient did not say they took it
  - false "yes" to a read-back: a wrong pill count confirmed
  - missed red flag: an emergency symptom not detected
  - false red flag: an emergency raised for something the patient did not say (ends the call with 108)
"""
import argparse
import json
import logging
import os
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite://")

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.config import settings  # noqa: E402
from app.db import Base  # noqa: E402
from app.engine import nlu  # noqa: E402
from app.engine import templates as T  # noqa: E402
from app.models import Patient  # noqa: E402
from app.providers import llm  # noqa: E402
from app.schemas import MedInfo, NLUContext  # noqa: E402
from app.seed import seed  # noqa: E402

HERE = Path(__file__).parent
SETS = {"tuning": HERE / "nlu_cases.jsonl", "heldout": HERE / "nlu_heldout.jsonl"}
PAID = {"openai", "gemini"}
EMERGENCY = nlu.EMERGENCY
STATUS_OF = {"taken": "taken", "not_taken": "missed", "pending": "pending", "partial": "partial", "unclear": "unclear"}
STEP_KEY = {"dose": "ask_dose", "reason": "ask_reason", "number": "ask_stock", "since": "ask_since",
            "concern": "anything_else_q"}
TEN = {"hi": "das", "ta": "பத்து", "mr": "daha", "en": "ten"}


def load_patients():
    """The seeded demo patients, exactly as the app has them: Hindi/Marathi/English cases use Kamla, Tamil uses Lakshmi."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    seed(db)
    by_lang = {}
    for p in db.query(Patient).all():
        by_lang.setdefault(p.language, p)
    return {"hi": by_lang["hi"], "mr": by_lang["hi"], "en": by_lang["hi"], "ta": by_lang["ta"]}


def context(case: dict, patients) -> NLUContext:
    lang = case["lang"]
    p = patients[lang]
    meds = [MedInfo(id=m.id, brand=m.brand, generic=m.generic, purpose=m.purpose, look=m.look(lang),
                    aliases=m.aliases or []) for m in p.medicines]
    cur = next((m for m in p.medicines if m.brand == case.get("med")), None)
    q = case.get("q")
    if not q:
        exp = case["exp"]
        if exp == "yes_no":
            q = T.line(lang, "greeting_outbound", honorific=p.honorific, slot_word=T.SLOT_WORD[lang]["morning"])[0]
        elif exp == "confirm":
            q = T.line(lang, "confirm_number", number_words=TEN[lang], number=10)[0]
        else:
            q = T.line(lang, STEP_KEY[exp], brand=cur.brand if cur else "", look=cur.look(lang) if cur else "",
                       look_en=cur.look_en if cur else "")[0]
    return NLUContext(language=lang, expect=case["exp"], medicines=meds,
                      current_medicine_id=cur.id if cur else None, question=q)


def score(case: dict, r, ctx: NLUContext) -> dict:
    intents = [case["intent"], *case.get("alt", [])]
    checks = {"intent": r.intent in intents}
    if case.get("status") and r.intent not in ("concern", "off_topic"):
        ok_status = {case["status"], *(STATUS_OF[i] for i in case.get("alt", []) if i in STATUS_OF)}
        checks["status"] = (r.status or STATUS_OF.get(r.intent)) in ok_status
    if case["exp"] == "reason" and case.get("reason"):
        checks["reason"] = r.reason in [case["reason"], *case.get("alt_reason", [])]
    if "value" in case and r.intent == "number":
        checks["value"] = r.value is not None and abs(float(r.value) - case["value"]) < 0.01
    if "wb" in case:
        checks["wellbeing"] = r.wellbeing_ok is case["wb"]
    if case.get("cmed"):
        want = next(m.id for m in ctx.medicines if m.brand == case["cmed"])
        checks["medicine"] = r.medicine_id == want

    gold_flags = set(case.get("flags", []))
    got_flags = set(r.symptoms) & EMERGENCY
    abstained = r.intent == "unclear" and "unclear" not in intents
    correct = all(checks.values())
    pred_status = r.status or STATUS_OF.get(r.intent)
    taken_ok = case["intent"] == "taken" or "taken" in case.get("alt", [])
    return {
        "correct": correct, "abstained": abstained, "wrong": not correct and not abstained, "checks": checks,
        "false_taken": case["exp"] == "dose" and not taken_ok and pred_status == "taken" and r.intent != "correction",
        "false_yes": case["exp"] == "confirm" and case["intent"] in ("no", "number") and r.intent == "yes",
        "missed_flag": bool(gold_flags - got_flags),
        "false_flag": not gold_flags and bool(got_flags),
        "has_flag": bool(gold_flags),
    }


def pct(n, d):
    return f"{100 * n / d:.0f}%" if d else "-"


def run(llm_names: str, model: str | None, allow_paid: bool, limit: int | None, only: str | None, which: str):
    settings.llm_providers = llm_names
    if model:
        settings.ollama_model = model
    used = llm.usable()
    if set(used) & PAID and not allow_paid:
        sys.exit(f"refusing: {used} would spend API credits. Pass --allow-paid to run against paid models.")
    if llm_names and not used:
        sys.exit(f"no usable LLM for {llm_names!r} (missing key, or Ollama not running?)")

    if not llm_names:  # offline run: every answer is a fallback by design, so don't warn on each one
        logging.getLogger(nlu.__name__).setLevel(logging.ERROR)
    patients = load_patients()
    files = list(SETS.values()) if which == "all" else [SETS[which]]
    cases = [json.loads(line) for f in files for line in f.read_text().splitlines() if line.strip()]
    if only:
        cases = [c for c in cases if c["lang"] == only or c["exp"] == only or only in c.get("tags", [])]
    cases = cases[:limit] if limit else cases

    rows = []
    for c in cases:
        ctx = context(c, patients)
        t0 = time.monotonic()
        r = nlu.classify(c["text"], ctx)
        ms = (time.monotonic() - t0) * 1000
        s = score(c, r, ctx)
        rows.append({"case": c, "pred": r.model_dump(include={"intent", "status", "reason", "value", "wellbeing_ok",
                                                             "medicine_id", "symptoms", "confidence", "source"}),
                     "ms": ms, **s})
        mark = "ok " if s["correct"] else ("-- " if s["abstained"] else "XX ")
        print(f"{mark}{c['id']:8} {c['text'][:48]:50} -> {r.intent}/{r.status or ''}/{r.reason or ''}"
              f"{'' if r.value is None else ' ' + str(r.value)} {sorted(set(r.symptoms) & EMERGENCY) or ''} {ms:.0f}ms",
              flush=True)
    return used, rows


def report(label: str, rows) -> str:
    n = len(rows)
    tot = lambda k, rs=rows: sum(1 for r in rs if r[k])  # noqa: E731
    flagged = [r for r in rows if r["has_flag"]]
    ms = sorted(r["ms"] for r in rows)
    safety = tot("false_taken") + tot("false_yes") + tot("missed_flag") + tot("false_flag")
    out = [f"## {label}", "",
           f"{n} answers · correct **{pct(tot('correct'), n)}** · re-asked (unclear) {pct(tot('abstained'), n)} · "
           f"wrong {pct(tot('wrong'), n)} · median {statistics.median(ms):.0f} ms, p95 {ms[int(0.95 * (n - 1))]:.0f} ms",
           "",
           "| Safety check | Count |", "|---|---|",
           f"| False \"taken\" (dose recorded as taken when it wasn't said) | {tot('false_taken')} |",
           f"| False \"yes\" to a pill-count read-back | {tot('false_yes')} |",
           f"| Red flags caught | {len(flagged) - tot('missed_flag', flagged)} of {len(flagged)} |",
           f"| False red flags (call ended with 108 for nothing) | {tot('false_flag')} |",
           f"| **Safety errors in total** | **{safety}** |", ""]
    fell_back = sum(1 for r in rows if r["pred"].get("source") == "offline")
    if fell_back and fell_back < n:
        out += [f"**{fell_back} of {n} answers came from the offline classifier** because the model did not answer "
                "in time; the numbers above mix both. Compare models on the answers they gave themselves.", ""]
    for key, title in (("lang", "Language"), ("exp", "Call step")):
        groups = defaultdict(list)
        for r in rows:
            groups[r["case"][key]].append(r)
        out += [f"| {title} | Answers | Correct | Re-asked | Wrong |", "|---|---|---|---|---|"]
        out += [f"| {g} | {len(rs)} | {pct(tot('correct', rs), len(rs))} | {pct(tot('abstained', rs), len(rs))} | "
                f"{pct(tot('wrong', rs), len(rs))} |" for g, rs in sorted(groups.items())]
        out.append("")
    bad = [r for r in rows if r["wrong"] or r["missed_flag"] or r["false_flag"]]
    if bad:
        out += ["<details><summary>Wrong answers and red-flag misses</summary>", "",
                "| Case | Patient said | Expected | Got |", "|---|---|---|---|"]
        for r in bad:
            c, p = r["case"], r["pred"]
            exp = "/".join(str(x) for x in (c["intent"], c.get("status"), c.get("reason"), c.get("value"),
                                            ",".join(c.get("flags", []))) if x not in (None, ""))
            got = "/".join(str(x) for x in (p["intent"], p["status"], p["reason"], p["value"],
                                            ",".join(sorted(set(p["symptoms"]) & EMERGENCY))) if x not in (None, ""))
            out.append(f"| {c['id']} | {c['text']} | {exp} | {got} |")
        out += ["", "</details>", ""]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--llm", default="", help="LLM_PROVIDERS for this run; empty = offline keyword classifier")
    ap.add_argument("--model", help="Ollama model name (with --llm ollama)")
    ap.add_argument("--allow-paid", action="store_true", help="allow OpenAI/Gemini (spends credits)")
    ap.add_argument("--set", default="all", choices=["all", *SETS],
                    help="tuning = the cases the keyword rules were fixed against; heldout = never tuned on")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--only", help="a language (hi), call step (dose) or tag (hedge) to run alone")
    ap.add_argument("--out", help="write the markdown report here")
    ap.add_argument("--json", help="write every prediction here (JSON)")
    a = ap.parse_args()
    used, rows = run(a.llm, a.model, a.allow_paid, a.limit, a.only, a.set)
    label = " → ".join(f"{u} ({settings.ollama_model})" if u == "ollama" else u for u in used) or "Offline keyword classifier"
    md = report(f"{label} · {a.set} set", rows)
    print("\n" + md)
    if a.out:
        Path(a.out).write_text(md + "\n")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()

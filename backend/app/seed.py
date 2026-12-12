"""Idempotent demo data: two patients, three medicines each, 30 days of history."""
import random
from datetime import datetime, time, timedelta

from app import clock
from app.models import Alert, Call, Caregiver, DoseEvent, Medicine, Patient, StockCheck, Symptom
from app.services import stock


def _dt(d, hhmm: str, plus_min: int = 0) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return datetime.combine(d, time(h, m)) + timedelta(minutes=plus_min)


def seed(db) -> None:
    _seed_demo(db)
    _apply_demo_phones(db)


def _apply_demo_phones(db) -> None:
    """Real stage numbers come from env (DEMO_PATIENT_PHONE / DEMO_CAREGIVER_PHONE), never from git."""
    from app.config import settings
    kamla = db.query(Patient).filter_by(name="Kamla Sharma").first()
    if not kamla:
        return
    if settings.demo_patient_phone:
        kamla.phone, kamla.call_channel = settings.demo_patient_phone, "phone"
    if settings.demo_caregiver_phone and kamla.caregivers:
        kamla.caregivers[0].phone = settings.demo_caregiver_phone
    db.commit()


def _seed_demo(db) -> None:
    if db.query(Patient).first():
        return
    rng = random.Random(42)
    today = clock.now().date()

    kamla = Patient(
        name="Kamla Sharma", honorific="Sharma ji", language="hi", phone="+91 98260 00001", city="Indore",
        age=68, conditions=["Type 2 diabetes", "Hypertension", "Hypothyroidism"],
        call_times={"morning": "08:00", "evening": "20:00"},
        limits={"sugar_max": 250, "sugar_min": 70, "bp_sys_max": 160, "bp_sys_min": 90},
        notes="Dr. Mehta (12 Nov): continue all three. Amlodipine after breakfast. Recheck BP and fasting sugar on next visit.",
    )
    kamla.caregivers = [Caregiver(name="Rohan Sharma", relation="son", phone="+91 98220 00011", city="Pune")]
    kamla.medicines = [
        Medicine(brand="Metformin", generic="metformin", purpose="sugar", dose="500 mg",
                 look_hi="safed gol goli", look_en="white round tablet", look_mr="pandhri gol goli",
                 look_ta="வெள்ளை வட்ட மாத்திரை",
                 times=["morning", "evening"], stock=40,
                 aliases=["metphormin", "sugar wali", "sugar ki goli", "glycomet"]),
        Medicine(brand="Amlodipine", generic="amlodipine", purpose="BP", dose="5 mg",
                 look_hi="chhoti peeli goli", look_en="small yellow tablet", look_mr="lahan pivli goli",
                 look_ta="சிறிய மஞ்சள் மாத்திரை",
                 times=["morning"], stock=4, aliases=["bp wali", "amlo", "bp ki goli", "amlodip"]),
        Medicine(brand="Thyroxine", generic="levothyroxine", purpose="thyroid", dose="50 mcg",
                 look_hi="chhoti gulabi goli", look_en="small pink tablet", look_mr="lahan gulabi goli",
                 look_ta="சிறிய இளஞ்சிவப்பு மாத்திரை",
                 times=["morning"], stock=60, aliases=["thyroid wali", "thyronorm", "thyrox"]),
    ]

    lakshmi = Patient(
        name="Lakshmi Iyer", honorific="Lakshmi amma", language="ta", phone="+91 94430 00002", city="Madurai",
        age=72, conditions=["Type 2 diabetes", "Hypertension", "High cholesterol"],
        call_times={"morning": "08:30", "evening": "20:00"},
        limits={"sugar_max": 250, "sugar_min": 70, "bp_sys_max": 160, "bp_sys_min": 90},
        notes="Dr. Subramanian (5 Nov): Atorvastatin at night. Walk 20 minutes daily. Report any breathlessness immediately.",
    )
    lakshmi.caregivers = [Caregiver(name="Priya Iyer", relation="daughter", phone="+91 99000 00022", city="Bengaluru")]
    lakshmi.medicines = [
        Medicine(brand="Metformin", generic="metformin", purpose="sugar", dose="500 mg",
                 look_ta="வெள்ளை வட்ட மாத்திரை", look_en="white round tablet", look_hi="safed gol goli",
                 times=["morning", "evening"], stock=50, aliases=["metformin", "sugar maathirai", "சுகர் மாத்திரை"]),
        Medicine(brand="Telmisartan", generic="telmisartan", purpose="BP", dose="40 mg",
                 look_ta="நீள வெள்ளை மாத்திரை", look_en="long white tablet", look_hi="lambi safed goli",
                 times=["morning"], stock=24, aliases=["telma", "bp maathirai", "பிபி மாத்திரை"]),
        Medicine(brand="Atorvastatin", generic="atorvastatin", purpose="cholesterol", dose="10 mg",
                 look_ta="சிறிய மஞ்சள் மாத்திரை", look_en="small yellow tablet", look_hi="chhoti peeli goli",
                 times=["evening"], stock=18, aliases=["atorva", "cholesterol maathirai", "கொலஸ்ட்ரால் மாத்திரை"]),
    ]
    db.add_all([kamla, lakshmi])
    db.flush()

    k_amlo = next(m for m in kamla.medicines if m.brand == "Amlodipine")
    side_effect_days = {today - timedelta(days=d) for d in (1, 3, 6)}
    red_flag_day = today - timedelta(days=3)

    # ---- 30 days of dose events ----
    for p in (kamla, lakshmi):
        for d_off in range(30, 0, -1):
            d = today - timedelta(days=d_off)
            for m in p.medicines:
                for slot in m.times:
                    status, reason = "taken", None
                    if p is kamla and m is k_amlo and d in side_effect_days:
                        status, reason = "missed", "side_effect"
                    else:
                        r = rng.random()
                        if r < 0.08:
                            status, reason = "missed", rng.choice(["forgot", "forgot", "felt_fine", "ran_out"])
                        elif r < 0.11:
                            status = "partial"
                        elif r < 0.13:
                            status = "unclear"
                    if p is lakshmi and d == red_flag_day and slot == "evening":
                        status, reason = "pending", None
                    db.add(DoseEvent(patient_id=p.id, medicine_id=m.id, date=d, slot=slot,
                                     status=status, reason=reason))

    # ---- calls for the last 7 days ----
    for p in (kamla, lakshmi):
        for d_off in range(7, 0, -1):
            d = today - timedelta(days=d_off)
            for slot in ("morning", "evening"):
                start = _dt(d, p.call_times[slot], rng.randint(0, 4))
                outcome = "completed"
                if p is lakshmi and d == red_flag_day and slot == "evening":
                    outcome = "red_flag"
                transcript = _sample_transcript(p, slot, d in side_effect_days and p is kamla and slot == "morning", outcome)
                db.add(Call(patient_id=p.id, direction="outbound", slot=slot, status="completed",
                            scheduled_at=_dt(d, p.call_times[slot]), started_at=start,
                            ended_at=start + timedelta(seconds=rng.randint(70, 115)), attempt=1,
                            transcript=transcript, outcome=outcome, state={}))
    db.flush()

    # ---- symptoms ----
    for d in sorted(side_effect_days):
        db.add(Symptom(patient_id=kamla.id, name="dizziness", kind="side_effect", since="2 din se",
                       quote="Chakkar aata hai isse", quote_en="It makes me dizzy",
                       created_at=_dt(d, "08:02")))
    db.add(Symptom(patient_id=kamla.id, name="poor_sleep", kind="wellbeing",
                   quote="Neend theek se nahi aayi", quote_en="I didn't sleep well",
                   created_at=_dt(today - timedelta(days=2), "08:03")))
    db.add(Symptom(patient_id=kamla.id, name="poor_sleep", kind="wellbeing",
                   quote="Raat bhar karvat badalti rahi", quote_en="I kept tossing and turning all night",
                   created_at=_dt(today - timedelta(days=5), "08:03")))
    db.add(Symptom(patient_id=kamla.id, name="concern", kind="concern",
                   quote="BP wali goli se sir ghoomta hai, doctor se poochna hai",
                   quote_en="The BP tablet makes my head spin, I want to ask the doctor",
                   created_at=_dt(today - timedelta(days=2), "17:40")))
    db.add(Symptom(patient_id=lakshmi.id, name="knee_pain", kind="concern",
                   quote="முட்டி வலி அதிகமா இருக்கு", quote_en="My knee pain is worse",
                   created_at=_dt(today - timedelta(days=5), "11:10")))
    db.add(Symptom(patient_id=lakshmi.id, name="breathlessness", kind="concern",
                   quote="மூச்சு வாங்குது", quote_en="I'm short of breath",
                   created_at=_dt(red_flag_day, "20:02")))
    db.add(Symptom(patient_id=lakshmi.id, name="low_appetite", kind="wellbeing",
                   quote="பசி இல்லை", quote_en="No appetite",
                   created_at=_dt(today - timedelta(days=4), "08:33")))

    # ---- alerts ----
    db.add(Alert(patient_id=lakshmi.id, priority="red", type="red_flag",
                 message="Red flag: breathlessness reported during evening call. Patient said: \"I'm short of breath\" (மூச்சு வாங்குது). Advised to call 108 if worse.",
                 notified_at=clock.now(), notify_log=[], created_at=_dt(red_flag_day, "20:02"), acknowledged_at=_dt(red_flag_day, "20:42")))
    db.add(Alert(patient_id=kamla.id, priority="high", type="low_stock",
                 message="Amlodipine: 4 tablets left (~4 days). Please arrange a refill.",
                 created_at=_dt(today - timedelta(days=1), "08:04"), notified_at=clock.now(), notify_log=[]))
    # Two days ago Kamla counted 44 Metformin; the doses she reported left 38 expected (stock now 44 - 4 doses = 40).
    k_met = next(m for m in kamla.medicines if m.brand == "Metformin")
    db.add(StockCheck(patient_id=kamla.id, medicine_id=k_met.id, expected=38, reported=44,
                      created_at=_dt(today - timedelta(days=2), "08:04")))
    db.add(Alert(patient_id=kamla.id, priority="normal", type="pill_count",
                 message=stock.mismatch_message("Metformin", 38, 44, "more_left"),
                 created_at=_dt(today - timedelta(days=2), "08:04"), notified_at=clock.now(), notify_log=[]))
    db.add(Alert(patient_id=kamla.id, priority="normal", type="side_effect",
                 message="Amlodipine missed 3 times this week — patient reports dizziness (\"Chakkar aata hai isse\"). Consider discussing with the doctor.",
                 created_at=_dt(today - timedelta(days=1), "08:05"), notified_at=clock.now(), notify_log=[]))
    db.commit()


def _sample_transcript(p, slot, side_effect: bool, outcome: str) -> list[dict]:
    if p.language == "hi":
        t = [("anvaya", f"Namaste {p.honorific}, main Anvaya. {'Subah' if slot == 'morning' else 'Shaam'} ki dawai ka samay ho gaya. Do minute baat karein?",
              "Namaste, I'm Anvaya. It's time for your medicines. Can we talk for two minutes?"),
             ("patient", "Haan bolo", "Yes, go ahead")]
        if side_effect:
            t += [("anvaya", "Amlodipine, chhoti peeli goli, le li?", "Amlodipine, small yellow tablet, taken?"),
                  ("patient", "Nahi li", "No"),
                  ("anvaya", "Koi baat nahi. Kyun reh gayi?", "That's okay. Why was it missed?"),
                  ("patient", "Chakkar aata hai isse", "It makes me dizzy")]
        else:
            t += [("anvaya", "Metformin, safed gol goli, le li?", "Metformin, white round tablet, taken?"),
                  ("patient", "Haan le li", "Yes, taken")]
    else:
        t = [("anvaya", f"வணக்கம் {p.honorific}, நான் அன்வயா. மாத்திரை நேரம் ஆச்சு. இரண்டு நிமிஷம் பேசலாமா?",
              "Hello, I'm Anvaya. It's time for your medicines. Can we talk for two minutes?"),
             ("patient", "சரி சொல்லுங்க", "Okay, go ahead")]
        if outcome == "red_flag":
            t += [("patient", "மூச்சு வாங்குது", "I'm short of breath"),
                  ("anvaya", "இது முக்கியம். நான் இப்போதே உங்கள் மகளுக்கு சொல்கிறேன். அதிகமானால் 108-க்கு அழையுங்கள்.",
                   "This is important. I'm telling your daughter right now. If it gets worse, call 108.")]
        else:
            t += [("anvaya", "Metformin, வெள்ளை வட்ட மாத்திரை, சாப்பிட்டீங்களா?", "Metformin, white round tablet, taken?"),
                  ("patient", "ஆமா சாப்பிட்டேன்", "Yes, I took it")]
    return [{"speaker": s, "text": a, "text_en": b, "ts": None, "provider": None} for s, a, b in t]

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, attribute_keyed_dict, mapped_column, relationship

from app.db import Base


class Patient(Base):
    __tablename__ = "patients"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    honorific: Mapped[str] = mapped_column(String(120))
    language: Mapped[str] = mapped_column(String(5))
    phone: Mapped[str] = mapped_column(String(32), default="")
    city: Mapped[str] = mapped_column(String(80), default="")
    age: Mapped[int] = mapped_column(Integer, default=65)
    conditions: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)  # doctor's instructions after a visit
    call_times: Mapped[dict] = mapped_column(JSON, default=lambda: {"morning": "08:00", "evening": "20:00"})
    call_channel: Mapped[str] = mapped_column(String(10), default="browser")  # browser | phone (real Twilio call)
    limits: Mapped[dict] = mapped_column(
        JSON, default=lambda: {"sugar_max": 250, "sugar_min": 70, "bp_sys_max": 160, "bp_sys_min": 90}
    )
    caregivers: Mapped[list["Caregiver"]] = relationship(back_populates="patient", cascade="all, delete-orphan")
    medicines: Mapped[list["Medicine"]] = relationship(back_populates="patient", cascade="all, delete-orphan",
                                                     order_by="Medicine.id")


class Caregiver(Base):
    __tablename__ = "caregivers"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    name: Mapped[str] = mapped_column(String(120))
    relation: Mapped[str] = mapped_column(String(20))  # son | daughter | other
    phone: Mapped[str] = mapped_column(String(32), default="")
    city: Mapped[str] = mapped_column(String(80), default="")
    alert_prefs: Mapped[dict] = mapped_column(JSON, default=lambda: {"daily_summary": True, "priority": True})
    patient: Mapped[Patient] = relationship(back_populates="caregivers")


class Medicine(Base):
    __tablename__ = "medicines"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    brand: Mapped[str] = mapped_column(String(80))
    generic: Mapped[str] = mapped_column(String(80), default="")
    purpose: Mapped[str] = mapped_column(String(80), default="")
    look_hi: Mapped[str] = mapped_column(String(120), default="")
    look_ta: Mapped[str] = mapped_column(String(120), default="")
    look_mr: Mapped[str] = mapped_column(String(120), default="")
    look_en: Mapped[str] = mapped_column(String(120), default="")
    dose: Mapped[str] = mapped_column(String(40), default="")
    times: Mapped[list] = mapped_column(JSON, default=lambda: ["morning"])
    stock: Mapped[int] = mapped_column(Integer, default=0)
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    patient: Mapped[Patient] = relationship(back_populates="medicines")

    extra_looks: Mapped[dict[str, "MedicineLook"]] = relationship(
        collection_class=attribute_keyed_dict("lang"), cascade="all, delete-orphan", lazy="selectin")

    def look(self, lang: str) -> str:
        """How the medicine looks, said in `lang`; English if nobody has written it in that language."""
        row = self.extra_looks.get(lang)
        return getattr(self, f"look_{lang}", "") or (row.text if row else "") or self.look_en

    @property
    def looks(self) -> dict[str, str]:
        own = {k[5:]: getattr(self, k) for k in ("look_hi", "look_ta", "look_mr", "look_en")}
        return {k: v for k, v in {**own, **{k: r.text for k, r in self.extra_looks.items()}}.items() if v}

    def set_looks(self, looks: dict[str, str]) -> None:
        for lang, text in looks.items():
            if hasattr(type(self), f"look_{lang}"):
                setattr(self, f"look_{lang}", text)
            elif not text:
                self.extra_looks.pop(lang, None)
            elif lang in self.extra_looks:
                self.extra_looks[lang].text = text
            else:
                self.extra_looks[lang] = MedicineLook(lang=lang, text=text)


class MedicineLook(Base):
    __tablename__ = "medicine_looks"
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"), primary_key=True)
    lang: Mapped[str] = mapped_column(String(8), primary_key=True)
    text: Mapped[str] = mapped_column(String(120), default="")


class Call(Base):
    __tablename__ = "calls"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    direction: Mapped[str] = mapped_column(String(10), default="outbound")
    slot: Mapped[str | None] = mapped_column(String(10), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="scheduled")
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    transcript: Mapped[list] = mapped_column(JSON, default=list)
    outcome: Mapped[str | None] = mapped_column(String(40), nullable=True)
    audio_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    channel: Mapped[str] = mapped_column(String(10), default="browser")  # browser | phone
    twilio_sid: Mapped[str | None] = mapped_column(String(64), nullable=True)


class DoseEvent(Base):
    __tablename__ = "dose_events"
    __table_args__ = (UniqueConstraint("medicine_id", "date", "slot"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"))
    date: Mapped[date] = mapped_column(Date)
    slot: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str | None] = mapped_column(String(20), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    call_id: Mapped[int | None] = mapped_column(ForeignKey("calls.id"), nullable=True)


class StockCheck(Base):
    """A pill count the patient gave, beside the count expected from the doses they reported as taken."""
    __tablename__ = "stock_checks"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"))
    call_id: Mapped[int | None] = mapped_column(ForeignKey("calls.id"), nullable=True)
    expected: Mapped[int] = mapped_column(Integer)
    reported: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Symptom(Base):
    __tablename__ = "symptoms"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    call_id: Mapped[int | None] = mapped_column(ForeignKey("calls.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(80))
    since: Mapped[str | None] = mapped_column(String(80), nullable=True)
    kind: Mapped[str] = mapped_column(String(20), default="symptom")
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    quote_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    call_id: Mapped[int | None] = mapped_column(ForeignKey("calls.id"), nullable=True)
    priority: Mapped[str] = mapped_column(String(10))  # red | high | normal
    type: Mapped[str] = mapped_column(String(30))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    notify_log: Mapped[list] = mapped_column(JSON, default=list)  # [{channel, to, status, sid|error}]

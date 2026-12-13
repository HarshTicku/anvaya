from datetime import timedelta

from app import clock
from app.models import Medicine

LOW_DAYS = 5
COUNT_TOLERANCE = 2  # a pill count this far from the expected count is normal (dropped pill, miscount)


def doses_per_day(med: Medicine) -> int:
    return max(1, len(med.times or []))


def days_left(med: Medicine) -> float:
    return round(med.stock / doses_per_day(med), 1)


def decrement(db, med: Medicine, n: int = 1) -> None:
    med.stock = max(0, med.stock - n)
    db.add(med)


def forecast(med: Medicine) -> dict:
    d = days_left(med)
    runs_out = (clock.now().date() + timedelta(days=int(d))) if med.stock is not None else None
    return {
        "medicine_id": med.id, "brand": med.brand, "stock": med.stock,
        "days_left": int(d) if d == int(d) else d, "runs_out_on": runs_out, "low": d < LOW_DAYS,
    }


def count_mismatch(expected: int, reported: int) -> str | None:
    """Compare a spoken pill count with the count expected from reported doses.

    "more_left": more tablets remain than expected. Either a refill was not entered, or some doses reported
    as taken were skipped (the self-report risk). "fewer_left": tablets are gone that no reported dose
    explains (extra doses, lost or shared tablets). None: within tolerance.
    """
    diff = reported - expected
    if diff > COUNT_TOLERANCE:
        return "more_left"
    if diff < -COUNT_TOLERANCE:
        return "fewer_left"
    return None


def mismatch_message(brand: str, expected: int, reported: int, kind: str) -> str:
    if kind == "more_left":
        return (f"{brand} pill count: {reported} left, but {expected} expected from the doses reported as taken. "
                f"Either a refill wasn't recorded, or some doses marked 'taken' were skipped. Worth a gentle check.")
    return (f"{brand} pill count: {reported} left, but {expected} expected. More tablets are gone than the doses "
            f"reported explain (extra doses, or lost or shared tablets). Worth a gentle check.")

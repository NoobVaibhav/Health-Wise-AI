"""Medicine reminders: from a prescribed medicine (frequency and duration, as the doctor typed them) to the daily dose times, the dose reminders and the adherence record.

The system never guesses. A frequency or duration it cannot read with certainty ("SOS", "as needed", "alternate days", "till better") makes the schedule NEEDS_MANUAL: the patient sets the times
(and the number of days) themselves. A schedule starts PROPOSED; reminders begin only when the patient confirms the times. Doses are created a few days ahead, never in the past, and
stop when the course ends or the prescription is cancelled. Taking the medicine is the patient's own record: nothing here changes a prescription.
"""
import json
import re
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Patient, Prescription, PrescriptionItem
from app.database.notification_models import DoseEvent, MedicineSchedule, Notification
from app.services import notification_service as ns
from app.utils import clock

HORIZON_DAYS = 3                       # doses are created this many days ahead
MISSED_AFTER = timedelta(hours=3)      # a dose still open this long after its time is recorded as missed
SNOOZE = timedelta(minutes=10)
MAX_SNOOZES = 3
MAX_DAYS = 365
LINK = "/patient/medicines"

_SLOTS = ("morning", "afternoon", "evening", "bedtime")
_PATTERN = re.compile(r"^\s*([0-9]{1,2})\s*[-–]\s*([0-9]{1,2})\s*[-–]\s*([0-9]{1,2})(?:\s*[-–]\s*([0-9]{1,2}))?(?![0-9.])(?!\s*[-–]\s*[0-9])")      # 1-0-1, with or without "after food" and the like after it
_FAMILIES = [
    ("four", re.compile(r"\b(four times|4 times|qid|q\.?i\.?d\.?|4x)\b")),
    ("three", re.compile(r"\b(thrice|three times|3 times|tds|t\.?d\.?s\.?|tid|t\.?i\.?d\.?|3x)\b")),
    ("two", re.compile(r"\b(twice|two times|2 times|bd|b\.?d\.?|bid|b\.?i\.?d\.?|2x)\b")),
    ("bed", re.compile(r"\b(bedtime|bed time|at night|night|hs|h\.?s\.?|before sleep)\b")),
    ("once", re.compile(r"\b(once|once a day|once daily|od|o\.?d\.?|qd|1 time|1x)\b")),
    ("morning", re.compile(r"\b(morning|in the morning|am)\b")),
]
_MANUAL = re.compile(r"\b(sos|prn|as needed|if needed|when needed|when required|as required|alternate|weekly|every other|every [0-9]+ (hours|hrs|h)\b|[0-9]+ ?hourly|stat)\b")
_DURATION = re.compile(r"^\s*(?:for|x)?\s*([0-9]{1,3})\s*(days?|d|weeks?|wks?|w|months?|m)\s*$")


def parse_frequency(frequency: str | None) -> list[str] | None:
    """The slots of the day (morning, afternoon, evening, bedtime), or None when the text is not certain."""
    raw = (frequency or "").strip().lower()
    if not raw or _MANUAL.search(raw):
        return None
    m = _PATTERN.match(raw)
    if m:
        marks = [int(x) for x in m.groups() if x is not None]
        slots = _SLOTS[:len(marks)] if len(marks) == 4 else ("morning", "afternoon", "evening")
        chosen = [s for s, n in zip(slots, marks) if n > 0]
        return chosen or None
    hits = [name for name, rx in _FAMILIES if rx.search(raw)]
    if sorted(hits) == ["bed", "once"]:
        hits = ["bed"]                                                                  # "once daily at night" is the bedtime dose
    if len(hits) != 1:
        return None                                                                     # nothing matched, or two readings: ask, do not guess
    return {"four": ["morning", "afternoon", "evening", "bedtime"], "three": ["morning", "afternoon", "evening"], "two": ["morning", "evening"],
            "bed": ["bedtime"], "once": ["morning"], "morning": ["morning"]}[hits[0]]


def parse_duration_days(duration: str | None) -> int | None:
    m = _DURATION.match((duration or "").strip().lower())
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    days = n * (7 if unit.startswith(("w",)) else 30 if unit.startswith("m") else 1)
    return days if 1 <= days <= MAX_DAYS else None


def _patient_of_user(db: Session, user_id: int) -> Patient | None:
    return db.scalar(select(Patient).where(Patient.user_id == user_id))


def times_for(slots: list[str], medicine_times: dict) -> list[str]:
    return sorted({medicine_times.get(s) or ns.DEFAULT_MEDICINE_TIMES[s] for s in slots})


# ------------------------------------------------------------------ creating schedules from a prescription
def create_schedules(db: Session, rx: Prescription) -> list[MedicineSchedule]:
    """One schedule per prescribed medicine. Called after the prescription is saved; safe to call twice."""
    patient = db.get(Patient, rx.patient_id)
    prefs = ns.get_preferences(db, patient.user_id)
    today = clock.hospital_today()
    made = []
    for item in rx.items:
        if db.scalar(select(MedicineSchedule.id).where(MedicineSchedule.prescription_item_id == item.id)):
            continue
        slots, days = parse_frequency(item.frequency), parse_duration_days(item.duration)
        start = max(rx.prescription_date or today, today)
        if slots is None or days is None:
            row = MedicineSchedule(patient_id=rx.patient_id, prescription_item_id=item.id, prescription_id=rx.id, status="NEEDS_MANUAL", start_date=start,
                                   reason="The frequency could not be read safely." if slots is None else "The duration could not be read safely.",
                                   times_json=json.dumps(times_for(slots, prefs["medicine_times"])) if slots else None,
                                   end_date=start + timedelta(days=days - 1) if days else None)
        else:
            row = MedicineSchedule(patient_id=rx.patient_id, prescription_item_id=item.id, prescription_id=rx.id, status="PROPOSED", start_date=start,
                                   end_date=start + timedelta(days=days - 1), times_json=json.dumps(times_for(slots, prefs["medicine_times"])))
        db.add(row)
        made.append(row)
    db.flush()
    return made


def schedule_out(row: MedicineSchedule) -> dict:
    item = row.item
    return {"id": row.id, "prescription_id": row.prescription_id, "medicine": item.medicine_name, "dosage": item.dosage, "frequency": item.frequency, "duration": item.duration,
            "instructions": item.instructions, "times": json.loads(row.times_json) if row.times_json else [], "start_date": row.start_date.isoformat() if row.start_date else None,
            "end_date": row.end_date.isoformat() if row.end_date else None, "status": row.status, "needs_manual": row.status == "NEEDS_MANUAL", "reason": row.reason}


# ------------------------------------------------------------------ the patient confirms or adjusts
class ScheduleError(ValueError):
    pass


def clean_times(times: list[str]) -> list[str]:
    if not isinstance(times, list) or not 1 <= len(times) <= 6:
        raise ScheduleError("Choose between 1 and 6 dose times.")
    out = []
    for t in times:
        if not isinstance(t, str) or not ns.valid_hhmm(t):
            raise ScheduleError("A dose time must look like 08:00.")
        out.append(t)
    if len(set(out)) != len(out):
        raise ScheduleError("Each dose time can be used once.")
    return sorted(out)


def confirm(db: Session, row: MedicineSchedule, times: list[str] | None, days: int | None = None) -> MedicineSchedule:
    if row.status in ("STOPPED", "COMPLETED"):
        raise ScheduleError("This medicine is no longer being taken.")
    chosen = clean_times(times) if times is not None else (json.loads(row.times_json) if row.times_json else None)
    if not chosen:
        raise ScheduleError("Choose the dose times for this medicine.")
    if row.end_date is None:
        if days is None or not 1 <= int(days) <= MAX_DAYS:
            raise ScheduleError(f"Enter the number of days (1 to {MAX_DAYS}).")
        row.end_date = (row.start_date or clock.hospital_today()) + timedelta(days=int(days) - 1)
    row.times_json, row.status, row.reason = json.dumps(chosen), "ACTIVE", None
    db.flush()
    generate_doses(db, row)
    return row


# ------------------------------------------------------------------ doses
def generate_doses(db: Session, row: MedicineSchedule, horizon_days: int = HORIZON_DAYS) -> int:
    """Create the doses (and their reminders) for the next few days. A dose time already past is skipped; a dose that exists is left alone."""
    if row.status != "ACTIVE" or not row.times_json or not row.end_date:
        return 0
    patient = db.get(Patient, row.patient_id)
    now = ns.now_utc()
    today = clock.hospital_today()
    first, last = max(row.start_date or today, today), min(row.end_date, today + timedelta(days=horizon_days - 1))
    made, day = 0, first
    item = row.item
    while day <= last:
        for hhmm in json.loads(row.times_json):
            hour, minute = int(hhmm[:2]), int(hhmm[3:])
            due = ns.hospital_to_utc(datetime(day.year, day.month, day.day, hour, minute))
            if due < now - ns.PAST_GRACE:
                continue
            if db.scalar(select(DoseEvent.id).where(DoseEvent.schedule_id == row.id, DoseEvent.due_at == due)):
                continue
            dose = DoseEvent(schedule_id=row.id, patient_id=row.patient_id, due_at=due, status="DUE")
            db.add(dose)
            db.flush()
            ns.notify(db, patient.user_id, "MEDICINE_DUE", params={"medicine": item.medicine_name, "dose": item.dosage or ""}, link=LINK, scheduled_for=due,
                      dedupe_key=f"dose:{dose.id}:0", related=("dose", dose.id), commit=False)
            made += 1
        day += timedelta(days=1)
    return made


def stop_for_prescription(db: Session, prescription_id: int) -> int:
    """The prescription was cancelled or replaced: no more reminders, and the doses still ahead are cancelled."""
    stopped = 0
    now = ns.now_utc()
    for row in db.scalars(select(MedicineSchedule).where(MedicineSchedule.prescription_id == prescription_id, MedicineSchedule.status.in_(("PROPOSED", "ACTIVE", "NEEDS_MANUAL")))):
        row.status = "STOPPED"
        stopped += 1
        for dose in db.scalars(select(DoseEvent).where(DoseEvent.schedule_id == row.id, DoseEvent.status == "DUE", DoseEvent.due_at > now)):
            dose.status = "CANCELLED"
            ns.cancel_pending(db, f"dose:{dose.id}:", commit=False)
    return stopped


def _own_dose(db: Session, dose_id: int, user_id: int) -> DoseEvent:
    dose = db.get(DoseEvent, dose_id)
    patient = _patient_of_user(db, user_id)
    if dose is None or patient is None or dose.patient_id != patient.id:
        raise LookupError("Dose not found.")
    return dose


def _open(dose: DoseEvent) -> None:
    if dose.status != "DUE":
        raise ScheduleError("This dose was already answered.")


def _close_reminders(db: Session, dose: DoseEvent) -> None:
    for note in db.scalars(select(Notification).where(Notification.dedupe_key.like(f"dose:{dose.id}:%"))):
        ns.mark_read(db, note)


def take(db: Session, dose_id: int, user_id: int) -> DoseEvent:
    dose = _own_dose(db, dose_id, user_id)
    _open(dose)
    dose.status, dose.acted_at = "TAKEN", ns.now_utc()
    _close_reminders(db, dose)
    return dose


def skip(db: Session, dose_id: int, user_id: int) -> DoseEvent:
    dose = _own_dose(db, dose_id, user_id)
    _open(dose)
    dose.status, dose.acted_at = "SKIPPED", ns.now_utc()
    _close_reminders(db, dose)
    return dose


def snooze(db: Session, dose_id: int, user_id: int) -> DoseEvent:
    dose = _own_dose(db, dose_id, user_id)
    _open(dose)
    if dose.snooze_count >= MAX_SNOOZES:
        raise ScheduleError("This dose was snoozed the most times it can be. Please take it or skip it.")
    now = ns.now_utc()
    dose.snooze_count += 1
    dose.snoozed_until = now + SNOOZE
    _close_reminders(db, dose)
    item = dose.schedule.item
    ns.notify(db, user_id, "MEDICINE_DUE", params={"medicine": item.medicine_name, "dose": item.dosage or ""}, link=LINK, scheduled_for=dose.snoozed_until,
              dedupe_key=f"dose:{dose.id}:{dose.snooze_count}", related=("dose", dose.id), commit=False)
    return dose


# ------------------------------------------------------------------ the daily view and the weekly summary
def dose_out(dose: DoseEvent) -> dict:
    item = dose.schedule.item
    shown = dose.snoozed_until if dose.status == "DUE" and dose.snoozed_until else dose.due_at
    return {"id": dose.id, "schedule_id": dose.schedule_id, "medicine": item.medicine_name, "dosage": item.dosage, "instructions": item.instructions, "due_at": dose.due_at.isoformat() + "Z",
            "remind_at": shown.isoformat() + "Z", "status": dose.status, "snooze_count": dose.snooze_count, "can_snooze": dose.status == "DUE" and dose.snooze_count < MAX_SNOOZES}


def todays_doses(db: Session, patient_id: int) -> list[DoseEvent]:
    start, end = ns.hospital_day_bounds_utc(ns.now_utc())
    return list(db.scalars(select(DoseEvent).where(DoseEvent.patient_id == patient_id, DoseEvent.due_at >= start, DoseEvent.due_at < end,
                                                   DoseEvent.status != "CANCELLED").order_by(DoseEvent.due_at)))


def adherence(db: Session, patient_id: int, days: int = 7) -> dict:
    """Taken, skipped and missed doses of the last `days` days. Doses still ahead are not counted."""
    now = ns.now_utc()
    start, _ = ns.hospital_day_bounds_utc(now - timedelta(days=days - 1))
    counts = {"TAKEN": 0, "SKIPPED": 0, "MISSED": 0}
    per_day: dict[str, dict] = {}
    for dose in db.scalars(select(DoseEvent).where(DoseEvent.patient_id == patient_id, DoseEvent.due_at >= start, DoseEvent.due_at <= now, DoseEvent.status.in_(counts))):
        counts[dose.status] += 1
        day = ns.utc_to_hospital(dose.due_at).date().isoformat()
        per_day.setdefault(day, {"taken": 0, "skipped": 0, "missed": 0})[dose.status.lower()] += 1
    answered = sum(counts.values())
    return {"days": days, "taken": counts["TAKEN"], "skipped": counts["SKIPPED"], "missed": counts["MISSED"], "percent_taken": round(100 * counts["TAKEN"] / answered) if answered else None,
            "per_day": [{"date": d, **v} for d, v in sorted(per_day.items())]}


# ------------------------------------------------------------------ the background tick
def tick(db: Session) -> dict:
    """Run by the delivery loop: record missed doses, create the next days' doses, finish courses and send the refill and course-end reminders. Safe to run twice."""
    now, today = ns.now_utc(), clock.hospital_today()
    missed = made = done = reminders = 0
    for dose in db.scalars(select(DoseEvent).where(DoseEvent.status == "DUE")):
        if (dose.snoozed_until or dose.due_at) + MISSED_AFTER < now:
            dose.status, dose.acted_at = "MISSED", now
            missed += 1
    for row in db.scalars(select(MedicineSchedule).where(MedicineSchedule.status == "ACTIVE")):
        if row.end_date and row.end_date < today:
            row.status = "COMPLETED"
            done += 1
            continue
        made += generate_doses(db, row)
        patient = db.get(Patient, row.patient_id)
        prefs = ns.get_preferences(db, patient.user_id)
        left = (row.end_date - today).days if row.end_date else None
        item = row.item
        if left == prefs["lead_times"].get("refill_days", 3):
            reminders += bool(ns.notify(db, patient.user_id, "REFILL_DUE", params={"medicine": item.medicine_name, "days": left}, link="/patient/prescriptions", dedupe_key=f"refill:{row.id}", commit=False))
        if left == 1:
            reminders += bool(ns.notify(db, patient.user_id, "COURSE_ENDING", params={"medicine": item.medicine_name, "date": row.end_date.strftime("%d %b")}, link=LINK, dedupe_key=f"course:{row.id}", commit=False))
    db.commit()
    return {"missed": missed, "doses_created": made, "completed": done, "reminders": reminders}

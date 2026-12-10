"""The delivery loop: finds the notifications that are due, hands them to their channels, retries failures with a growing delay, and does the small daily jobs.

Safe with several workers or a job that runs twice: a row is CLAIMED with one conditional UPDATE (only one worker gets rowcount 1), the claim expires by itself if a worker dies,
and every message has a dedupe_key, so two runs never send the same message twice. The loop starts with the server only when `notifications_worker` is on; tests call process_due() directly.
"""
import asyncio
import hashlib
import json
import logging
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.connection import SessionLocal
from app.database.models import Appointment, Doctor, HealthParameter, HealthReport, MedicineInventory, Patient, User
from app.database.notification_models import DeviceToken, DoseEvent, Notification, NotificationDelivery
from app.services import medicine_schedule_service as meds
from app.services import notification_channels as channels
from app.services import notification_service as ns
from app.services import notification_text as text
from app.utils import clock

log = logging.getLogger(__name__)

CLAIM = timedelta(minutes=5)
TIPS_FILE = Path(__file__).resolve().parents[1] / "data" / "health_tips.json"


def backoff(attempts: int) -> timedelta:
    return timedelta(seconds=min(60 * 2 ** attempts, 6 * 3600))


# ------------------------------------------------------------------ one delivery
def _outgoing(db: Session, note: Notification, delivery: NotificationDelivery, user: User, prefs: dict) -> channels.Outgoing:
    try:
        data = json.loads(note.data_json or "{}")
    except ValueError:
        data = {}
    title, body = text.outside(note.type, prefs["language"], {"when_short": data.get("when_short", "")})
    if prefs["show_details_on_lock_screen"] and delivery.channel == "push":
        title, body = note.title, note.body                                       # the user chose it, after the warning in the settings
    out = channels.Outgoing(channel=delivery.channel, user_id=user.id, notification_id=note.id, title=title, body=body, link=ns.safe_link(data.get("link")) or "/")
    if delivery.channel == "email":
        out.address, out.unsubscribe_url = user.email, unsubscribe_url(user.id, note.category)
    elif delivery.channel in ("sms", "whatsapp"):
        out.address = ns._phone_of(db, user)
    elif delivery.channel == "push":
        out.devices = [(d.platform, d.token) for d in db.scalars(select(DeviceToken).where(DeviceToken.user_id == user.id, DeviceToken.is_active.is_(True)))]
    return out


def _sent_today(db: Session, user_id: int, now: datetime) -> int:
    start, end = ns.hospital_day_bounds_utc(now)
    return db.scalar(select(func.count(NotificationDelivery.id)).join(Notification, Notification.id == NotificationDelivery.notification_id)
                     .where(Notification.recipient_user_id == user_id, NotificationDelivery.status == "sent", NotificationDelivery.sent_at >= start, NotificationDelivery.sent_at < end,
                            Notification.priority != "URGENT")) or 0


def _deliver_one(db: Session, note: Notification, delivery: NotificationDelivery, now: datetime, stats: dict) -> None:
    user = db.get(User, note.recipient_user_id)
    prefs = ns.get_preferences(db, note.recipient_user_id)
    urgent = note.priority == "URGENT"
    if user is None or not user.is_active:
        delivery.status, delivery.error = "skipped", "The user is not active."
        stats["skipped"] += 1
        return
    if not prefs["channels"].get(delivery.channel) or (not prefs["categories"].get(note.category, True) and not urgent):
        delivery.status, delivery.error = "skipped", "The user switched this off."                   # consent can be withdrawn after the message was queued
        stats["skipped"] += 1
        return
    if not (urgent or note.type in ns.TIME_CRITICAL) and ns.in_quiet_hours(prefs, now):
        delivery.next_attempt_at = ns.after_quiet_hours(prefs, now)                                   # held until the morning
        stats["held"] += 1
        return
    if not urgent and note.category not in text.ESSENTIAL_CATEGORIES and _sent_today(db, note.recipient_user_id, now) >= min(prefs["daily_cap"], get_settings().notifications_daily_cap):
        delivery.status, delivery.error = "skipped", "The daily limit was reached."
        stats["skipped"] += 1
        return
    delivery.attempts += 1
    try:
        channels.get_adapter(delivery.channel).send(_outgoing(db, note, delivery, user, prefs))
    except channels.ChannelError as exc:
        _failed(delivery, exc.reason, exc.retry, now, stats)
    except Exception as exc:                                                                           # an adapter bug must never stop the loop
        log.warning("channel %s failed with %s", delivery.channel, type(exc).__name__)
        _failed(delivery, f"The channel failed ({type(exc).__name__}).", True, now, stats)
    else:
        delivery.status, delivery.sent_at, delivery.error, delivery.next_attempt_at = "sent", now, None, None
        stats["sent"] += 1


def _failed(delivery: NotificationDelivery, reason: str, retry: bool, now: datetime, stats: dict) -> None:
    delivery.error = reason[:200]
    if not retry or delivery.attempts >= get_settings().notifications_max_attempts:
        delivery.status, delivery.next_attempt_at = "failed", None
        stats["failed"] += 1
    else:
        delivery.next_attempt_at = now + backoff(delivery.attempts)
        stats["retried"] += 1


# ------------------------------------------------------------------ the pass over everything that is due
def process_due(db: Session, limit: int = 200) -> dict:
    now = ns.now_utc()
    stats = {"sent": 0, "failed": 0, "retried": 0, "held": 0, "skipped": 0, "claimed": 0}
    ids = list(db.scalars(select(Notification.id).where(Notification.status == "pending", Notification.scheduled_for <= now,
                                                       or_(Notification.next_attempt_at.is_(None), Notification.next_attempt_at <= now),
                                                       or_(Notification.claimed_until.is_(None), Notification.claimed_until < now)).order_by(Notification.scheduled_for).limit(limit)))
    for note_id in ids:
        won = db.execute(update(Notification).where(Notification.id == note_id, Notification.status == "pending", or_(Notification.claimed_until.is_(None), Notification.claimed_until < now))
                         .values(claimed_until=now + CLAIM)).rowcount
        db.commit()
        if won != 1:
            continue                                                                                    # another worker has it
        stats["claimed"] += 1
        note = db.get(Notification, note_id)
        for delivery in db.scalars(select(NotificationDelivery).where(NotificationDelivery.notification_id == note.id, NotificationDelivery.status == "pending")).all():
            if delivery.next_attempt_at and delivery.next_attempt_at > now:
                continue
            _deliver_one(db, note, delivery, now, stats)
        _settle(db, note, now)
        db.commit()
    return stats


def _settle(db: Session, note: Notification, now: datetime) -> None:
    rows = db.scalars(select(NotificationDelivery).where(NotificationDelivery.notification_id == note.id)).all()
    pending = [d for d in rows if d.status == "pending"]
    note.claimed_until = None
    note.attempts = max([d.attempts for d in rows] or [0])
    if pending:
        note.next_attempt_at = min((d.next_attempt_at or now) for d in pending)
        return
    note.next_attempt_at = None
    if note.status != "pending":                                                                        # the user read or dismissed it meanwhile: keep that
        return
    if any(d.status == "sent" for d in rows):
        note.status, note.sent_at = "sent", now
    elif any(d.status == "failed" for d in rows):
        note.status = "failed"
    else:
        note.status = "delivered"


# ------------------------------------------------------------------ unsubscribe links
def unsubscribe_url(user_id: int, category: str) -> str:
    return f"{get_settings().public_base_url.rstrip('/')}/api/notifications/unsubscribe?token={sign(user_id, category)}"


def sign(user_id: int, category: str) -> str:
    body = f"{user_id}.{category}"
    mac = hashlib.sha256(f"{get_settings().jwt_secret}|unsubscribe|{body}".encode()).hexdigest()[:32]
    return f"{body}.{mac}"


def read_token(token: str) -> tuple[int, str] | None:
    try:
        uid, category, mac = token.split(".")
        if category in text.CATEGORIES and sign(int(uid), category) == token:
            return int(uid), category
    except ValueError:
        pass
    return None


# ------------------------------------------------------------------ daily jobs and clean-up
def _tips() -> list[dict]:
    try:
        return json.loads(TIPS_FILE.read_text(encoding="utf-8")).get("tips", [])
    except (OSError, ValueError):
        return []


def daily_jobs(db: Session) -> dict:
    """The morning summary for doctors, the stock summary for the pharmacy and the gentle health notes. Each is created once per day (dedupe key), so running it often is harmless."""
    local = clock.hospital_now()
    made = {"day_schedule": 0, "stock": 0, "nudges": 0}
    if local.hour * 60 + local.minute < 7 * 60 + 30:
        return made                                                                                     # the summaries start at 07:30
    today = local.date()
    start, end = datetime(today.year, today.month, today.day), datetime(today.year, today.month, today.day) + timedelta(days=1)
    for doctor in db.scalars(select(Doctor)):
        count = db.scalar(select(func.count(Appointment.id)).where(Appointment.doctor_id == doctor.id, Appointment.status.in_(("SCHEDULED", "CONFIRMED")),
                                                                  Appointment.scheduled_at >= start, Appointment.scheduled_at < end)) or 0
        if count:
            made["day_schedule"] += bool(ns.notify(db, doctor.user_id, "DAY_SCHEDULE", params={"count": count}, link="/doctor/appointments", dedupe_key=f"day:{doctor.user_id}:{today}", commit=False))
    low = db.scalar(select(func.count()).select_from(select(MedicineInventory.medicine_name).group_by(MedicineInventory.medicine_name)
                                                     .having(func.sum(MedicineInventory.quantity) <= func.max(func.coalesce(MedicineInventory.reorder_level, -1))).subquery())) or 0
    soon = db.scalar(select(func.count(MedicineInventory.id)).where(MedicineInventory.expiry_date.is_not(None), MedicineInventory.expiry_date <= today + timedelta(days=30),
                                                                   MedicineInventory.expiry_date >= today, MedicineInventory.quantity > 0)) or 0
    if low or soon:
        for pharmacist in db.scalars(select(User).where(User.role == "PHARMACY", User.is_active.is_(True))):
            made["stock"] += bool(ns.notify(db, pharmacist.id, "STOCK_DIGEST", params={"low": low, "expiring": soon}, link="/pharmacy/inventory", dedupe_key=f"stock:{pharmacist.id}:{today}", commit=False))
    if get_settings().health_nudges_enabled:
        made["nudges"] = nudges(db, today)
    db.commit()
    return made


def nudges(db: Session, today: date) -> int:
    """Gentle notes from the patient's own record and from the reviewed list of general tips. Never a diagnosis, never advice. Off until a clinician has reviewed the wording."""
    made = 0
    week = today.isocalendar()
    tips = _tips()
    cutoff = today - timedelta(days=90)
    for patient in db.scalars(select(Patient).join(User, Patient.user_id == User.id).where(User.is_active.is_(True))):
        last = db.scalar(select(func.max(HealthReport.report_date)).join(HealthParameter, HealthParameter.report_id == HealthReport.id)
                         .where(HealthReport.patient_id == patient.id, HealthParameter.normalized_name.ilike("%hba1c%")))
        if last and last <= cutoff:
            made += bool(ns.notify(db, patient.user_id, "HEALTH_NUDGE", params={"text": "It has been about 3 months since your last HbA1c test. Ask your doctor whether a repeat is due."},
                                   link="/patient/reports", dedupe_key=f"nudge:hba1c:{patient.user_id}:{last}", commit=False))
        elif tips:
            tip = tips[(patient.user_id + week[1]) % len(tips)]
            made += bool(ns.notify(db, patient.user_id, "HEALTH_NUDGE", params={"text": tip["text"]}, dedupe_key=f"nudge:tip:{patient.user_id}:{week[0]}-{week[1]}", commit=False))
    return made


def purge(db: Session) -> dict:
    cutoff = ns.now_utc() - timedelta(days=get_settings().notifications_retention_days)
    old = list(db.scalars(select(Notification.id).where(Notification.status.in_(("read", "dismissed", "sent", "delivered", "failed")), Notification.updated_at < cutoff)))
    if old:
        db.execute(delete(NotificationDelivery).where(NotificationDelivery.notification_id.in_(old)))
        db.execute(delete(Notification).where(Notification.id.in_(old)))
    doses = db.execute(delete(DoseEvent).where(DoseEvent.due_at < cutoff, DoseEvent.status != "DUE")).rowcount
    db.commit()
    return {"notifications": len(old), "doses": doses}


def run_once(db: Session) -> dict:
    """One pass of everything. The loop calls this; so can a test or an administrator's command."""
    result = {"deliveries": process_due(db)}
    result["medicine"] = meds.tick(db)
    result["daily"] = daily_jobs(db)
    result["purged"] = purge(db) if clock.hospital_now().minute % 30 == 0 else {}
    return result


def _tick() -> None:
    with SessionLocal() as db:                                                                          # the session lives and dies in the worker thread
        run_once(db)


async def loop() -> None:
    while True:
        try:
            await asyncio.to_thread(_tick)
        except Exception as exc:                                                                        # the loop must survive anything
            log.warning("notification loop: %s", type(exc).__name__)
        await asyncio.sleep(max(5, get_settings().notifications_poll_seconds))

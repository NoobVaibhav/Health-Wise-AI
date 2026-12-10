"""The one way every module creates a notification: notify(). It reads the user's preferences, writes the in-app message (visible from `scheduled_for`) and one delivery row per outside
channel that the user has opted in to. It never changes the business data that caused it, never raises into a request (see notification_hooks), and never sends the same message twice
(`dedupe_key`, unique in the database).

Times: stored in UTC; the hospital's day (quiet hours, "tomorrow at 10:30") is India Standard Time, from app.utils.clock. A reminder is never scheduled in the past.
Quiet hours hold the OUTSIDE delivery (push, e-mail, SMS) of non-urgent messages until the morning; the message itself is in the app at once. Urgent messages and the
medicine dose reminder (the user chose its time) are never held.
"""
import json
import logging
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import Doctor, Patient, User, utcnow
from app.database.notification_models import DeviceToken, Notification, NotificationDelivery, NotificationPreference
from app.services import notification_text as text
from app.utils import clock

log = logging.getLogger(__name__)

OUTSIDE_CHANNELS = ("push", "email", "sms", "whatsapp")
PRIORITIES = ("URGENT", "NORMAL", "LOW")
TIME_CRITICAL = {"MEDICINE_DUE"}                       # the user chose this time; quiet hours do not hold it
PAST_GRACE = timedelta(minutes=5)                      # a reminder this much behind is still sent; more than that is dropped, never sent late

# which outside channels a type may use (the user must also have opted in to the channel); billing and health nudges stay inside the app
EMAIL_TYPES = {"APPT_BOOKED", "APPT_CONFIRMED", "APPT_RESCHEDULED", "APPT_CANCELLED", "REPORT_READY", "APPT_REMINDER"}
SMS_TYPES = {"APPT_REMINDER"}
WHATSAPP_TYPES: set[str] = set()
NO_OUTSIDE_CATEGORIES = {"billing", "health"}

DEFAULT_CHANNELS = {"in_app": True, "push": False, "email": False, "sms": False, "whatsapp": False}
DEFAULT_LEAD_TIMES = {"appointment_hours": [24, 2], "refill_days": 3}
DEFAULT_MEDICINE_TIMES = {"morning": "08:00", "afternoon": "14:00", "evening": "20:00", "bedtime": "22:00"}
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE = re.compile(r"^\+?\d{10,15}$")


def now_utc() -> datetime:
    return clock._utc_now().replace(tzinfo=None)


def hospital_to_utc(value: datetime) -> datetime:
    """A hospital wall-clock time (naive) as naive UTC."""
    return value.replace(tzinfo=clock.hospital_tz()).astimezone(timezone.utc).replace(tzinfo=None)


def utc_to_hospital(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc).astimezone(clock.hospital_tz()).replace(tzinfo=None)


def valid_hhmm(value: str) -> bool:
    return bool(_HHMM.match(value or ""))


# ------------------------------------------------------------------ preferences
def _loads(raw: str | None, default):
    try:
        value = json.loads(raw) if raw else None
        return value if isinstance(value, type(default)) else default
    except ValueError:
        return default


def resolve_preferences(row: NotificationPreference | None) -> dict:
    """What applies to a user: their saved choices over the defaults. A user who never opened the settings gets the defaults (in-app on, every outside channel off)."""
    cats = _loads(row.categories_json, {}) if row else {}
    chans = {**DEFAULT_CHANNELS, **(_loads(row.channels_json, {}) if row else {})}
    chans["in_app"] = True                                              # the in-app centre is always there
    return {
        "categories": {c: bool(cats.get(c, True)) if c not in text.ESSENTIAL_CATEGORIES else True for c in text.CATEGORIES},
        "channels": {k: bool(chans.get(k, False)) for k in DEFAULT_CHANNELS},
        "quiet_start": (row.quiet_start if row and row.quiet_start else "22:00"),
        "quiet_end": (row.quiet_end if row and row.quiet_end else "07:00"),
        "language": row.language if row and row.language in text.LANGUAGES else "en",
        "lead_times": {**DEFAULT_LEAD_TIMES, **(_loads(row.lead_times_json, {}) if row else {})},
        "medicine_times": {**DEFAULT_MEDICINE_TIMES, **(_loads(row.medicine_times_json, {}) if row else {})},
        "show_details_on_lock_screen": bool(row.show_details_on_lock_screen) if row else False,
        "daily_cap": (row.daily_cap if row and row.daily_cap else 6),
    }


def get_preferences(db: Session, user_id: int) -> dict:
    return resolve_preferences(db.get(NotificationPreference, user_id))


def in_quiet_hours(prefs: dict, when_utc: datetime) -> bool:
    local = utc_to_hospital(when_utc).strftime("%H:%M")
    start, end = prefs["quiet_start"], prefs["quiet_end"]
    if start == end:
        return False
    return (start <= local < end) if start < end else (local >= start or local < end)


def after_quiet_hours(prefs: dict, when_utc: datetime) -> datetime:
    """The first moment at or after `when_utc` that is outside the quiet hours."""
    if not in_quiet_hours(prefs, when_utc):
        return when_utc
    local = utc_to_hospital(when_utc)
    hour, minute = (int(x) for x in prefs["quiet_end"].split(":"))
    morning = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if morning <= local:
        morning += timedelta(days=1)
    return hospital_to_utc(morning)


def hospital_day_bounds_utc(when_utc: datetime) -> tuple[datetime, datetime]:
    local = utc_to_hospital(when_utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return hospital_to_utc(local), hospital_to_utc(local + timedelta(days=1))


# ------------------------------------------------------------------ links
def safe_link(link: str | None) -> str | None:
    """A deep link is a path inside the app: no scheme, no host, nothing that could send the user to another site."""
    if not link:
        return None
    return link if re.fullmatch(r"/[A-Za-z0-9_\-./?=&#%]*", link) and not link.startswith("//") and ".." not in link else None


def role_home(role: str) -> str:
    return {"ADMIN": "/admin", "DOCTOR": "/doctor", "EMPLOYEE": "/employee", "PATIENT": "/patient", "PHARMACY": "/pharmacy", "LAB": "/lab", "NURSE": "/nurse", "RADIOLOGY": "/radiology"}.get(role, "/")


# ------------------------------------------------------------------ writing a notification
def _outside_channels_for(db: Session, user: User, type_: str, category: str, prefs: dict) -> list[str]:
    if category in NO_OUTSIDE_CATEGORIES:
        return []
    wanted: list[str] = []
    if prefs["channels"]["push"] and db.scalar(select(func.count(DeviceToken.id)).where(DeviceToken.user_id == user.id, DeviceToken.is_active.is_(True))):
        wanted.append("push")
    if prefs["channels"]["email"] and type_ in EMAIL_TYPES and _EMAIL.match(user.email or ""):
        wanted.append("email")
    if prefs["channels"]["sms"] and type_ in SMS_TYPES and _PHONE.match(_phone_of(db, user) or ""):
        wanted.append("sms")
    if prefs["channels"]["whatsapp"] and type_ in WHATSAPP_TYPES and _PHONE.match(_phone_of(db, user) or ""):
        wanted.append("whatsapp")
    return wanted


def _phone_of(db: Session, user: User) -> str | None:
    row = db.scalar(select(Patient.phone).where(Patient.user_id == user.id)) or db.scalar(select(Doctor.phone).where(Doctor.user_id == user.id))
    return re.sub(r"[\s\-()]", "", row) if row else None


def notify(db: Session, user_id: int, type_: str, *, params: dict | None = None, link: str | None = None, priority: str | None = None, scheduled_for: datetime | None = None,
           dedupe_key: str | None = None, related: tuple[str, int] | None = None, commit: bool = True) -> Notification | None:
    """Create one notification. Returns it, or None when nothing was created (the user is inactive, switched the category off, the message was already created, or the time has passed)."""
    if not text.known(type_):
        raise ValueError(f"Unknown notification type {type_}")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return None
    category = text.category_of(type_)
    priority = priority or text.default_priority(type_)
    if priority not in PRIORITIES:
        raise ValueError("Unknown priority")
    prefs = get_preferences(db, user_id)
    if not prefs["categories"].get(category, True) and priority != "URGENT":
        return None
    now = now_utc()
    when = scheduled_for or now
    if when < now - PAST_GRACE:
        return None                                                             # never schedule in the past
    when = max(when, now)
    if dedupe_key and db.scalar(select(Notification.id).where(Notification.dedupe_key == dedupe_key)):
        return None

    params = dict(params or {})
    title, body = text.render(type_, prefs["language"], params)
    data = {"link": safe_link(link) or role_home(user.role), "type": type_}
    if params.get("when_short"):
        data["when_short"] = str(params["when_short"])[:40]                         # only a time ("tomorrow 10:30"): the one detail the outside text may carry
    row = Notification(recipient_user_id=user_id, type=type_, category=category, title=title, body=body, data_json=json.dumps(data), priority=priority, status="pending",
                       lang=prefs["language"], scheduled_for=when, dedupe_key=dedupe_key, related_type=related[0] if related else None, related_id=related[1] if related else None)
    try:
        with db.begin_nested():                                                  # a duplicate (two workers, two requests) rolls back only this insert
            db.add(row)
            db.flush()
            hold = priority == "URGENT" or type_ in TIME_CRITICAL
            outside_at = when if hold else after_quiet_hours(prefs, when)
            for channel in _outside_channels_for(db, user, type_, category, prefs):
                db.add(NotificationDelivery(notification_id=row.id, channel=channel, status="pending", next_attempt_at=outside_at))
            row.next_attempt_at = None
    except IntegrityError:
        return None
    if commit:
        db.commit()
    return row


def cancel_pending(db: Session, dedupe_prefix: str, commit: bool = True) -> int:
    """Remove the reminders that have not been shown yet (an appointment was cancelled or moved, a prescription stopped). Messages already shown stay."""
    now = now_utc()
    ids = list(db.scalars(select(Notification.id).where(Notification.dedupe_key.like(f"{dedupe_prefix}%"), Notification.scheduled_for > now, Notification.status == "pending")))
    if ids:
        db.execute(delete(NotificationDelivery).where(NotificationDelivery.notification_id.in_(ids)))
        db.execute(delete(Notification).where(Notification.id.in_(ids)))
    if commit:
        db.commit()
    return len(ids)


# ------------------------------------------------------------------ reading
def visible_query(user_id: int):
    """What the bell shows: the user's own, already due, not dismissed."""
    return select(Notification).where(Notification.recipient_user_id == user_id, Notification.scheduled_for <= now_utc(), Notification.status != "dismissed")


def unread_count(db: Session, user_id: int) -> int:
    return db.scalar(select(func.count(Notification.id)).where(Notification.recipient_user_id == user_id, Notification.scheduled_for <= now_utc(),
                                                              Notification.status.notin_(("read", "dismissed")))) or 0


def mark_read(db: Session, note: Notification) -> None:
    if note.status not in ("read", "dismissed"):
        note.status, note.read_at = "read", now_utc()


def to_out(note: Notification) -> dict:
    try:
        data = json.loads(note.data_json or "{}")
    except ValueError:
        data = {}
    return {"id": note.id, "type": note.type, "category": note.category, "title": note.title, "body": note.body, "priority": note.priority, "status": note.status,
            "link": safe_link(data.get("link")), "created_at": note.scheduled_for.isoformat() + "Z", "read_at": note.read_at.isoformat() + "Z" if note.read_at else None}

"""The notification centre (the bell), the user's notification settings and devices, and the patient's medicine schedule.
Everything is about the signed-in user only: another user's notification, device or dose is a 404, never a 403 that would confirm it exists."""
import hashlib
import json
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import PATIENT, get_current_user, get_patient_profile, require_roles
from app.database.connection import get_db
from app.database.models import User
from app.database.notification_models import DeviceToken, DoseEvent, MedicineSchedule, Notification, NotificationPreference
from app.schemas.notifications import ConfirmIn, DeviceIn, PreferencesIn
from app.services import audit_service
from app.services import medicine_schedule_service as meds
from app.services import notification_scheduler as scheduler
from app.services import notification_service as ns
from app.services import notification_text as text
from app.utils.paging import page_of_query
from app.utils.validators import Offset, PathId, one_of

router = APIRouter(prefix="/api/notifications", tags=["notifications"])
medicine = APIRouter(prefix="/api/medicine", tags=["medicine reminders"])
patient_only = require_roles(PATIENT)

CATEGORY_FILTER = one_of(*text.CATEGORIES, name="category")
_recent: dict[tuple[str, int], deque] = defaultdict(deque)


def _rate_limit(kind: str, user_id: int, per_minute: int) -> None:
    """At most `per_minute` of this kind of call per user per minute (in this server process)."""
    now, window = time.monotonic(), _recent[(kind, user_id)]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= per_minute:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests. Please wait a moment and try again.")
    window.append(now)


def _own(db: Session, user: User, note_id: int) -> Notification:
    note = db.get(Notification, note_id)
    if note is None or note.recipient_user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found.")
    return note


# ------------------------------------------------------------------ the bell
@router.get("")
def list_notifications(response: Response, unread: bool = False, category: CATEGORY_FILTER = None, limit: int = 30, offset: Offset = 0,
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The signed-in user's notifications, newest first. The whole count is in X-Total-Count and the unread count in X-Unread-Count."""
    limit = max(1, min(limit, 100))
    query = ns.visible_query(user.id).order_by(Notification.scheduled_for.desc(), Notification.id.desc())
    if unread:
        query = query.where(Notification.status.notin_(("read", "dismissed")))
    if category:
        query = query.where(Notification.category == category.lower())
    rows = page_of_query(db, response, query, limit, offset)
    for row in rows:
        if row.status == "sent":
            row.status = "delivered"                                          # the app has fetched it
    db.commit()
    response.headers["X-Unread-Count"] = str(ns.unread_count(db, user.id))
    return [ns.to_out(r) for r in rows]


@router.get("/unread-count")
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"unread": ns.unread_count(db, user.id)}


@router.post("/read-all")
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = ns.now_utc()
    result = db.execute(update(Notification).where(Notification.recipient_user_id == user.id, Notification.scheduled_for <= now, Notification.status.notin_(("read", "dismissed")))
                        .values(status="read", read_at=now))
    db.commit()
    return {"marked": result.rowcount}


@router.post("/test")
def send_test(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """A test message to the signed-in user's own devices. Rate-limited."""
    _rate_limit("test", user.id, 3)
    note = ns.notify(db, user.id, "TEST", dedupe_key=f"test:{user.id}:{int(time.time() * 1000)}")
    return {"sent": bool(note), "log_only": get_settings().notifications_log_only}


@router.post("/{notification_id}/read")
def mark_one_read(notification_id: PathId, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    note = _own(db, user, notification_id)
    ns.mark_read(db, note)
    db.commit()
    return ns.to_out(note)


@router.post("/{notification_id}/dismiss")
def dismiss(notification_id: PathId, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    note = _own(db, user, notification_id)
    note.status = "dismissed"
    db.commit()
    return {"dismissed": True}


# ------------------------------------------------------------------ settings, consent and devices
def _prefs_out(db: Session, user_id: int) -> dict:
    prefs = ns.get_preferences(db, user_id)
    prefs["essential_categories"] = list(text.ESSENTIAL_CATEGORIES)
    prefs["languages"] = list(text.LANGUAGES)
    return prefs


@router.get("/preferences")
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _prefs_out(db, user.id)


@router.put("/preferences")
def update_preferences(data: PreferencesIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    changes = data.model_dump(exclude_unset=True)
    row = db.get(NotificationPreference, user.id) or NotificationPreference(user_id=user.id)
    db.add(row)
    current = ns.resolve_preferences(row if row.user_id else None)
    changed: list[str] = []
    if "categories" in changes and changes["categories"] is not None:
        cats = {**current["categories"], **changes["categories"]}
        for essential in text.ESSENTIAL_CATEGORIES:
            cats[essential] = True                                              # account and security messages cannot be switched off
        row.categories_json = json.dumps(cats)
        changed += [f"category {k} {'on' if v else 'off'}" for k, v in changes["categories"].items() if current["categories"].get(k) != v and k not in text.ESSENTIAL_CATEGORIES]
    if "channels" in changes and changes["channels"] is not None:
        chans = {**current["channels"], **changes["channels"], "in_app": True}
        row.channels_json = json.dumps(chans)
        changed += [f"channel {k} {'on' if v else 'off'}" for k, v in changes["channels"].items() if current["channels"].get(k) != v]
    for field in ("quiet_start", "quiet_end", "language", "daily_cap"):
        if changes.get(field) is not None:
            setattr(row, field, changes[field])
    if changes.get("lead_times") is not None:
        lead = {**current["lead_times"], **{k: v for k, v in changes["lead_times"].items() if v is not None}}
        row.lead_times_json = json.dumps(lead)
    if changes.get("medicine_times") is not None:
        row.medicine_times_json = json.dumps({**current["medicine_times"], **changes["medicine_times"]})
    if changes.get("show_details_on_lock_screen") is not None:
        if bool(row.show_details_on_lock_screen) != changes["show_details_on_lock_screen"]:
            changed.append(f"lock screen details {'on' if changes['show_details_on_lock_screen'] else 'off'}")
        row.show_details_on_lock_screen = changes["show_details_on_lock_screen"]
    db.commit()
    if changed:                                                                  # consent changes are written to the audit log (what changed, never any message text)
        audit_service.log_action(db, user, "NOTIFICATION_PREFERENCES_CHANGED", "user", user.id, request, "; ".join(changed)[:250])
    return _prefs_out(db, user.id)


@router.get("/push/config")
def push_config(_: User = Depends(get_current_user)):
    s = get_settings()
    return {"public_key": s.vapid_public_key or None, "enabled": bool(s.vapid_public_key and s.vapid_private_key) and not s.notifications_log_only, "log_only": s.notifications_log_only}


def _device_out(d: DeviceToken) -> dict:
    return {"id": d.id, "platform": d.platform, "label": d.label, "is_active": d.is_active, "last_seen": d.last_seen.isoformat() + "Z"}


@router.get("/devices")
def list_devices(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [_device_out(d) for d in db.scalars(select(DeviceToken).where(DeviceToken.user_id == user.id, DeviceToken.is_active.is_(True)).order_by(DeviceToken.id))]


@router.post("/devices", status_code=status.HTTP_201_CREATED)
def register_device(data: DeviceIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """One phone or browser. The same device registered again just refreshes it; a device that was used by another account moves to the account that registers it now."""
    _rate_limit("device", user.id, 10)
    digest = hashlib.sha256(data.token.encode()).hexdigest()
    row = db.scalar(select(DeviceToken).where(DeviceToken.token_hash == digest))
    if row is None:
        row = DeviceToken(user_id=user.id, platform=data.platform, token=data.token, token_hash=digest)
        db.add(row)
    row.user_id, row.platform, row.label, row.is_active, row.last_seen = user.id, data.platform, data.label, True, ns.now_utc()
    db.commit()
    audit_service.log_action(db, user, "NOTIFICATION_DEVICE_ADDED", "device", row.id, request, data.platform)
    return _device_out(row)


@router.delete("/devices/{device_id}")
def remove_device(device_id: PathId, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(DeviceToken, device_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Device not found.")
    row.is_active = False
    db.commit()
    audit_service.log_action(db, user, "NOTIFICATION_DEVICE_REMOVED", "device", row.id, request, row.platform)
    return {"removed": True}


@router.get("/unsubscribe")
def unsubscribe(token: str, request: Request, db: Session = Depends(get_db)):
    """The link at the bottom of an e-mail: switches that category off for that user with one tap. The token is signed, so it cannot be made for somebody else."""
    _rate_limit("unsubscribe", hash(request.client.host if request.client else "x") % 1_000_003, 20)
    found = scheduler.read_token(token[:200])
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This link is not valid.")
    user_id, category = found
    if category in text.ESSENTIAL_CATEGORIES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Account and security messages cannot be switched off.")
    row = db.get(NotificationPreference, user_id) or NotificationPreference(user_id=user_id)
    db.add(row)
    cats = {**ns.resolve_preferences(row if row.user_id else None)["categories"], category: False}
    row.categories_json = json.dumps(cats)
    db.commit()
    audit_service.log_action(db, db.get(User, user_id), "NOTIFICATION_PREFERENCES_CHANGED", "user", user_id, request, f"category {category} off (e-mail link)")
    return {"unsubscribed": category}


# ------------------------------------------------------------------ the patient's medicine schedule
def _row(db: Session, user: User, schedule_id: int) -> MedicineSchedule:
    patient = get_patient_profile(db, user)
    row = db.get(MedicineSchedule, schedule_id)
    if row is None or row.patient_id != patient.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Medicine not found.")
    return row


@medicine.get("/schedules")
def list_schedules(user: User = Depends(patient_only), db: Session = Depends(get_db)):
    patient = get_patient_profile(db, user)
    rows = db.scalars(select(MedicineSchedule).where(MedicineSchedule.patient_id == patient.id, MedicineSchedule.status.in_(("PROPOSED", "NEEDS_MANUAL", "ACTIVE")))
                      .order_by(MedicineSchedule.id.desc())).all()
    return [meds.schedule_out(r) for r in rows]


@medicine.post("/schedules/{schedule_id}/confirm")
def confirm_schedule(schedule_id: PathId, data: ConfirmIn, request: Request, user: User = Depends(patient_only), db: Session = Depends(get_db)):
    row = _row(db, user, schedule_id)
    try:
        meds.confirm(db, row, data.times, data.days)
    except meds.ScheduleError as exc:
        raise HTTPException(422, str(exc))
    db.commit()
    audit_service.log_action(db, user, "MEDICINE_SCHEDULE_CONFIRMED", "medicine_schedule", row.id, request, f"{len(json.loads(row.times_json or '[]'))} dose time(s)")       # the patient set their own reminder times
    return meds.schedule_out(row)


@medicine.get("/today")
def today(user: User = Depends(patient_only), db: Session = Depends(get_db)):
    patient = get_patient_profile(db, user)
    return [meds.dose_out(d) for d in meds.todays_doses(db, patient.id)]


def _dose_action(action, dose_id: int, user: User, db: Session):
    try:
        dose = action(db, dose_id, user.id)
        db.commit()
        return meds.dose_out(dose)
    except LookupError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dose not found.")
    except meds.ScheduleError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))


@medicine.post("/doses/{dose_id}/taken")
def dose_taken(dose_id: PathId, user: User = Depends(patient_only), db: Session = Depends(get_db)):
    return _dose_action(meds.take, dose_id, user, db)


@medicine.post("/doses/{dose_id}/skip")
def dose_skip(dose_id: PathId, user: User = Depends(patient_only), db: Session = Depends(get_db)):
    return _dose_action(meds.skip, dose_id, user, db)


@medicine.post("/doses/{dose_id}/snooze")
def dose_snooze(dose_id: PathId, user: User = Depends(patient_only), db: Session = Depends(get_db)):
    return _dose_action(meds.snooze, dose_id, user, db)


@medicine.get("/adherence")
def adherence(user: User = Depends(patient_only), db: Session = Depends(get_db)):
    patient = get_patient_profile(db, user)
    return meds.adherence(db, patient.id)

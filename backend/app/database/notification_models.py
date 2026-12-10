"""Notifications and medicine reminders: the tables behind the bell, the delivery loop and the dose schedule. Registered with the other tables (see the end of models.py)."""
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base
from app.database.models import PrescriptionItem, utcnow


class Notification(Base):
    """One message for one user. `title` and `body` may hold details and are shown only inside the logged-in app; push, e-mail and SMS never carry them (see notification_text).
    In the app a notification is visible from `scheduled_for`; `status` tells how far the background delivery to the other channels has got."""
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_list", "recipient_user_id", "status", "scheduled_for"), Index("ix_notifications_due", "status", "scheduled_for"))

    id: Mapped[int] = mapped_column(primary_key=True)
    recipient_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    type: Mapped[str] = mapped_column(String(40))
    category: Mapped[str] = mapped_column(String(20), index=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(String(500))
    data_json: Mapped[str | None] = mapped_column(Text)                       # the deep link and ids only, never health details
    priority: Mapped[str] = mapped_column(String(8), default="NORMAL")        # URGENT / NORMAL / LOW
    status: Mapped[str] = mapped_column(String(10), default="pending")        # pending / sent / delivered / read / dismissed / failed
    lang: Mapped[str] = mapped_column(String(5), default="en")
    scheduled_for: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    read_at: Mapped[datetime | None] = mapped_column(DateTime)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime)
    claimed_until: Mapped[datetime | None] = mapped_column(DateTime)
    dedupe_key: Mapped[str | None] = mapped_column(String(120), unique=True)
    related_type: Mapped[str | None] = mapped_column(String(20))
    related_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class NotificationDelivery(Base):
    """The hand-over of one notification to one outside channel (push, e-mail, SMS, WhatsApp, native). The in-app copy is the notification itself."""
    __tablename__ = "notification_deliveries"
    __table_args__ = (UniqueConstraint("notification_id", "channel", name="uq_delivery_notification_channel"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id"), index=True)
    channel: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="pending")        # pending / sent / failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime)
    error: Mapped[str | None] = mapped_column(String(200))                      # a reason only, never message text
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    categories_json: Mapped[str | None] = mapped_column(Text)                  # {"medicine": true, ...}; a missing category is on
    channels_json: Mapped[str | None] = mapped_column(Text)                    # {"push": true, ...}; in-app is on, every outside channel is off until the user opts in
    quiet_start: Mapped[str] = mapped_column(String(5), default="22:00")
    quiet_end: Mapped[str] = mapped_column(String(5), default="07:00")
    language: Mapped[str] = mapped_column(String(5), default="en")
    lead_times_json: Mapped[str | None] = mapped_column(Text)                  # {"appointment_hours": [24, 2], "refill_days": 3}
    medicine_times_json: Mapped[str | None] = mapped_column(Text)              # {"morning": "08:00", ...}
    show_details_on_lock_screen: Mapped[bool] = mapped_column(Boolean, default=False)
    daily_cap: Mapped[int] = mapped_column(Integer, default=6)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class DeviceToken(Base):
    __tablename__ = "device_tokens"
    __table_args__ = (UniqueConstraint("token_hash", name="uq_device_token_hash"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    platform: Mapped[str] = mapped_column(String(10))                          # web / android / ios
    token: Mapped[str] = mapped_column(Text)                                   # a web-push subscription (JSON) or an FCM / APNs token
    token_hash: Mapped[str] = mapped_column(String(64))
    label: Mapped[str | None] = mapped_column(String(60))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class MedicineSchedule(Base):
    """The daily dose times of one prescribed medicine. PROPOSED until the patient confirms the times; NEEDS_MANUAL when the frequency or duration could not be read safely."""
    __tablename__ = "medicine_schedules"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    prescription_item_id: Mapped[int] = mapped_column(ForeignKey("prescription_items.id"), unique=True)
    prescription_id: Mapped[int] = mapped_column(ForeignKey("prescriptions.id"), index=True)
    times_json: Mapped[str | None] = mapped_column(Text)                       # ["08:00", "20:00"] in hospital time
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(14), default="PROPOSED")        # PROPOSED / ACTIVE / NEEDS_MANUAL / STOPPED / COMPLETED
    reason: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    item: Mapped[PrescriptionItem] = relationship()


class DoseEvent(Base):
    """One dose at one time. The adherence record: taken, skipped or missed."""
    __tablename__ = "dose_events"
    __table_args__ = (UniqueConstraint("schedule_id", "due_at", name="uq_dose_schedule_time"), Index("ix_dose_patient_due", "patient_id", "due_at"))

    id: Mapped[int] = mapped_column(primary_key=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey("medicine_schedules.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    due_at: Mapped[datetime] = mapped_column(DateTime)                         # UTC
    status: Mapped[str] = mapped_column(String(10), default="DUE")             # DUE / TAKEN / SKIPPED / MISSED / CANCELLED
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime)
    snooze_count: Mapped[int] = mapped_column(Integer, default=0)
    acted_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    schedule: Mapped[MedicineSchedule] = relationship()

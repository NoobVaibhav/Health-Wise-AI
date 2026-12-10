"""Where things that already happen tell the notification system about it. One small function per event.

Rules for every hook here:
- it is called AFTER the main action was saved (committed), and only reads what the user who gets the message may see;
- it never raises and never slows the request down by more than a few inserts: a failure is logged (the type of error only, never the text) and the request succeeds;
- it never changes business data (the one exception, creating the medicine schedule of a new prescription, writes only the schedule tables).
Messages inside the app may name the medicine, the doctor or the test; push, e-mail and SMS never do (see notification_text).
"""
import functools
import hashlib
import logging
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Appointment, AuditLog, Doctor, HealthReport, LabTestOrder, Patient, Prescription, Referral, User, utcnow
from app.services import medicine_schedule_service as meds
from app.services import notification_service as ns
from app.utils import clock

log = logging.getLogger(__name__)


def safe(fn):
    """A notification problem must never break or fail the action that caused it."""
    @functools.wraps(fn)
    def wrapper(db: Session, *args, **kwargs):
        try:
            return fn(db, *args, **kwargs)
        except Exception as exc:
            log.warning("notification hook %s failed: %s", fn.__name__, type(exc).__name__)
            try:
                db.rollback()
            except Exception:
                pass
            return None
    return wrapper


def _when(local: datetime) -> str:
    return local.strftime("%d %b, %I:%M %p").lstrip("0")


def _short(local: datetime) -> str:
    """The only detail the outside text may carry: a day and a time."""
    today = clock.hospital_today()
    day = "today" if local.date() == today else "tomorrow" if local.date() == today + timedelta(days=1) else local.strftime("%d %b")
    return f"{day} {local.strftime('%I:%M %p').lstrip('0')}"


def _users(db: Session, role: str) -> list[int]:
    return list(db.scalars(select(User.id).where(User.role == role, User.is_active.is_(True))))


def _reception(db: Session) -> list[int]:
    """The staff who handle appointments: active employees who hold the check-in permission (the receptionist role), not every employee account."""
    from app.services.access_service import permissions_of
    return [u.id for u in db.scalars(select(User).where(User.role == "EMPLOYEE", User.is_active.is_(True))) if "opd.checkin" in permissions_of(db, u)]


# ------------------------------------------------------------------ appointments
def schedule_appointment_reminders(db: Session, appt: Appointment) -> int:
    """A reminder at each lead time that is still ahead (24 h and 2 h by default). The old ones are removed first, so a moved appointment never keeps its old reminders."""
    ns.cancel_pending(db, f"appt:{appt.id}:", commit=False)
    if appt.status not in ("SCHEDULED", "CONFIRMED"):
        return 0
    patient = db.get(Patient, appt.patient_id)
    prefs = ns.get_preferences(db, patient.user_id)
    at = ns.hospital_to_utc(appt.scheduled_at)
    made = 0
    for hours in sorted({int(h) for h in prefs["lead_times"].get("appointment_hours", [24, 2]) if 0 < int(h) <= 24 * 14}, reverse=True):
        when = at - timedelta(hours=hours)
        if when <= ns.now_utc():
            continue                                                                  # that moment has passed: never scheduled in the past
        made += bool(ns.notify(db, patient.user_id, "APPT_REMINDER", params={"doctor": appt.doctor.user.full_name, "when": _when(appt.scheduled_at), "when_short": _short(appt.scheduled_at)},
                               link="/patient/appointments", scheduled_for=when, dedupe_key=f"appt:{appt.id}:{appt.scheduled_at.isoformat()}:{hours}", related=("appointment", appt.id), commit=False))
    return made


@safe
def appointment_created(db: Session, appt: Appointment, actor_id: int | None) -> None:
    patient = db.get(Patient, appt.patient_id)
    params = {"doctor": appt.doctor.user.full_name, "when": _when(appt.scheduled_at), "when_short": _short(appt.scheduled_at)}
    if patient.user_id != actor_id:
        ns.notify(db, patient.user_id, "APPT_BOOKED", params=params, link="/patient/appointments", dedupe_key=f"appt-new:{appt.id}", related=("appointment", appt.id), commit=False)
    else:                                                                               # the patient booked it themselves: reception hears about it
        for uid in _reception(db):
            ns.notify(db, uid, "APPT_REQUEST", params={"what": f"{patient.user.full_name} booked an appointment with Dr. {params['doctor']} for {params['when']}."},
                      link="/employee/appointments", dedupe_key=f"appt-new-staff:{appt.id}:{uid}", related=("appointment", appt.id), commit=False)
    schedule_appointment_reminders(db, appt)
    db.commit()


@safe
def appointment_updated(db: Session, appt: Appointment, actor_id: int | None, old_status: str, old_time: datetime) -> None:
    patient = db.get(Patient, appt.patient_id)
    params = {"doctor": appt.doctor.user.full_name, "when": _when(appt.scheduled_at), "when_short": _short(appt.scheduled_at)}
    moved = appt.scheduled_at != old_time
    to_patient = patient.user_id != actor_id
    if appt.status == "CANCELLED" and old_status != "CANCELLED":
        ns.cancel_pending(db, f"appt:{appt.id}:", commit=False)
        if to_patient:
            ns.notify(db, patient.user_id, "APPT_CANCELLED", params=params, link="/patient/appointments", dedupe_key=f"appt-cancel:{appt.id}", related=("appointment", appt.id), commit=False)
        else:
            for uid in _reception(db):
                ns.notify(db, uid, "APPT_REQUEST", params={"what": f"{patient.user.full_name} cancelled the appointment with Dr. {params['doctor']} on {params['when']}."},
                          link="/employee/appointments", dedupe_key=f"appt-cancel-staff:{appt.id}:{uid}", related=("appointment", appt.id), commit=False)
    elif moved and appt.status in ("SCHEDULED", "CONFIRMED"):
        schedule_appointment_reminders(db, appt)
        if to_patient:
            ns.notify(db, patient.user_id, "APPT_RESCHEDULED", params=params, link="/patient/appointments", dedupe_key=f"appt-move:{appt.id}:{appt.scheduled_at.isoformat()}", related=("appointment", appt.id), commit=False)
    elif appt.status == "CONFIRMED" and old_status != "CONFIRMED":
        if to_patient:
            ns.notify(db, patient.user_id, "APPT_CONFIRMED", params=params, link="/patient/appointments", dedupe_key=f"appt-confirm:{appt.id}", related=("appointment", appt.id), commit=False)
        schedule_appointment_reminders(db, appt)
    elif appt.status == "COMPLETED":
        ns.cancel_pending(db, f"appt:{appt.id}:", commit=False)
    db.commit()


# ------------------------------------------------------------------ prescriptions and the pharmacy
@safe
def prescription_created(db: Session, rx: Prescription) -> None:
    patient = db.get(Patient, rx.patient_id)
    meds.create_schedules(db, rx)
    ns.notify(db, patient.user_id, "PRESCRIPTION_NEW", params={"doctor": rx.doctor.user.full_name}, link="/patient/medicines", dedupe_key=f"rx-new:{rx.id}", related=("prescription", rx.id), commit=False)
    for uid in _users(db, "PHARMACY"):
        ns.notify(db, uid, "RX_TO_DISPENSE", link="/pharmacy/prescriptions", dedupe_key=f"rx-dispense:{rx.id}:{uid}", related=("prescription", rx.id), commit=False)
    for order in db.scalars(select(LabTestOrder).where(LabTestOrder.prescription_id == rx.id)):
        for uid in _users(db, "LAB"):
            ns.notify(db, uid, "LAB_ORDER_NEW", params={"test": order.test_name}, link="/lab/tests", dedupe_key=f"lab-order:{order.id}:{uid}", related=("lab_order", order.id), commit=False)
    db.commit()


@safe
def prescription_cancelled(db: Session, rx: Prescription) -> None:
    patient = db.get(Patient, rx.patient_id)
    meds.stop_for_prescription(db, rx.id)
    ns.notify(db, patient.user_id, "PRESCRIPTION_CHANGED", link="/patient/prescriptions", dedupe_key=f"rx-cancel:{rx.id}", related=("prescription", rx.id), commit=False)
    db.commit()


@safe
def medicine_dispensed(db: Session, rx: Prescription) -> None:
    patient = db.get(Patient, rx.patient_id)
    kind = "PRESCRIPTION_READY" if rx.status == "DISPENSED" else "PRESCRIPTION_PARTIAL" if rx.status == "PARTIALLY_DISPENSED" else None
    if kind:
        ns.notify(db, patient.user_id, kind, link="/patient/prescriptions", dedupe_key=f"rx-{kind}:{rx.id}", related=("prescription", rx.id), commit=False)
        db.commit()


# ------------------------------------------------------------------ reports and results
@safe
def report_uploaded(db: Session, report: HealthReport, actor_id: int | None) -> None:
    patient = db.get(Patient, report.patient_id)
    if patient.user_id != actor_id:
        ns.notify(db, patient.user_id, "REPORT_UPLOADED", link="/patient/reports", dedupe_key=f"report-new:{report.id}", related=("report", report.id), commit=False)
    if report.assigned_doctor_id:
        doctor = db.get(Doctor, report.assigned_doctor_id)
        ns.notify(db, doctor.user_id, "PATIENT_REPORT_READY", params={"patient": patient.user.full_name}, link=f"/doctor/reports/{report.id}", dedupe_key=f"report-doctor:{report.id}", related=("report", report.id), commit=False)
    db.commit()


@safe
def report_reviewed(db: Session, report: HealthReport, doctor_name: str) -> None:
    """The doctor reviewed it, so the patient may now see the analysis (the same rule as the report screen)."""
    patient = db.get(Patient, report.patient_id)
    ns.notify(db, patient.user_id, "REPORT_REVIEWED", params={"doctor": doctor_name}, link=f"/patient/reports/{report.id}", dedupe_key=f"report-reviewed:{report.id}", related=("report", report.id), commit=False)
    ns.notify(db, patient.user_id, "REPORT_READY", link=f"/patient/reports/{report.id}", dedupe_key=f"report-ready:{report.id}", related=("report", report.id), commit=False)
    db.commit()


@safe
def lab_result_approved(db: Session, order: LabTestOrder) -> None:
    """The result was approved: the ordering doctor hears at once (urgently when a value is critical). The patient hears only after the doctor has seen it."""
    patient = db.get(Patient, order.patient_id)
    doctor = db.get(Doctor, order.doctor_id)
    if order.has_critical:
        ns.notify(db, doctor.user_id, "LAB_CRITICAL", params={"patient": patient.user.full_name, "test": order.test_name}, link=f"/doctor/patients/{patient.id}",
                  dedupe_key=f"lab-critical:{order.id}", related=("lab_order", order.id), commit=False)
    else:
        ns.notify(db, doctor.user_id, "PATIENT_REPORT_READY", params={"patient": patient.user.full_name}, link=f"/doctor/patients/{patient.id}",
                  dedupe_key=f"lab-approved-doctor:{order.id}", related=("lab_order", order.id), commit=False)
    db.commit()


@safe
def lab_result_released(db: Session, order: LabTestOrder) -> None:
    patient = db.get(Patient, order.patient_id)
    ns.notify(db, patient.user_id, "LAB_RESULT_APPROVED", params={"test": order.test_name}, link="/patient/reports", dedupe_key=f"lab-released:{order.id}", related=("lab_order", order.id), commit=False)
    db.commit()


@safe
def lab_awaiting_approval(db: Session, order: LabTestOrder) -> None:
    for uid in _users(db, "LAB"):
        ns.notify(db, uid, "LAB_APPROVAL_WAITING", params={"test": order.test_name}, link="/lab/tests", dedupe_key=f"lab-wait:{order.id}:{uid}", related=("lab_order", order.id), commit=False)
    db.commit()


# ------------------------------------------------------------------ referrals, countersign, billing, security
@safe
def referral_created(db: Session, referral: Referral) -> None:
    doctor = db.get(Doctor, referral.doctor_id)
    patient = db.get(Patient, referral.patient_id)
    ns.notify(db, doctor.user_id, "REFERRAL_NEW", params={"patient": patient.user.full_name}, link="/doctor/referrals", priority="URGENT" if referral.urgent else None,
              dedupe_key=f"referral:{referral.id}", related=("referral", referral.id), commit=False)
    db.commit()


def countersign_requested(db: Session, request_row) -> None:
    """Called inside the caller's transaction (the request is only flushed): the notification joins it and is saved or undone with it. A failure here rolls back only itself."""
    try:
        if not request_row.supervisor_id:
            return
        with db.begin_nested():
            supervisor, junior = db.get(Doctor, request_row.supervisor_id), db.get(Doctor, request_row.requested_by)
            ns.notify(db, supervisor.user_id, "COUNTERSIGN_WAITING", params={"doctor": junior.user.full_name}, link="/doctor/countersign", dedupe_key=f"countersign:{request_row.id}",
                      related=("countersign", request_row.id), commit=False)
    except Exception as exc:
        log.warning("notification hook countersign_requested failed: %s", type(exc).__name__)


@safe
def invoice_finalised(db: Session, invoice) -> None:
    patient = db.get(Patient, invoice.patient_id)
    ns.notify(db, patient.user_id, "BILL_GENERATED", params={"number": invoice.number or ""}, link="/patient/bills", dedupe_key=f"bill:{invoice.id}", related=("invoice", invoice.id), commit=False)
    db.commit()


@safe
def payment_received(db: Session, invoice, payment) -> None:
    patient = db.get(Patient, invoice.patient_id)
    ns.notify(db, patient.user_id, "PAYMENT_RECEIVED", params={"number": invoice.number or ""}, link="/patient/bills", dedupe_key=f"payment:{payment.id}", related=("invoice", invoice.id), commit=False)
    db.commit()


@safe
def repeated_failed_logins(db: Session, email_hint: str) -> None:
    """Five or more failed logins for one account in 15 minutes: every administrator is told once per hour (security messages cannot be switched off)."""
    count = db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "LOGIN_FAILED", AuditLog.details == email_hint.lower(), AuditLog.timestamp >= utcnow() - timedelta(minutes=15))) or 0      # the audit log stamps with the real clock, so the window uses it too
    if count < 5:
        return
    hour = clock.hospital_now().strftime("%Y%m%d%H")
    who = hashlib.sha256(email_hint.lower().encode()).hexdigest()[:12]                   # the address itself is not kept in the key
    for uid in _users(db, "ADMIN"):
        ns.notify(db, uid, "SECURITY_ALERT", params={"what": f"{count} failed login attempts for one account in a short time."}, link="/admin/audit-logs",
                  dedupe_key=f"failed-logins:{who}:{hour}:{uid}", commit=False)
    db.commit()

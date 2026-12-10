"""The notification core: creating, delivering, holding, retrying and cancelling; consent and preferences; who may read what; what the outside channels may say. Frozen clock, no sleeps."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.database.connection import SessionLocal
from app.database.models import Doctor, LabTestOrder, MedicineInventory, Patient, User
from app.database.notification_models import DeviceToken, Notification, NotificationDelivery
from app.services import notification_channels as channels
from app.services import notification_hooks as hooks
from app.services import notification_scheduler as scheduler
from app.services import notification_service as ns
from app.utils import clock
from tests.conftest import PASSWORD, login, upload
from tests.notification_helpers import RX_BODY, WEB_DEVICE, another_patient, clean_channels, freeze, notes, opt_in, run_all, run_due, types  # noqa: F401


def patient_user_id(world) -> int:
    with SessionLocal() as db:
        return db.get(Patient, world.patient_id).user_id


def make(world_user_id: int, type_="REPORT_UPLOADED", **kw):
    with SessionLocal() as db:
        row = ns.notify(db, world_user_id, type_, **kw)
        return row.id if row else None


def deliveries(note_id: int) -> list[NotificationDelivery]:
    with SessionLocal() as db:
        return list(db.scalars(select(NotificationDelivery).where(NotificationDelivery.notification_id == note_id)))


def at_utc(ist_text: str) -> datetime:
    return datetime.fromisoformat(ist_text) - timedelta(hours=5, minutes=30)


# ---------------------------------------------------------------- the bell: list, read, dismiss
def test_a_notification_shows_in_the_bell_with_an_unread_count_and_can_be_read_and_dismissed(client, world, freeze):
    uid = patient_user_id(world)
    first, second = make(uid, dedupe_key="a"), make(uid, "REPORT_READY", dedupe_key="b")
    r = client.get("/api/notifications", headers=world.patient)
    assert [n["id"] for n in r.json()] == [second, first] and r.headers["x-unread-count"] == "2" and r.headers["x-total-count"] == "2"
    assert client.get("/api/notifications/unread-count", headers=world.patient).json() == {"unread": 2}
    assert client.post(f"/api/notifications/{first}/read", headers=world.patient).json()["status"] == "read"
    assert client.get("/api/notifications/unread-count", headers=world.patient).json() == {"unread": 1}
    assert client.post(f"/api/notifications/{second}/dismiss", headers=world.patient).status_code == 200
    assert [n["id"] for n in notes(client, world.patient)] == [first]
    assert client.post("/api/notifications/read-all", headers=world.patient).json() == {"marked": 0}


def test_read_all_marks_only_my_own_and_only_the_ones_already_due(client, world, freeze):
    uid = patient_user_id(world)
    make(uid, dedupe_key="a")
    make(uid, "REPORT_READY", dedupe_key="later", scheduled_for=ns.now_utc() + timedelta(hours=3))
    with SessionLocal() as db:
        doctor_user = db.get(Doctor, world.doctor_id).user_id
    make(doctor_user, "PATIENT_REPORT_READY", params={"patient": "X"}, dedupe_key="doc")
    assert client.post("/api/notifications/read-all", headers=world.patient).json() == {"marked": 1}
    assert client.get("/api/notifications/unread-count", headers=world.doctor).json() == {"unread": 1}
    freeze("2026-11-09T14:00:00")
    assert client.get("/api/notifications/unread-count", headers=world.patient).json() == {"unread": 1}      # the later one is due now and still unread


def test_filters_and_paging_of_the_list(client, world, freeze):
    uid = patient_user_id(world)
    for i in range(5):
        make(uid, dedupe_key=f"r{i}")
    make(uid, "BILL_GENERATED", params={"number": "B1"}, dedupe_key="bill")
    assert len(notes(client, world.patient, category="billing")) == 1
    assert len(notes(client, world.patient, limit=4)) == 4 and len(notes(client, world.patient, limit=4, offset=4)) == 2
    client.post(f"/api/notifications/{notes(client, world.patient)[0]['id']}/read", headers=world.patient)
    assert len(notes(client, world.patient, unread="true")) == 5
    for bad in ("category=nonsense", "limit=abc", "offset=-1", "unread=maybe"):
        assert client.get(f"/api/notifications?{bad}", headers=world.patient).status_code == 422


# ---------------------------------------------------------------- who may read what
def test_nobody_can_read_dismiss_or_mark_another_users_notification(client, world, freeze):
    nid = make(patient_user_id(world), dedupe_key="mine")
    _, other = another_patient(client, world)
    assert notes(client, other) == [] and notes(client, world.doctor) == []
    for path in (f"/api/notifications/{nid}/read", f"/api/notifications/{nid}/dismiss"):
        assert client.post(path, headers=other).status_code == 404 and client.post(path, headers=world.admin).status_code == 404
    assert notes(client, world.patient)[0]["status"] != "dismissed"
    assert client.get("/api/notifications").status_code in (401, 403)


def test_nobody_can_register_remove_or_list_another_users_device(client, world, freeze):
    device = opt_in(client, world.patient, "push")
    _, other = another_patient(client, world)
    assert client.delete(f"/api/notifications/devices/{device}", headers=other).status_code == 404
    assert client.get("/api/notifications/devices", headers=other).json() == []
    assert [d["id"] for d in client.get("/api/notifications/devices", headers=world.patient).json()] == [device]
    with SessionLocal() as db:
        assert db.get(DeviceToken, device).is_active is True
    assert client.delete(f"/api/notifications/devices/{device}", headers=world.patient).status_code == 200
    assert client.get("/api/notifications/devices", headers=world.patient).json() == []


def test_a_message_never_goes_to_a_deactivated_user(client, world, freeze):
    uid = patient_user_id(world)
    assert client.put(f"/api/admin/users/{uid}", headers=world.admin, json={"is_active": False}).status_code == 200
    assert make(uid, dedupe_key="x") is None


# ---------------------------------------------------------------- consent and preferences
def test_outside_channels_are_off_until_the_user_opts_in(client, world, freeze):
    uid = patient_user_id(world)
    prefs = client.get("/api/notifications/preferences", headers=world.patient).json()
    assert prefs["channels"] == {"in_app": True, "push": False, "email": False, "sms": False, "whatsapp": False}
    assert (prefs["quiet_start"], prefs["quiet_end"], prefs["language"], prefs["show_details_on_lock_screen"]) == ("22:00", "07:00", "en", False)
    assert deliveries(make(uid, dedupe_key="a")) == []
    opt_in(client, world.patient, "push")
    assert [d.channel for d in deliveries(make(uid, dedupe_key="b"))] == ["push"]


def test_a_category_can_be_switched_off_but_security_and_system_messages_cannot(client, world, freeze):
    uid = patient_user_id(world)
    r = client.put("/api/notifications/preferences", headers=world.patient, json={"categories": {"reports": False, "security": False, "system": False}})
    assert r.json()["categories"]["reports"] is False and r.json()["categories"]["security"] is True and r.json()["categories"]["system"] is True
    assert make(uid, "REPORT_UPLOADED", dedupe_key="a") is None
    assert make(uid, "TEST", dedupe_key="b") is not None


def test_consent_changes_are_written_to_the_audit_log_without_any_message_text(client, world, freeze):
    client.put("/api/notifications/preferences", headers=world.patient, json={"channels": {"push": True}, "categories": {"billing": False}, "show_details_on_lock_screen": True})
    logs = client.get("/api/admin/audit-logs?action=NOTIFICATION_PREFERENCES_CHANGED", headers=world.admin).json()
    assert logs and all(w in logs[0]["details"] for w in ("channel push on", "category billing off", "lock screen details on"))
    d = client.post("/api/notifications/devices", headers=world.patient, json=WEB_DEVICE)
    assert d.status_code == 201
    assert client.get("/api/admin/audit-logs?action=NOTIFICATION_DEVICE_ADDED", headers=world.admin).json()
    assert "push.example.test" not in str(client.get("/api/admin/audit-logs?limit=200", headers=world.admin).json())     # the token is never logged


def test_consent_withdrawn_after_a_message_was_queued_stops_that_message(client, world, freeze):
    uid = patient_user_id(world)
    opt_in(client, world.patient, "push")
    nid = make(uid, dedupe_key="a", scheduled_for=ns.now_utc() + timedelta(hours=1))
    client.put("/api/notifications/preferences", headers=world.patient, json={"channels": {"push": False}})
    freeze("2026-11-09T11:30:00")
    run_due()
    assert [(d.status, d.error) for d in deliveries(nid)] == [("skipped", "The user switched this off.")] and channels.SENT_LOG == []


@pytest.mark.parametrize("body", [
    {"language": "fr"}, {"language": "HI"}, {"quiet_start": "25:00"}, {"quiet_start": "7:00"}, {"quiet_end": "07:60"}, {"categories": {"made_up": True}}, {"categories": {"reports": "yes"}},
    {"channels": {"telegram": True}}, {"channels": {"push": 1}}, {"daily_cap": 0}, {"daily_cap": 21}, {"lead_times": {"appointment_hours": [0]}}, {"lead_times": {"appointment_hours": [400]}},
    {"lead_times": {"appointment_hours": [1, 2, 3, 4, 5]}}, {"lead_times": {"refill_days": 15}}, {"lead_times": {"x": 1}}, {"medicine_times": {"midnight": "00:00"}},
    {"medicine_times": {"morning": "8am"}}, {"show_details_on_lock_screen": "maybe"}, {"unknown": 1}, {"categories": []}, {"quiet_start": None, "language": 5}])
def test_bad_preferences_are_a_clean_422(client, world, body):
    assert client.put("/api/notifications/preferences", headers=world.patient, json=body).status_code == 422


def test_good_preferences_are_saved_and_come_back(client, world, freeze):
    body = {"language": "mr", "quiet_start": "23:00", "quiet_end": "06:30", "lead_times": {"appointment_hours": [48, 3], "refill_days": 5}, "medicine_times": {"morning": "07:15"}, "daily_cap": 3}
    got = client.put("/api/notifications/preferences", headers=world.patient, json=body).json()
    assert (got["language"], got["quiet_start"], got["quiet_end"], got["daily_cap"]) == ("mr", "23:00", "06:30", 3)
    assert got["lead_times"] == {"appointment_hours": [48, 3], "refill_days": 5} and got["medicine_times"]["morning"] == "07:15" and got["medicine_times"]["evening"] == "20:00"
    assert client.get("/api/notifications/preferences", headers=world.patient).json() == got


@pytest.mark.parametrize("lang,title", [("en", "Report received"), ("hi", "रिपोर्ट मिली"), ("mr", "रिपोर्ट मिळाला")])
def test_the_text_follows_the_users_language(client, world, freeze, lang, title):
    client.put("/api/notifications/preferences", headers=world.patient, json={"language": lang})
    make(patient_user_id(world), dedupe_key="a")
    assert notes(client, world.patient)[0]["title"] == title


# ---------------------------------------------------------------- devices
@pytest.mark.parametrize("body", [
    {"platform": "web", "token": "not json at all, but long enough"}, {"platform": "web", "token": '{"endpoint": "http://insecure.example.test/x", "keys": {"p256dh": "aaaaaaaaaa", "auth": "bbbbbbbbbb"}}'},
    {"platform": "web", "token": '{"endpoint": "https://push.example.test/abcdef", "keys": {}}'}, {"platform": "android", "token": "short"}, {"platform": "android", "token": "has spaces and <tags> 1234567890"},
    {"platform": "windows", "token": "a" * 40}, {"platform": "ios", "token": "a" * 5000}, {"token": "a" * 40}, {"platform": "android", "token": "a" * 40, "extra": 1}])
def test_bad_devices_are_a_clean_422(client, world, body):
    assert client.post("/api/notifications/devices", headers=world.patient, json=body).status_code == 422


def test_a_phone_token_is_accepted_and_registering_the_same_device_twice_keeps_one(client, world, freeze):
    one = client.post("/api/notifications/devices", headers=world.patient, json={"platform": "android", "token": "fcm:APA91bExampleTokenValue-1234567890", "label": "  My <b>phone</b> "})
    two = client.post("/api/notifications/devices", headers=world.patient, json={"platform": "android", "token": "fcm:APA91bExampleTokenValue-1234567890"})
    assert one.status_code == two.status_code == 201 and one.json()["id"] == two.json()["id"] and one.json()["label"] == "My bphone/b"
    assert len(client.get("/api/notifications/devices", headers=world.patient).json()) == 1


def test_a_device_follows_the_account_that_registered_it_last(client, world, freeze):
    opt_in(client, world.patient, "push")
    assert client.post("/api/notifications/devices", headers=world.doctor, json=WEB_DEVICE).status_code == 201
    assert client.get("/api/notifications/devices", headers=world.patient).json() == []
    assert len(client.get("/api/notifications/devices", headers=world.doctor).json()) == 1


def test_the_test_message_is_rate_limited_and_log_only(client, world, freeze):
    opt_in(client, world.patient, "push")
    codes = [client.post("/api/notifications/test", headers=world.patient).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    run_due()
    assert all(m["channel"] == "push" for m in channels.SENT_LOG) and client.post("/api/notifications/test", headers=world.doctor).json()["log_only"] is True
    assert client.get("/api/notifications/push/config", headers=world.patient).json() == {"public_key": None, "enabled": False, "log_only": True}


# ---------------------------------------------------------------- idempotence, claiming, retries
def test_the_same_reminder_is_never_created_or_sent_twice(client, world, freeze):
    uid = patient_user_id(world)
    opt_in(client, world.patient, "push")
    assert make(uid, dedupe_key="same") is not None and make(uid, dedupe_key="same") is None and make(uid, dedupe_key="same") is None
    run_due()
    run_due()
    assert len(channels.SENT_LOG) == 1
    with SessionLocal() as db:
        assert len(db.scalars(select(Notification).where(Notification.dedupe_key == "same")).all()) == 1


def test_two_workers_cannot_both_take_the_same_message(client, world, freeze):
    uid = patient_user_id(world)
    opt_in(client, world.patient, "push")
    make(uid, dedupe_key="a")
    from sqlalchemy import update
    with SessionLocal() as first, SessionLocal() as second:
        now = ns.now_utc()
        claim = lambda db: db.execute(update(Notification).where(Notification.status == "pending", (Notification.claimed_until.is_(None)) | (Notification.claimed_until < now)).values(claimed_until=now + scheduler.CLAIM)).rowcount
        got = [claim(first), None]
        first.commit()
        got[1] = claim(second)
        second.commit()
    assert got == [1, 0]
    assert run_due()["claimed"] == 0                                    # the claim holds: a third worker finds nothing to take
    freeze("2026-11-09T10:06:00")                                       # the claim expires by itself (a worker that died)
    assert run_due()["sent"] == 1


def test_a_failing_channel_is_retried_with_growing_delays_and_stops_at_the_cap(client, world, freeze):
    class Down(channels.Adapter):
        calls = 0

        def send(self, message):
            Down.calls += 1
            raise channels.ChannelError("The provider is down.")
    channels.set_adapter("push", Down())
    opt_in(client, world.patient, "push")
    nid = make(patient_user_id(world), dedupe_key="a")
    assert run_due()["retried"] == 1 and run_due()["claimed"] == 0                  # the second try waits for its time
    waits = []
    for minute in (3, 10, 25):                                                      # 2 min, then 4, then 8 minutes after each failure
        d = deliveries(nid)[0]
        waits.append(d.next_attempt_at)
        freeze(f"2026-11-09T10:{minute:02d}:00" if minute < 60 else "2026-11-09T11:00:00")
        run_due()
    d = deliveries(nid)[0]
    assert (d.status, d.attempts, Down.calls) == ("failed", 4, 4) and d.error == "The provider is down."
    assert waits[0] < waits[1] < waits[2]
    with SessionLocal() as db:
        assert db.get(Notification, nid).status == "failed"
    assert notes(client, world.patient)[0]["id"] == nid                              # still in the app: only the push failed
    run_due()
    assert Down.calls == 4                                                           # the cap holds


def test_a_channel_that_cannot_work_is_not_retried_and_a_crashing_adapter_does_not_stop_the_loop(client, world, freeze):
    uid = patient_user_id(world)
    opt_in(client, world.patient, "push", "sms")

    class Crash(channels.Adapter):
        def send(self, message):
            raise RuntimeError("bug in the adapter with secret detail")
    channels.set_adapter("push", Crash())
    channels.set_adapter("sms", channels.NotConfiguredAdapter("sms"))
    a, b = make(uid, "APPT_REMINDER", params={"doctor": "D", "when": "x"}, dedupe_key="a"), make(uid, "REPORT_UPLOADED", dedupe_key="b")
    stats = run_due()
    assert stats["failed"] == 1 and stats["retried"] == 2 or stats["retried"] >= 1
    sms = [d for d in deliveries(a) if d.channel == "sms"]
    assert sms and sms[0].status == "failed" and sms[0].attempts == 1
    assert all("secret detail" not in (d.error or "") for d in deliveries(a) + deliveries(b))        # an error text from inside never reaches the table


# ---------------------------------------------------------------- quiet hours and the daily cap
def test_quiet_hours_hold_the_outside_message_until_morning_but_not_urgent_ones_or_the_dose_reminder(client, world, freeze):
    uid = patient_user_id(world)
    opt_in(client, world.patient, "push")
    freeze("2026-11-09T23:00:00")
    normal = make(uid, "REPORT_UPLOADED", dedupe_key="n")
    urgent = make(uid, "REPORT_UPLOADED", dedupe_key="u", priority="URGENT")
    dose = make(uid, "MEDICINE_DUE", params={"medicine": "M", "dose": "1"}, dedupe_key="d")
    assert deliveries(normal)[0].next_attempt_at == at_utc("2026-11-10T07:00:00")
    assert deliveries(urgent)[0].next_attempt_at == ns.now_utc() and deliveries(dose)[0].next_attempt_at == ns.now_utc()
    run_due()
    assert sorted(m["notification_id"] for m in channels.SENT_LOG) == sorted([urgent, dose])
    assert {n["id"] for n in notes(client, world.patient)} == {normal, urgent, dose}                  # in the app they are all there at once
    freeze("2026-11-10T06:59:00")
    run_due()
    assert len(channels.SENT_LOG) == 2
    freeze("2026-11-10T07:00:00")
    run_due()
    assert [m["notification_id"] for m in channels.SENT_LOG][-1] == normal


def test_quiet_hours_that_cross_midnight_and_ones_that_do_not(client, world, freeze):
    p = ns.resolve_preferences(None)
    assert ns.in_quiet_hours(p, at_utc("2026-11-09T22:00:00")) and ns.in_quiet_hours(p, at_utc("2026-11-10T06:59:00")) and ns.in_quiet_hours(p, at_utc("2026-11-10T00:00:00"))
    assert not ns.in_quiet_hours(p, at_utc("2026-11-10T07:00:00")) and not ns.in_quiet_hours(p, at_utc("2026-11-09T21:59:00"))
    day = {**p, "quiet_start": "13:00", "quiet_end": "15:00"}
    assert ns.in_quiet_hours(day, at_utc("2026-11-09T14:00:00")) and not ns.in_quiet_hours(day, at_utc("2026-11-09T15:00:00"))
    assert not ns.in_quiet_hours({**p, "quiet_start": "08:00", "quiet_end": "08:00"}, at_utc("2026-11-09T08:00:00"))        # equal times: no quiet hours
    assert ns.after_quiet_hours(p, at_utc("2028-02-28T23:30:00")) == at_utc("2028-02-29T07:00:00")                        # across a leap day
    assert ns.after_quiet_hours(p, at_utc("2026-12-31T23:30:00")) == at_utc("2027-01-01T07:00:00")                        # across a year


def test_a_message_that_was_held_is_held_again_if_the_clock_is_still_quiet_when_it_is_tried(client, world, freeze):
    uid = patient_user_id(world)
    opt_in(client, world.patient, "push")
    nid = make(uid, dedupe_key="a")
    client.put("/api/notifications/preferences", headers=world.patient, json={"quiet_start": "09:00", "quiet_end": "11:00"})      # quiet hours chosen after queueing
    stats = run_due()
    assert stats["held"] == 1 and channels.SENT_LOG == [] and deliveries(nid)[0].next_attempt_at == at_utc("2026-11-09T11:00:00")


def test_a_reminder_is_never_scheduled_in_the_past(client, world, freeze):
    uid = patient_user_id(world)
    assert make(uid, dedupe_key="old", scheduled_for=ns.now_utc() - timedelta(hours=1)) is None
    assert make(uid, dedupe_key="slightly late", scheduled_for=ns.now_utc() - timedelta(minutes=3)) is not None          # within the 5 minute grace
    with SessionLocal() as db:
        assert db.scalar(select(Notification.scheduled_for).where(Notification.dedupe_key == "slightly late")) == ns.now_utc()


def test_the_daily_cap_limits_outside_messages_that_are_not_urgent(client, world, freeze):
    uid = patient_user_id(world)
    opt_in(client, world.patient, "push")
    client.put("/api/notifications/preferences", headers=world.patient, json={"daily_cap": 2})
    ids = [make(uid, "REPORT_UPLOADED", dedupe_key=f"n{i}") for i in range(4)] + [make(uid, "REPORT_UPLOADED", dedupe_key="urgent", priority="URGENT")]
    run_due()
    statuses = [deliveries(i)[0].status for i in ids]
    assert statuses.count("sent") == 3 and statuses.count("skipped") == 2 and statuses[-1] == "sent"                 # two normal ones and the urgent one
    assert len(notes(client, world.patient)) == 5                                                                       # everything is still in the app


# ---------------------------------------------------------------- what the outside channels may say
def test_push_email_and_sms_never_carry_a_medicine_a_doctor_or_a_value(client, world, freeze):
    uid = patient_user_id(world)
    opt_in(client, world.patient, "push", "email", "sms")
    make(uid, "MEDICINE_DUE", params={"medicine": "Metformin", "dose": "500 mg"}, dedupe_key="m", scheduled_for=ns.now_utc())
    make(uid, "APPT_REMINDER", params={"doctor": "Anjali Sharma", "when": "10 Nov, 11:00 AM", "when_short": "tomorrow 11:00 AM"}, dedupe_key="a")
    make(uid, "LAB_RESULT_APPROVED", params={"test": "HbA1c 9.1"}, dedupe_key="l")
    make(uid, "REPORT_READY", dedupe_key="r")
    run_due()
    assert channels.SENT_LOG
    for m in channels.SENT_LOG:
        said = f"{m['title']} {m['body']}".lower()
        assert not any(w in said for w in ("metformin", "500", "anjali", "sharma", "hba1c", "9.1", "diagnos", "result for")), said
    sms = [m for m in channels.SENT_LOG if m["channel"] == "sms"]
    assert [m["body"] for m in sms] == ["Appointment tomorrow 11:00 AM."] and sms[0]["address"] == "9999999999"
    in_app = {n["type"]: n for n in notes(client, world.patient)}
    assert "Metformin" in in_app["MEDICINE_DUE"]["body"] and "Anjali Sharma" in in_app["APPT_REMINDER"]["body"]       # the details are inside the app


def test_the_user_can_choose_to_show_more_on_the_lock_screen_and_the_default_is_off(client, world, freeze):
    uid = patient_user_id(world)
    opt_in(client, world.patient, "push")
    make(uid, "MEDICINE_DUE", params={"medicine": "Metformin", "dose": "500 mg"}, dedupe_key="one")
    run_due()
    assert "Metformin" not in channels.SENT_LOG[-1]["body"]
    client.put("/api/notifications/preferences", headers=world.patient, json={"show_details_on_lock_screen": True})
    make(uid, "MEDICINE_DUE", params={"medicine": "Metformin", "dose": "500 mg"}, dedupe_key="two")
    run_due()
    assert "Metformin" in channels.SENT_LOG[-1]["body"]


def test_email_has_an_unsubscribe_link_that_works_in_one_tap_and_cannot_be_forged(client, world, freeze):
    uid = patient_user_id(world)
    opt_in(client, world.patient, "email")
    make(uid, "REPORT_READY", dedupe_key="a")
    run_due()
    mail = channels.SENT_LOG[-1]
    assert mail["channel"] == "email" and mail["address"] == "rahul@example.com" and "/api/notifications/unsubscribe?token=" in mail["unsubscribe_url"]
    token = mail["unsubscribe_url"].split("token=")[1]
    assert client.get(f"/api/notifications/unsubscribe?token={token}").json() == {"unsubscribed": "reports"}
    assert client.get("/api/notifications/preferences", headers=world.patient).json()["categories"]["reports"] is False
    assert make(uid, "REPORT_READY", dedupe_key="b") is None
    forged = token.replace(f"{uid}.", f"{uid + 1}.", 1)
    assert client.get(f"/api/notifications/unsubscribe?token={forged}").status_code == 404
    assert client.get("/api/notifications/unsubscribe?token=garbage").status_code == 404
    assert client.get(f"/api/notifications/unsubscribe?token={scheduler.sign(uid, 'security')}").status_code == 400


def test_a_deep_link_can_only_be_a_path_inside_the_app(client, world, freeze):
    uid = patient_user_id(world)
    for i, link in enumerate(["https://evil.example", "//evil.example", "javascript:alert(1)", "/a/../../etc", "/ok path", ""]):
        make(uid, dedupe_key=f"l{i}", link=link)
    assert {n["link"] for n in notes(client, world.patient)} == {"/patient"}
    make(uid, dedupe_key="good", link="/patient/reports/5")
    assert notes(client, world.patient)[0]["link"] == "/patient/reports/5"


# ---------------------------------------------------------------- appointments: reminders follow the appointment
def book(client, world, when, who="employee"):
    body = {"doctor_id": world.doctor_id, "scheduled_at": when}
    if who == "employee":
        body["patient_id"] = world.patient_id
    r = client.post("/api/appointments", headers=getattr(world, who), json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def reminders(aid: int) -> list[datetime]:
    with SessionLocal() as db:
        return sorted(db.scalars(select(Notification.scheduled_for).where(Notification.dedupe_key.like(f"appt:{aid}:%"))))


def test_booking_confirms_to_the_patient_and_schedules_the_24_hour_and_2_hour_reminders(client, world, freeze):
    aid = book(client, world, "2026-11-10T11:00:00")
    assert "APPT_BOOKED" in types(client, world.patient)
    assert reminders(aid) == [at_utc("2026-11-09T11:00:00"), at_utc("2026-11-10T09:00:00")]
    assert "APPT_REMINDER" not in types(client, world.patient)
    freeze("2026-11-09T11:00:00")
    assert types(client, world.patient).count("APPT_REMINDER") == 1
    freeze("2026-11-10T09:00:00")
    assert types(client, world.patient).count("APPT_REMINDER") == 2


def test_a_reminder_whose_moment_has_already_passed_is_not_made(client, world, freeze):
    aid = book(client, world, "2026-11-09T11:30:00")                     # 90 minutes ahead: the 24 h and 2 h moments are both past
    assert reminders(aid) == []
    aid2 = book(client, world, "2026-11-09T14:00:00")                    # 4 hours ahead: only the 2 h reminder is still ahead
    assert reminders(aid2) == [at_utc("2026-11-09T12:00:00")]


def test_rescheduling_replaces_the_reminders_and_cancelling_removes_them(client, world, freeze):
    aid = book(client, world, "2026-11-10T11:00:00")
    r = client.put(f"/api/appointments/{aid}", headers=world.employee, json={"scheduled_at": "2026-11-11T12:00:00"})
    assert r.status_code == 200
    assert reminders(aid) == [at_utc("2026-11-10T12:00:00"), at_utc("2026-11-11T10:00:00")]
    assert "APPT_RESCHEDULED" in types(client, world.patient)
    r = client.put(f"/api/appointments/{aid}", headers=world.employee, json={"status": "CANCELLED"})
    assert r.status_code == 200 and reminders(aid) == []
    assert "APPT_CANCELLED" in types(client, world.patient)
    freeze("2026-11-11T10:00:00")
    assert "APPT_REMINDER" not in types(client, world.patient)


def test_a_patient_who_books_or_cancels_themselves_is_not_told_about_their_own_action_but_reception_is(client, world, freeze):
    aid = book(client, world, "2026-11-10T11:00:00", who="patient")
    assert "APPT_BOOKED" not in types(client, world.patient) and "APPT_REQUEST" in types(client, world.employee)
    client.put(f"/api/appointments/{aid}", headers=world.patient, json={"status": "CANCELLED"})
    assert "APPT_CANCELLED" not in types(client, world.patient)
    assert [n for n in notes(client, world.employee) if n["type"] == "APPT_REQUEST" and "cancelled" in n["body"]]
    assert reminders(aid) == []


def test_confirming_by_the_doctor_tells_the_patient_once(client, world, freeze):
    aid = book(client, world, "2026-11-10T11:00:00")
    client.put(f"/api/appointments/{aid}", headers=world.doctor, json={"status": "CONFIRMED"})
    client.put(f"/api/appointments/{aid}", headers=world.doctor, json={"status": "CONFIRMED"})
    assert types(client, world.patient).count("APPT_CONFIRMED") == 1


# ---------------------------------------------------------------- a notification problem never breaks the action
def test_a_crash_in_the_notification_code_does_not_fail_or_slow_the_booking(client, world, freeze, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("the notification table is gone")
    monkeypatch.setattr(ns, "notify", boom)
    assert client.post("/api/appointments", headers=world.employee, json={"doctor_id": world.doctor_id, "scheduled_at": "2026-11-10T11:00:00", "patient_id": world.patient_id}).status_code == 201
    rx = client.post("/api/prescriptions", headers=world.doctor, json={**RX_BODY, "patient_id": world.patient_id})
    assert rx.status_code == 201, rx.text
    assert client.get("/api/appointments", headers=world.employee).json()


def test_a_failing_outside_channel_does_not_touch_the_booking(client, world, freeze):
    class Boom(channels.Adapter):
        def send(self, message):
            raise RuntimeError("provider exploded")
    for name in ("push", "email", "sms"):
        channels.set_adapter(name, Boom())
    opt_in(client, world.patient, "push", "email", "sms")
    aid = book(client, world, "2026-11-10T11:00:00")
    freeze("2026-11-10T09:30:00")
    run_all()
    assert aid in [a["id"] for a in client.get("/api/appointments", headers=world.patient).json()] and "APPT_REMINDER" in types(client, world.patient)


# ---------------------------------------------------------------- reports, results, referrals, countersign, security, daily summaries
def test_a_report_tells_the_assigned_doctor_only_and_the_patient_only_after_review(client, world, freeze):
    import pathlib
    sample = pathlib.Path(__file__).resolve().parent / "fixtures" / "kamal_diagnostic_sample_report.pdf"
    r = upload(client, world.employee, world.patient_id, sample.name, sample.read_bytes(), world.doctor_id)
    assert r.status_code in (200, 201), r.text
    rid = r.json()["id"]
    assert "PATIENT_REPORT_READY" in types(client, world.doctor) and types(client, world.other_doctor) == []
    assert types(client, world.patient) == ["REPORT_UPLOADED"]
    assert client.put(f"/api/doctor/reports/{rid}/review", headers=world.doctor, json={"decision": "APPROVED", "comment": "Seen"}).status_code == 200
    assert {"REPORT_REVIEWED", "REPORT_READY"} <= set(types(client, world.patient)) and types(client, world.other_doctor) == []
    reviewed = [n for n in notes(client, world.patient) if n["type"] == "REPORT_REVIEWED"][0]
    assert reviewed["link"] == f"/patient/reports/{rid}" and "Anjali Sharma" in reviewed["body"]


def test_a_critical_lab_result_is_urgent_to_the_doctor_and_reaches_the_patient_only_after_the_doctor_has_seen_it(client, world, freeze):
    with SessionLocal() as db:
        order = LabTestOrder(patient_id=world.patient_id, doctor_id=world.doctor_id, test_name="Potassium", has_critical=True)
        db.add(order)
        db.commit()
        hooks.lab_result_approved(db, order)
    got = notes(client, world.doctor)
    assert [(n["type"], n["priority"]) for n in got] == [("LAB_CRITICAL", "URGENT")] and "Rahul Patil" in got[0]["body"]
    assert types(client, world.patient) == [] and types(client, world.other_doctor) == []
    with SessionLocal() as db:
        hooks.lab_result_released(db, db.scalar(select(LabTestOrder)))
        hooks.lab_result_released(db, db.scalar(select(LabTestOrder)))                      # twice: still one message
    assert types(client, world.patient) == ["LAB_RESULT_APPROVED"]


def test_a_junior_doctors_countersign_request_reaches_the_supervisor_only(client, world, freeze):
    from app.database.models import CountersignRequest
    from app.services import grade_service
    with SessionLocal() as db:
        row = CountersignRequest(kind="PRESCRIPTION", item_id=1, patient_id=world.patient_id, requested_by=world.doctor_id, supervisor_id=world.other_doctor_id, status="PENDING", summary="x")
        db.add(row)
        db.flush()
        hooks.countersign_requested(db, row)
        db.commit()
    assert types(client, world.other_doctor) == ["COUNTERSIGN_WAITING"] and types(client, world.doctor) == [] and types(client, world.patient) == []
    assert "Dr. Anjali Sharma" in notes(client, world.other_doctor)[0]["body"] and grade_service


def test_a_countersign_notification_is_part_of_the_callers_transaction(client, world, freeze):
    from app.database.models import CountersignRequest
    with SessionLocal() as db:
        row = CountersignRequest(kind="PRESCRIPTION", item_id=1, patient_id=world.patient_id, requested_by=world.doctor_id, supervisor_id=world.other_doctor_id, status="PENDING", summary="x")
        db.add(row)
        db.flush()
        hooks.countersign_requested(db, row)
        db.rollback()                                                                       # the caller's action failed: nothing is left behind
    assert types(client, world.other_doctor) == []


def test_five_failed_logins_tell_every_administrator_once_and_it_cannot_be_switched_off(client, world, freeze):
    client.put("/api/notifications/preferences", headers=world.admin, json={"categories": {"security": False}})
    for _ in range(4):
        client.post("/api/auth/login", json={"email": "rahul@example.com", "password": "wrong-password"})
    assert types(client, world.admin) == []
    for _ in range(3):
        client.post("/api/auth/login", json={"email": "rahul@example.com", "password": "wrong-password"})
    alerts = [n for n in notes(client, world.admin) if n["type"] == "SECURITY_ALERT"]
    assert len(alerts) == 1 and alerts[0]["priority"] == "URGENT" and "rahul" not in alerts[0]["body"].lower()


def test_doctors_get_a_morning_summary_and_the_pharmacy_a_stock_summary_once_a_day(client, world, freeze):
    with SessionLocal() as db:
        db.add(MedicineInventory(medicine_name="Paracetamol", quantity=2, reorder_level=10))
        db.commit()
    client.post("/api/appointments", headers=world.employee, json={"doctor_id": world.doctor_id, "scheduled_at": "2026-11-09T14:00:00", "patient_id": world.patient_id})
    freeze("2026-11-09T07:00:00")
    run_all()
    assert "DAY_SCHEDULE" not in types(client, world.doctor)                                  # not before 07:30
    freeze("2026-11-09T08:00:00")
    run_all()
    run_all()
    assert types(client, world.doctor).count("DAY_SCHEDULE") == 1 and types(client, world.pharmacy).count("STOCK_DIGEST") == 1
    assert "Rahul" not in notes(client, world.doctor)[0]["body"]


def test_old_read_notifications_are_removed_after_the_retention_period_and_unread_pending_ones_stay(client, world, freeze):
    uid = patient_user_id(world)
    old, fresh, pending = make(uid, dedupe_key="old"), make(uid, dedupe_key="fresh"), make(uid, dedupe_key="pending", scheduled_for=ns.now_utc() + timedelta(days=200))
    client.post(f"/api/notifications/{old}/read", headers=world.patient)
    with SessionLocal() as db:
        db.get(Notification, old).updated_at = ns.now_utc() - timedelta(days=91)
        db.get(Notification, fresh).updated_at = ns.now_utc() - timedelta(days=10)
        db.commit()
        assert scheduler.purge(db)["notifications"] == 1
        assert db.get(Notification, old) is None and db.get(Notification, fresh) and db.get(Notification, pending)


def test_every_notification_type_has_all_three_languages_and_no_placeholder_is_left_over(client, world, freeze):
    from app.services import notification_text as text
    params = {"medicine": "M", "dose": "1", "days": 2, "date": "10 Nov", "doctor": "D", "when": "10 Nov", "patient": "P", "test": "T", "number": "B1", "text": "t", "count": 2, "low": 1, "expiring": 1, "what": "w"}
    for type_ in text.TYPES:
        for lang in text.LANGUAGES:
            title, body = text.render(type_, lang, params)
            assert title and body and "{" not in title + body, (type_, lang)
            out_title, out_body = text.outside(type_, lang, {"when_short": "today 5:00 PM"})
            assert out_title and out_body and "{" not in out_title + out_body
            assert not any(w in out_body.lower() for w in ("m ", "p ", "dr.", "result")) or type_ == "TEST"


def test_the_inactive_or_unknown_type_is_refused_clearly(client, world, freeze):
    with SessionLocal() as db:
        with pytest.raises(ValueError):
            ns.notify(db, patient_user_id(world), "NOT_A_TYPE")
        with pytest.raises(ValueError):
            ns.notify(db, patient_user_id(world), "TEST", priority="SHOUTING")
        assert ns.notify(db, 99999, "TEST") is None


@pytest.mark.parametrize("who", ["employee", "doctor", "pharmacy", "admin", "patient"])
def test_every_role_has_its_own_bell_and_settings(client, world, freeze, who):
    h = getattr(world, who)
    assert client.get("/api/notifications", headers=h).status_code == 200
    assert client.get("/api/notifications/preferences", headers=h).status_code == 200
    assert client.get("/api/notifications/devices", headers=h).status_code == 200

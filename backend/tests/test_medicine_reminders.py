"""Medicine reminders: from the doctor's frequency and duration to dose times, reminders, Taken / Snooze / Skip and the adherence record. The clock is frozen; nothing sleeps."""
import json

import pytest
from sqlalchemy import select

from app.database.connection import SessionLocal
from app.database.notification_models import DoseEvent, MedicineSchedule, Notification
from app.services import medicine_schedule_service as meds
from tests.notification_helpers import RX_BODY, clean_channels, freeze, notes, run_all, types  # noqa: F401


# ---------------------------------------------------------------- reading the doctor's words
@pytest.mark.parametrize("text,expected", [
    ("1-0-1", ["morning", "evening"]), ("0-0-1", ["evening"]), ("1-1-1", ["morning", "afternoon", "evening"]), ("1-0-0-1", ["morning", "bedtime"]),
    ("1-0-1 after food", ["morning", "evening"]), ("1-0-1 (after food)", ["morning", "evening"]), ("2-0-2", ["morning", "evening"]),
    ("Twice daily", ["morning", "evening"]), ("twice a day (BD)", ["morning", "evening"]), ("BD", ["morning", "evening"]),
    ("Once daily", ["morning"]), ("once daily at night", ["bedtime"]), ("at bedtime", ["bedtime"]), ("HS", ["bedtime"]), ("in the morning", ["morning"]),
    ("Thrice daily", ["morning", "afternoon", "evening"]), ("TDS", ["morning", "afternoon", "evening"]), ("three times a day", ["morning", "afternoon", "evening"]),
    ("four times a day", ["morning", "afternoon", "evening", "bedtime"]), ("QID", ["morning", "afternoon", "evening", "bedtime"]),
])
def test_frequencies_that_can_be_read_with_certainty(text, expected):
    assert meds.parse_frequency(text) == expected


@pytest.mark.parametrize("text", ["", "SOS", "as needed", "PRN", "when required", "alternate days", "every 8 hours", "weekly", "daily", "after food", "0-0-0", "1-0", "1-0-1-0-1",
                                  "morning and night", "1-0-1 SOS", "twice daily or thrice daily", "x" * 500, "٢-٠-١"])
def test_frequencies_that_cannot_be_read_safely_are_never_guessed(text):
    assert meds.parse_frequency(text) is None


@pytest.mark.parametrize("text,days", [("7 days", 7), ("30 days", 30), ("2 weeks", 14), ("1 month", 30), ("for 5 days", 5), ("10d", 10), ("365 days", 365)])
def test_durations_that_can_be_read(text, days):
    assert meds.parse_duration_days(text) == days


@pytest.mark.parametrize("text", ["", "till better", "ongoing", "0 days", "-3 days", "366 days", "a few days", "7", "1.5 days", "9" * 40 + " days"])
def test_durations_that_cannot_be_read_are_refused(text):
    assert meds.parse_duration_days(text) is None


# ---------------------------------------------------------------- from a prescription to reminders
def prescribe(client, world, items=None):
    body = {**RX_BODY, "patient_id": world.patient_id, **({"items": items} if items else {})}
    r = client.post("/api/prescriptions", headers=world.doctor, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def schedules(client, world):
    r = client.get("/api/medicine/schedules", headers=world.patient)
    assert r.status_code == 200, r.text
    return {s["medicine"]: s for s in r.json()}


def test_a_new_prescription_is_proposed_and_nothing_rings_until_the_patient_confirms(client, world, freeze):
    prescribe(client, world)
    got = schedules(client, world)
    assert got["Medicine A"]["status"] == "PROPOSED" and got["Medicine A"]["times"] == ["08:00", "20:00"]
    assert got["Medicine B"]["status"] == "PROPOSED" and got["Medicine B"]["times"] == ["08:00"]
    assert (got["Medicine A"]["start_date"], got["Medicine A"]["end_date"]) == ("2026-11-09", "2026-11-13")          # 5 days, from today
    with SessionLocal() as db:
        assert db.scalar(select(DoseEvent.id)) is None
    assert "PRESCRIPTION_NEW" in types(client, world.patient) and "MEDICINE_DUE" not in types(client, world.patient)
    assert "RX_TO_DISPENSE" in types(client, world.pharmacy)


def test_confirming_creates_doses_ahead_and_never_one_in_the_past(client, world, freeze):
    prescribe(client, world)
    a = schedules(client, world)["Medicine A"]
    r = client.post(f"/api/medicine/schedules/{a['id']}/confirm", headers=world.patient, json={})
    assert r.status_code == 200 and r.json()["status"] == "ACTIVE"
    with SessionLocal() as db:
        doses = db.scalars(select(DoseEvent).order_by(DoseEvent.due_at)).all()
    # now is Monday 10:00: Monday's 08:00 is past and skipped; 20:00 today, then both times on Tuesday and Wednesday
    assert [d.due_at.isoformat() for d in doses] == ["2026-11-09T14:30:00", "2026-11-10T02:30:00", "2026-11-10T14:30:00", "2026-11-11T02:30:00", "2026-11-11T14:30:00"]
    assert types(client, world.patient).count("MEDICINE_DUE") == 0                                         # none is due yet: they appear at their time


def test_a_reminder_appears_at_its_time_and_not_before(client, world, freeze):
    prescribe(client, world, items=[{"medicine_name": "Medicine A", "dosage": "500 mg", "frequency": "1-0-1", "duration": "3 days", "quantity": 6}])
    client.post(f"/api/medicine/schedules/{schedules(client, world)['Medicine A']['id']}/confirm", headers=world.patient, json={})
    freeze("2026-11-09T19:59:00")
    assert "MEDICINE_DUE" not in types(client, world.patient)
    freeze("2026-11-09T20:00:00")
    due = [n for n in notes(client, world.patient) if n["type"] == "MEDICINE_DUE"]
    assert len(due) == 1 and "Medicine A" in due[0]["body"] and due[0]["link"] == "/patient/medicines"


def test_a_frequency_that_cannot_be_read_asks_the_patient_for_times(client, world, freeze):
    prescribe(client, world, items=[{"medicine_name": "Cough syrup", "dosage": "5 ml", "frequency": "SOS", "duration": "till better", "quantity": 1}])
    s = schedules(client, world)["Cough syrup"]
    assert s["status"] == "NEEDS_MANUAL" and s["needs_manual"] and s["times"] == [] and s["end_date"] is None
    url = f"/api/medicine/schedules/{s['id']}/confirm"
    assert client.post(url, headers=world.patient, json={}).status_code == 422                              # no times: not guessed
    assert client.post(url, headers=world.patient, json={"times": ["09:00"]}).status_code == 422             # no number of days: not guessed
    ok = client.post(url, headers=world.patient, json={"times": ["09:00", "21:00"], "days": 3})
    assert ok.status_code == 200 and ok.json()["status"] == "ACTIVE" and ok.json()["end_date"] == "2026-11-11"


def test_the_patient_can_change_the_times_and_bad_times_are_a_clean_422(client, world, freeze):
    prescribe(client, world)
    url = f"/api/medicine/schedules/{schedules(client, world)['Medicine A']['id']}/confirm"
    for bad in ({"times": ["25:00"]}, {"times": ["8:00"]}, {"times": []}, {"times": ["08:00"] * 2}, {"times": [f"0{i}:00" for i in range(7)]}, {"times": "08:00"}, {"days": 0}, {"days": 400}, {"extra": 1}):
        assert client.post(url, headers=world.patient, json=bad).status_code == 422, bad
    assert client.post(url, headers=world.patient, json={"times": ["07:30", "21:30"]}).json()["times"] == ["07:30", "21:30"]


# ---------------------------------------------------------------- Taken, Snooze, Skip and the adherence view
def active_dose(client, world, freeze_at):
    prescribe(client, world, items=[{"medicine_name": "Medicine A", "dosage": "500 mg", "frequency": "1-0-1", "duration": "3 days", "quantity": 6}])
    client.post(f"/api/medicine/schedules/{schedules(client, world)['Medicine A']['id']}/confirm", headers=world.patient, json={})
    freeze_at("2026-11-09T20:00:00")
    return client.get("/api/medicine/today", headers=world.patient).json()[0]


def test_taken_closes_the_reminder_and_counts_in_the_adherence(client, world, freeze):
    dose = active_dose(client, world, freeze)
    assert dose["status"] == "DUE"
    r = client.post(f"/api/medicine/doses/{dose['id']}/taken", headers=world.patient)
    assert r.status_code == 200 and r.json()["status"] == "TAKEN"
    assert [n for n in notes(client, world.patient) if n["type"] == "MEDICINE_DUE"][0]["status"] == "read"
    assert client.post(f"/api/medicine/doses/{dose['id']}/taken", headers=world.patient).status_code == 409        # already answered
    adh = client.get("/api/medicine/adherence", headers=world.patient).json()
    assert (adh["taken"], adh["skipped"], adh["missed"], adh["percent_taken"]) == (1, 0, 0, 100)


def test_snooze_sets_a_new_reminder_ten_minutes_later_and_stops_after_three(client, world, freeze):
    dose = active_dose(client, world, freeze)
    first = client.post(f"/api/medicine/doses/{dose['id']}/snooze", headers=world.patient)
    assert first.status_code == 200 and first.json()["snooze_count"] == 1 and first.json()["remind_at"] == "2026-11-09T14:40:00Z"
    freeze("2026-11-09T20:09:00")
    assert types(client, world.patient).count("MEDICINE_DUE") == 1                                          # the snoozed one is not here yet
    freeze("2026-11-09T20:10:00")
    assert len([n for n in notes(client, world.patient) if n["type"] == "MEDICINE_DUE" and n["status"] != "read"]) == 1
    client.post(f"/api/medicine/doses/{dose['id']}/snooze", headers=world.patient)
    client.post(f"/api/medicine/doses/{dose['id']}/snooze", headers=world.patient)
    fourth = client.post(f"/api/medicine/doses/{dose['id']}/snooze", headers=world.patient)
    assert fourth.status_code == 409 and "take it or skip it" in fourth.json()["detail"]


def test_skip_and_missed_are_recorded_and_the_summary_is_honest(client, world, freeze):
    dose = active_dose(client, world, freeze)
    assert client.post(f"/api/medicine/doses/{dose['id']}/skip", headers=world.patient).json()["status"] == "SKIPPED"
    freeze("2026-11-10T08:00:00")
    freeze("2026-11-10T11:30:00")                                      # 3 h 30 min after the morning dose, with no answer
    run_all()
    adh = client.get("/api/medicine/adherence", headers=world.patient).json()
    assert (adh["taken"], adh["skipped"], adh["missed"]) == (0, 1, 1) and adh["percent_taken"] == 0
    assert {d["date"] for d in adh["per_day"]} == {"2026-11-09", "2026-11-10"}


def test_doses_still_ahead_are_not_counted_as_missed_or_in_the_summary(client, world, freeze):
    active_dose(client, world, freeze)
    adh = client.get("/api/medicine/adherence", headers=world.patient).json()
    assert (adh["taken"], adh["skipped"], adh["missed"], adh["percent_taken"]) == (0, 0, 0, None)


# ---------------------------------------------------------------- stopping
def test_cancelling_the_prescription_stops_the_reminders_that_were_not_shown_yet(client, world, freeze):
    rx = prescribe(client, world)
    for s in schedules(client, world).values():
        client.post(f"/api/medicine/schedules/{s['id']}/confirm", headers=world.patient, json={})
    assert client.put(f"/api/prescriptions/{rx['id']}/cancel", headers=world.doctor).status_code == 200
    with SessionLocal() as db:
        assert {s.status for s in db.scalars(select(MedicineSchedule))} == {"STOPPED"}
        assert {d.status for d in db.scalars(select(DoseEvent))} == {"CANCELLED"}
        assert db.scalar(select(Notification.id).where(Notification.type == "MEDICINE_DUE")) is None
    freeze("2026-11-12T09:00:00")
    assert "MEDICINE_DUE" not in types(client, world.patient)
    assert "PRESCRIPTION_CHANGED" in types(client, world.patient)
    assert client.get("/api/medicine/schedules", headers=world.patient).json() == []


def test_the_course_ends_and_the_schedule_completes(client, world, freeze):
    active_dose(client, world, freeze)
    freeze("2026-11-12T09:00:00")                                      # the day after the 3-day course
    run_all()
    with SessionLocal() as db:
        assert db.scalar(select(MedicineSchedule.status)) == "COMPLETED"
        assert db.scalar(select(DoseEvent.id).where(DoseEvent.due_at > meds.ns.now_utc(), DoseEvent.status == "DUE")) is None


def test_a_refill_note_and_a_course_ending_note_come_once(client, world, freeze):
    prescribe(client, world, items=[{"medicine_name": "Medicine A", "dosage": "500 mg", "frequency": "1-0-1", "duration": "7 days", "quantity": 14}])
    client.post(f"/api/medicine/schedules/{schedules(client, world)['Medicine A']['id']}/confirm", headers=world.patient, json={})
    freeze("2026-11-12T10:00:00")                                      # 3 days left (the course ends on the 15th)
    run_all()
    run_all()                                                          # a second run changes nothing
    freeze("2026-11-14T10:00:00")                                      # the day before the last day
    run_all()
    run_all()
    got = types(client, world.patient)
    assert got.count("REFILL_DUE") == 1 and got.count("COURSE_ENDING") == 1


# ---------------------------------------------------------------- idempotence, time zones, midnight and leap day
def test_creating_the_doses_twice_creates_them_once(client, world, freeze):
    prescribe(client, world)
    client.post(f"/api/medicine/schedules/{schedules(client, world)['Medicine A']['id']}/confirm", headers=world.patient, json={})
    run_all()
    run_all()
    with SessionLocal() as db:
        dues = [d.due_at for d in db.scalars(select(DoseEvent))]
        assert len(dues) == len(set(dues)) == 5
        assert db.scalar(select(Notification.id).where(Notification.type == "MEDICINE_DUE").group_by(Notification.dedupe_key).having(Notification.id > 0).limit(1))
        keys = list(db.scalars(select(Notification.dedupe_key).where(Notification.type == "MEDICINE_DUE")))
        assert len(keys) == len(set(keys)) == 5


def test_times_are_stored_in_utc_and_follow_the_hospital_day_across_midnight_and_a_leap_day(client, world, freeze):
    freeze("2028-02-28T23:00:00")                                      # a Monday; 2028 is a leap year, so tomorrow is the 29th
    prescribe(client, world, items=[{"medicine_name": "Medicine A", "dosage": "500 mg", "frequency": "once daily", "duration": "3 days", "quantity": 3}])
    s = schedules(client, world)["Medicine A"]
    client.post(f"/api/medicine/schedules/{s['id']}/confirm", headers=world.patient, json={"times": ["23:30"]})
    with SessionLocal() as db:
        due = [d.due_at.isoformat() for d in db.scalars(select(DoseEvent).order_by(DoseEvent.due_at))]
    assert due == ["2028-02-28T18:00:00", "2028-02-29T18:00:00", "2028-03-01T18:00:00"]                     # 23:30 IST is 18:00 UTC
    assert len(client.get("/api/medicine/today", headers=world.patient).json()) == 1
    freeze("2028-02-29T00:10:00")                                      # just after midnight: a new hospital day, and the 28th's dose is no longer "today"
    today = client.get("/api/medicine/today", headers=world.patient).json()
    assert [d["due_at"] for d in today] == ["2028-02-29T18:00:00Z"]


def test_a_dose_time_that_is_already_past_is_never_scheduled(client, world, freeze):
    freeze("2026-11-09T23:50:00")
    prescribe(client, world, items=[{"medicine_name": "Medicine A", "dosage": "500 mg", "frequency": "once daily", "duration": "1 days", "quantity": 1}])
    s = schedules(client, world)["Medicine A"]
    client.post(f"/api/medicine/schedules/{s['id']}/confirm", headers=world.patient, json={"times": ["08:00"]})
    with SessionLocal() as db:
        assert db.scalar(select(DoseEvent.id)) is None


# ---------------------------------------------------------------- who may do what
def test_another_patient_cannot_see_confirm_or_answer_these(client, world, freeze):
    from tests.notification_helpers import another_patient
    dose = active_dose(client, world, freeze)
    sid = schedules(client, world)["Medicine A"]["id"]
    _, other = another_patient(client, world)
    assert client.get("/api/medicine/schedules", headers=other).json() == []
    assert client.get("/api/medicine/today", headers=other).json() == []
    assert client.post(f"/api/medicine/schedules/{sid}/confirm", headers=other, json={"times": ["06:00"]}).status_code == 404
    for action in ("taken", "skip", "snooze"):
        assert client.post(f"/api/medicine/doses/{dose['id']}/{action}", headers=other).status_code == 404
    assert client.get("/api/medicine/today", headers=world.patient).json()[0]["status"] == "DUE"


@pytest.mark.parametrize("who", ["doctor", "employee", "pharmacy", "admin"])
def test_staff_have_no_medicine_schedule(client, world, who):
    for path in ("/api/medicine/schedules", "/api/medicine/today", "/api/medicine/adherence"):
        assert client.get(path, headers=getattr(world, who)).status_code == 403
    assert client.post("/api/medicine/doses/1/taken", headers=getattr(world, who)).status_code == 403
    assert client.get("/api/medicine/schedules").status_code in (401, 403)


@pytest.mark.parametrize("bad", ["0", "-1", "abc", "1.5", "99999999999999999999"])
def test_a_bad_id_is_a_clean_422(client, world, bad):
    assert client.post(f"/api/medicine/doses/{bad}/taken", headers=world.patient).status_code == 422
    assert client.post(f"/api/medicine/schedules/{bad}/confirm", headers=world.patient, json={}).status_code == 422


def test_the_reminder_text_does_not_change_the_prescription(client, world, freeze):
    rx = prescribe(client, world)
    before = client.get(f"/api/prescriptions/{rx['id']}", headers=world.patient).json()
    client.post(f"/api/medicine/schedules/{schedules(client, world)['Medicine A']['id']}/confirm", headers=world.patient, json={"times": ["06:00", "18:00"]})
    after = client.get(f"/api/prescriptions/{rx['id']}", headers=world.patient).json()
    assert before == after
    assert json.loads(json.dumps(after))["status"] == "ACTIVE"

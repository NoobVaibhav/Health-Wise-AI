"""Shared helpers for the notification tests: a frozen hospital clock, a way to run the delivery loop once, and a patient who has opted in to push."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from app.database.connection import SessionLocal
from app.routers import notifications as notifications_router
from app.services import notification_channels as channels
from app.services import notification_scheduler as scheduler
from app.utils import clock
from tests.conftest import PASSWORD, login

IST = timezone(timedelta(hours=5, minutes=30))
MONDAY_MORNING = "2026-11-09T10:00:00"          # a Monday, 10:00 at the hospital = 04:30 UTC

WEB_DEVICE = {"platform": "web", "label": "Test browser", "token": json.dumps({"endpoint": "https://push.example.test/send/abcdef123456", "keys": {"p256dh": "BNcRdreALRFXTkOOUHK1EtK2wtaz5Ry4YfYCA", "auth": "tBHItJI5svbpez7KI4CCXg"}})}

RX_BODY = {"clinical_indication": "Follow-up of report values", "items": [
    {"medicine_name": "Medicine A", "dosage": "500 mg", "frequency": "Twice daily", "duration": "5 days", "quantity": 10, "instructions": "After food"},
    {"medicine_name": "Medicine B", "dosage": "10 mg", "frequency": "Once daily", "duration": "5 days", "quantity": 5}]}


@pytest.fixture(autouse=True)
def clean_channels():
    channels.SENT_LOG.clear()
    notifications_router._recent.clear()
    yield
    for name in ("push", "email", "sms", "whatsapp"):
        channels.set_adapter(name, None)
    notifications_router._recent.clear()


@pytest.fixture()
def freeze(monkeypatch):
    def at(ist_text: str):
        moment = datetime.fromisoformat(ist_text).replace(tzinfo=IST).astimezone(timezone.utc)
        monkeypatch.setattr(clock, "_utc_now", lambda: moment)
    at(MONDAY_MORNING)
    return at


def run_due() -> dict:
    with SessionLocal() as db:
        return scheduler.process_due(db)


def run_all() -> dict:
    with SessionLocal() as db:
        return scheduler.run_once(db)


def notes(client, who, **params) -> list[dict]:
    r = client.get("/api/notifications", headers=who, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def types(client, who, **params) -> list[str]:
    return [n["type"] for n in notes(client, who, **params)]


def opt_in(client, who, *channels_on: str, device: bool = True):
    """The user opts in to the given outside channels and, for push, registers a browser."""
    r = client.put("/api/notifications/preferences", headers=who, json={"channels": {c: True for c in channels_on}})
    assert r.status_code == 200, r.text
    if device and "push" in channels_on:
        d = client.post("/api/notifications/devices", headers=who, json=WEB_DEVICE)
        assert d.status_code == 201, d.text
        return d.json()["id"]


def another_patient(client, world, email="second@example.com", name="Second Patient"):
    r = client.post("/api/patients", headers=world.employee, json={"email": email, "full_name": name, "password": PASSWORD, "gender": "female", "date_of_birth": "1991-02-03",
                                                                    "phone": "9888877777", "assigned_doctor_id": world.doctor_id, "allow_duplicate": True})
    assert r.status_code == 201, r.text
    return r.json()["patient"]["id"], login(client, email)

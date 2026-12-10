"""Hostile and malformed input to the notification and medicine-reminder endpoints: never a 500, never data of another user, never script in what is stored."""
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.notification_helpers import WEB_DEVICE, clean_channels, notes, opt_in  # noqa: F401

NASTY = ["", " ", "a" * 10_000, "'; DROP TABLE notifications; --", "<script>alert(1)</script>", "\u0000", "😀" * 50, "../../etc/passwd", "%00", "{{7*7}}", "${jndi:ldap://x}", "٠١٢", "‮", "null", "true", "-1", "1e999", "NaN"]
DEEP = {"a": {"a": {"a": {"a": {"a": {"a": {"a": {"a": {"a": {"a": 1}}}}}}}}}}


@pytest.fixture()
def quiet():
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize("value", NASTY)
def test_query_strings_never_crash_the_list_or_the_unsubscribe_link(quiet, client, world, value):
    for params in ({"category": value}, {"unread": value}, {"limit": value}, {"offset": value}):
        r = quiet.get("/api/notifications", headers=world.patient, params=params)
        assert r.status_code < 500, (params, r.status_code)
    assert quiet.get("/api/notifications/unsubscribe", params={"token": value}).status_code in (404, 422, 400)


@pytest.mark.parametrize("value", NASTY + [None, 0, 1, [], {}, [[]], True, 1.5, DEEP])
def test_every_preference_field_survives_any_value(quiet, client, world, value):
    for field in ("categories", "channels", "quiet_start", "quiet_end", "language", "lead_times", "medicine_times", "show_details_on_lock_screen", "daily_cap"):
        r = quiet.put("/api/notifications/preferences", headers=world.patient, json={field: value})
        assert r.status_code < 500, (field, value if not isinstance(value, str) else value[:20], r.status_code)
    assert quiet.get("/api/notifications/preferences", headers=world.patient).status_code == 200          # nothing was left half-saved


@pytest.mark.parametrize("value", NASTY + [None, 0, [], {}, DEEP])
def test_device_registration_survives_any_value(quiet, client, world, value):
    for body in ({"platform": value, "token": WEB_DEVICE["token"]}, {"platform": "web", "token": value}, {"platform": "android", "token": value, "label": value}, value if isinstance(value, dict) else {"x": value}):
        assert quiet.post("/api/notifications/devices", headers=world.patient, json=body).status_code < 500


@pytest.mark.parametrize("value", NASTY + [None, 0, [], {}, DEEP])
def test_confirming_a_schedule_survives_any_value(quiet, client, world, value):
    for body in ({"times": value}, {"days": value}, {"times": [value], "days": value}):
        assert quiet.post("/api/medicine/schedules/1/confirm", headers=world.patient, json=body).status_code in (404, 422)


@pytest.mark.parametrize("path", ["/api/notifications/{}/read", "/api/notifications/{}/dismiss", "/api/medicine/doses/{}/taken", "/api/medicine/doses/{}/skip", "/api/medicine/doses/{}/snooze", "/api/notifications/devices/{}"])
@pytest.mark.parametrize("ident", ["0", "-1", "abc", "1.5", "99999999999999999999", "%00", "1;2", "١", "9" * 400])
def test_ids_in_the_url_are_a_clean_422_or_404(quiet, client, world, path, ident):
    method = quiet.delete if "devices" in path else quiet.post
    assert method(path.format(ident), headers=world.patient).status_code in (404, 405, 422)


def test_a_huge_or_malformed_body_is_refused_not_crashed(quiet, client, world):
    assert quiet.put("/api/notifications/preferences", headers=world.patient, content=b"{" * 5000).status_code in (400, 422)
    assert quiet.put("/api/notifications/preferences", headers=world.patient, content="x" * 3_000_000).status_code in (400, 413, 422)
    assert quiet.post("/api/notifications/devices", headers=world.patient, json={"platform": "web", "token": "y" * 5_000_000}).status_code in (400, 413, 422)
    assert quiet.put("/api/notifications/preferences", headers={**world.patient, "Content-Type": "text/plain"}, content=json.dumps({"language": "hi"})).status_code in (415, 422)


def test_a_device_label_cannot_carry_markup(client, world):
    r = client.post("/api/notifications/devices", headers=world.patient, json={**WEB_DEVICE, "label": "<img src=x onerror=alert(1)>My phone"})
    assert r.status_code == 201 and "<" not in r.json()["label"] and ">" not in r.json()["label"]


def test_a_token_in_a_header_or_query_of_another_user_gives_nothing(quiet, client, world):
    opt_in(client, world.patient, "push")
    assert quiet.get("/api/notifications/devices", headers={"Authorization": "Bearer not-a-token"}).status_code == 401
    assert quiet.get("/api/notifications/devices", params={"user_id": 1, "recipient_user_id": 1}, headers=world.doctor).json() == []
    assert quiet.get("/api/notifications", params={"recipient_user_id": 1}, headers=world.doctor).json() == []


def test_the_list_endpoint_is_bounded_even_when_asked_for_everything(client, world):
    r = client.get("/api/notifications", headers=world.patient, params={"limit": 100000, "offset": 0})
    assert r.status_code == 200 and len(r.json()) <= 100
    assert notes(client, world.patient, limit=1) == []

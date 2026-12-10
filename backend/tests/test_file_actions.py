"""The file endpoints behind "View the original report" and "Download the summary": content type and headers, who may and may not fetch, a missing file, and what the summary PDF holds
(it must show exactly what the report screen shows, and nothing the user may not see)."""
import io
import os
import pathlib
import re
from urllib.parse import unquote

import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app.core.config import from_backend_dir
from app.database.connection import SessionLocal
from app.database.models import HealthReport
from tests import sample_data as sd
from tests.conftest import PASSWORD, login, upload
from tests.notification_helpers import another_patient, clean_channels  # noqa: F401

SAMPLES = pathlib.Path(__file__).resolve().parent / "fixtures"      # a real-format laboratory report (several pages, tables, a logo), not generated text


def make_report(client, world, name="kamal_diagnostic_sample_report.pdf", review=True, content=None):
    content = content if content is not None else (SAMPLES / name).read_bytes()
    r = upload(client, world.employee, world.patient_id, name, content, world.doctor_id)
    assert r.status_code in (200, 201), r.text
    rid = r.json()["id"]
    if review:
        assert client.put(f"/api/doctor/reports/{rid}/review", headers=world.doctor, json={"decision": "APPROVED", "comment": "Seen and agreed."}).status_code == 200
    return rid, content


def pdf_text(data: bytes) -> str:
    return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)


# ---------------------------------------------------------------- the original file
def test_the_owner_gets_the_original_with_the_right_type_and_safe_headers(client, world):
    rid, content = make_report(client, world)
    r = client.get(f"/api/reports/{rid}/file", headers=world.patient)
    assert r.status_code == 200 and r.content == content
    assert r.headers["content-type"] == "application/pdf" and int(r.headers["content-length"]) == len(content)
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"
    assert r.headers["content-disposition"].startswith("attachment;") and "kamal_diagnostic_sample_report.pdf" in r.headers["content-disposition"]


@pytest.mark.parametrize("name,expected", [("scan.png", "image/png"), ("photo.JPG", "image/jpeg"), ("notes.txt", "text/plain; charset=utf-8"), ("data.csv", "text/csv; charset=utf-8"), ("x.bin", "application/octet-stream"), ("", "application/octet-stream")])
def test_the_content_type_follows_the_file_kind(name, expected):
    from app.utils.file_response import content_type_for
    assert content_type_for(name) == expected


def test_a_name_with_spaces_and_other_scripts_is_encoded_so_it_survives(client, world, tmp_path):
    rid, _ = make_report(client, world)
    with SessionLocal() as db:
        db.get(HealthReport, rid).filename = "Rahul Pâtil – रिपोर्ट 1.pdf"
        db.commit()
    disposition = client.get(f"/api/reports/{rid}/file", headers=world.patient).headers["content-disposition"]
    assert "filename*=utf-8''" in disposition.lower() or "filename*=UTF-8''" in disposition
    encoded = re.search(r"filename\*=[Uu][Tt][Ff]-8''([^;]+)", disposition).group(1)
    assert unquote(encoded) == "Rahul Pâtil – रिपोर्ट 1.pdf" and "\n" not in disposition and "\r" not in disposition


def test_nobody_else_can_fetch_it(client, world):
    rid, _ = make_report(client, world)
    _, other = another_patient(client, world)
    assert client.get(f"/api/reports/{rid}/file").status_code == 401
    assert client.get(f"/api/reports/{rid}/file", headers=other).status_code in (403, 404)                   # another patient: no data
    assert client.get(f"/api/reports/{rid}/file", headers=world.admin).status_code == 403
    assert client.get(f"/api/reports/{rid}/file", headers=world.pharmacy).status_code in (403, 404)
    assert client.get(f"/api/reports/{rid}/file", headers=world.other_doctor).status_code in (403, 404)
    assert client.get(f"/api/reports/{rid}/file", headers=world.doctor).status_code == 200
    assert client.get(f"/api/reports/{rid}/file", headers=world.employee).status_code == 200                # the employee who uploaded it


def test_the_patient_gets_the_file_only_after_the_doctor_has_reviewed_it(client, world):
    rid, _ = make_report(client, world, review=False)
    assert client.get(f"/api/reports/{rid}/file", headers=world.patient).status_code == 403
    client.put(f"/api/doctor/reports/{rid}/review", headers=world.doctor, json={"decision": "APPROVED", "comment": "ok"})
    assert client.get(f"/api/reports/{rid}/file", headers=world.patient).status_code == 200


def test_a_missing_file_is_a_clean_404_and_never_a_500(client, world):
    rid, _ = make_report(client, world)
    with SessionLocal() as db:
        path = from_backend_dir(db.get(HealthReport, rid).file_path)
    os.remove(path)
    r = client.get(f"/api/reports/{rid}/file", headers=world.patient)
    assert r.status_code == 404 and "no longer available" in r.json()["detail"] and "Traceback" not in r.text and path not in r.text


def test_a_large_file_is_sent_whole_and_a_corrupt_one_is_still_just_bytes(client, world):
    rid, _ = make_report(client, world)
    with SessionLocal() as db:
        path = from_backend_dir(db.get(HealthReport, rid).file_path)
    big = b"%PDF-1.4\n" + os.urandom(6_000_000)
    pathlib.Path(path).write_bytes(big)
    r = client.get(f"/api/reports/{rid}/file", headers=world.patient)
    assert r.status_code == 200 and len(r.content) == len(big) and r.headers["content-length"] == str(len(big))
    pathlib.Path(path).write_bytes(b"")
    assert client.get(f"/api/reports/{rid}/file", headers=world.patient).status_code == 200                # an empty file is served as is; the viewer reports it cannot be shown


def test_the_filename_and_length_are_readable_from_another_origin(client, world):
    rid, _ = make_report(client, world)
    r = client.get(f"/api/reports/{rid}/file", headers={**world.patient, "Origin": "http://localhost:5173"})
    exposed = r.headers.get("access-control-expose-headers", "").lower()
    assert all(h in exposed for h in ("content-disposition", "content-length", "x-total-count", "x-unread-count"))


# ---------------------------------------------------------------- the summary PDF
def parameters(client, world, rid):
    return client.get(f"/api/reports/{rid}", headers=world.patient).json()


def test_the_summary_is_a_real_a4_pdf_with_the_screens_data(client, world):
    rid, _ = make_report(client, world)
    r = client.get(f"/api/reports/{rid}/summary.pdf", headers=world.patient)
    assert r.status_code == 200 and r.content[:5] == b"%PDF-" and r.headers["content-type"] == "application/pdf"
    assert re.fullmatch(r'attachment; filename="HealthWise_Analysis_\d{4}-\d{2}-\d{2}\.pdf"', r.headers["content-disposition"])
    assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"
    reader = PdfReader(io.BytesIO(r.content))
    assert (round(float(reader.pages[0].mediabox.width)), round(float(reader.pages[0].mediabox.height))) == (595, 842)             # A4
    text = pdf_text(r.content)
    detail = parameters(client, world, rid)
    assert detail["patient_name"] in text and "HealthWise AI" in text and detail["patient_code"] in text
    assert "checked by the doctor" in text.lower() and "Seen and agreed." in text
    assert "not a diagnosis" in text.lower() and "check" in text.lower()
    flat = " ".join(text.split())
    for p in detail["parameters"]:
        assert (p["normalized_name"] or p["test_name"]) in flat, p["test_name"]
        if p["reference_text"]:
            assert p["reference_text"] in flat or p["reference_text"].replace(" ", "") in flat.replace(" ", ""), p["reference_text"]
    assert "all test results" in text.lower() and "Normal range" in text


def test_the_one_page_summary_is_shorter_and_leaves_out_the_full_table(client, world):
    rid, _ = make_report(client, world)
    short = client.get(f"/api/reports/{rid}/summary.pdf", headers=world.patient, params={"mode": "short"})
    full = client.get(f"/api/reports/{rid}/summary.pdf", headers=world.patient, params={"mode": "full"})
    assert short.status_code == full.status_code == 200
    assert 'HealthWise_Summary_' in short.headers["content-disposition"] and "HealthWise_Analysis_" in full.headers["content-disposition"]
    assert "all test results" not in pdf_text(short.content).lower() and "all test results" in pdf_text(full.content).lower()
    assert len(PdfReader(io.BytesIO(short.content)).pages) <= len(PdfReader(io.BytesIO(full.content)).pages)


def test_the_summary_follows_the_same_access_rules_as_the_screen(client, world):
    rid, _ = make_report(client, world, review=False)
    _, other = another_patient(client, world)
    assert client.get(f"/api/reports/{rid}/summary.pdf", headers=world.patient).status_code == 403          # not reviewed yet: the screen shows no analysis either
    client.put(f"/api/doctor/reports/{rid}/review", headers=world.doctor, json={"decision": "APPROVED", "comment": "ok"})
    assert client.get(f"/api/reports/{rid}/summary.pdf").status_code == 401
    assert client.get(f"/api/reports/{rid}/summary.pdf", headers=other).status_code in (403, 404)
    assert client.get(f"/api/reports/{rid}/summary.pdf", headers=world.admin).status_code == 403
    assert client.get(f"/api/reports/{rid}/summary.pdf", headers=world.employee).status_code == 403
    assert client.get(f"/api/reports/{rid}/summary.pdf", headers=world.pharmacy).status_code in (403, 404)
    assert client.get(f"/api/reports/{rid}/summary.pdf", headers=world.other_doctor).status_code in (403, 404)
    assert client.get(f"/api/reports/{rid}/summary.pdf", headers=world.doctor).status_code == 200
    assert client.get(f"/api/reports/{rid}/summary.pdf", headers=world.patient).status_code == 200


def test_a_bad_id_or_mode_is_a_clean_422_or_404(client, world):
    rid, _ = make_report(client, world)
    for bad in ("0", "-1", "abc", "1.5", "99999999999999999999"):
        assert client.get(f"/api/reports/{bad}/summary.pdf", headers=world.patient).status_code == 422
    assert client.get("/api/reports/9999/summary.pdf", headers=world.patient).status_code == 404
    for mode in ("big", "'; drop table", "%00", "short;full", "SHORTER"):
        assert client.get(f"/api/reports/{rid}/summary.pdf", headers=world.patient, params={"mode": mode}).status_code == 422, mode
    empty = client.get(f"/api/reports/{rid}/summary.pdf", headers=world.patient, params={"mode": ""})        # an empty filter means "not given" everywhere in the API: the default (full) summary
    assert empty.status_code == 200 and "HealthWise_Analysis_" in empty.headers["content-disposition"]


def test_the_summary_is_written_to_the_audit_log_and_not_to_disk(client, world, tmp_path, monkeypatch):
    rid, _ = make_report(client, world)
    before = {p for p in pathlib.Path(from_backend_dir("uploads")).rglob("*") if p.is_file()}
    assert client.get(f"/api/reports/{rid}/summary.pdf", headers=world.patient).status_code == 200
    after = {p for p in pathlib.Path(from_backend_dir("uploads")).rglob("*") if p.is_file()}
    assert before == after
    logs = client.get("/api/admin/audit-logs?action=REPORT_SUMMARY_DOWNLOADED", headers=world.admin).json()
    assert logs and logs[0]["entity_id"] == rid


def test_a_failure_while_making_the_pdf_is_a_clear_message_not_a_trace(client, world, monkeypatch):
    rid, _ = make_report(client, world)
    from app.routers import reports as router

    def boom(*a, **k):
        raise RuntimeError("secret internal detail")
    monkeypatch.setattr(router, "build_summary_pdf", boom)
    r = client.get(f"/api/reports/{rid}/summary.pdf", headers=world.patient)
    assert r.status_code == 500 and r.json() == {"detail": "The summary could not be made. Please try again."} and "secret" not in r.text


def test_text_in_another_script_or_markup_cannot_break_the_pdf(client, world):
    from app.services import report_pdf
    assert report_pdf.safe("A<b>&अक") == "A&lt;b&gt;&amp;??"                      # markup is escaped; a script the font lacks becomes ? and never an empty box
    assert report_pdf.num(1234.5) == "1,234.5" and report_pdf.num(7.0) == "7" and report_pdf.num("abc") == "abc" and report_pdf.num(True) == "True"


def test_a_scan_or_narrative_report_also_makes_a_pdf(client, world):
    rid, _ = make_report(client, world, name="ECG_report.txt", content=sd.lines_to_text(sd.ECG_LINES))      # a narrative report with no table of values, made in memory for this test only
    r = client.get(f"/api/reports/{rid}/summary.pdf", headers=world.patient)
    assert r.status_code == 200 and r.content[:5] == b"%PDF-" and "HealthWise AI" in pdf_text(r.content)

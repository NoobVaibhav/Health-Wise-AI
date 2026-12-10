"""Tests for curated FAQ retrieval and its boundaries with record-backed answers."""
import json
from pathlib import Path

from app.services import assistant_knowledge
from tests import sample_data as sd
from tests.conftest import upload

BANK = Path(__file__).parents[1] / "app" / "data" / "assistant_qa.jsonl"


def ask(client, patient, text, language="en"):
    response = client.post(
        "/api/patient-assistant/chat",
        headers=patient,
        json={"message": text, "language": language, "ai_consent": False},
    )
    assert response.status_code == 200, response.text
    return response.json()["reply"]


def test_training_index_excludes_exactly_the_held_out_questions():
    rows = [json.loads(line) for line in BANK.read_text(encoding="utf-8").splitlines()]
    heldout = {row["id"] for row in rows if row["split"] == "test"}
    assert len(rows) == 260
    assert len(heldout) == 52
    assert len(assistant_knowledge.indexed_ids()) == 208
    assert not heldout.intersection(assistant_knowledge.indexed_ids())


def test_ambiguous_feature_questions_do_not_receive_a_wrong_static_answer():
    rows = [json.loads(line) for line in BANK.read_text(encoding="utf-8").splitlines()]
    questions = {row["id"]: row for row in rows}
    for row_id in ("using_app-20", "patient_needs-05"):
        row = questions[row_id]
        match = assistant_knowledge.retrieve(row["question"], row["language"])
        assert match is None or match.answer == row["answer"]


def test_app_guidance_uses_grounded_faq_through_chat(client, world):
    reply = ask(client, world.patient, "Can patients upload their own lab reports?")
    assert "Patient report upload is not available" in reply["text"]
    assert reply["intent"] == "APP_GUIDANCE"


def test_fuzzy_paraphrase_routes_personal_result_to_database(client, world):
    text = sd.lines_to_text([
        "SYNTHETIC DEMO LABORATORY", "Patient Name: Rahul Patil", "Report Date: 12/09/2026", "",
        "BIOCHEMISTRY", "Test Name Result Unit Reference Range", "Vitamin D 18 ng/mL 30 - 100",
    ])
    uploaded = upload(client, world.employee, world.patient_id, "assistant-knowledge.txt", text)
    assert uploaded.status_code == 201, uploaded.text
    reviewed = client.put(
        f"/api/doctor/reports/{uploaded.json()['id']}/review",
        headers=world.doctor,
        json={"decision": "APPROVED", "comment": "Reviewed."},
    )
    assert reviewed.status_code == 200, reviewed.text

    reply = ask(client, world.patient, "Could you explain the vitamin D value in my report?")
    assert "18" in reply["text"]
    assert "30 - 100" in reply["text"]
    assert reply["intent"] == "TEST"
    assert reply["sources"]


def test_emergency_and_diagnosis_guards_precede_faq_retrieval(client, world):
    emergency = ask(client, world.patient, "What should I do about chest pain now?")
    assert emergency["safety"] == "EMERGENCY"
    assert "emergency" in emergency["text"].lower()

    diagnosis = ask(client, world.patient, "Can this app diagnose me?")
    assert diagnosis["safety"] == "DIAGNOSIS"
    assert "not a diagnostic tool" in diagnosis["text"].lower()


def test_hindi_and_marathi_priority_guidance_is_retrievable(client, world):
    hindi = ask(client, world.patient, "मैं ईमेल और पासवर्ड से लॉगिन कैसे करूँ?", language="hi")
    marathi = ask(client, world.patient, "मी ईमेल आणि पासवर्डने लॉगिन कसे करू?", language="mr")
    assert "लॉगिन स्क्रीन" in hindi["text"]
    assert "लॉगिन स्क्रीनवर" in marathi["text"]

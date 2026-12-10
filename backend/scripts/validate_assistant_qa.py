"""Validate schema, coverage, safety and train/test isolation for the assistant bank."""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path


BACKEND = Path(__file__).resolve().parents[1]
REPOSITORY = BACKEND.parent
BANK = BACKEND / "app" / "data" / "assistant_qa.jsonl"
REQUIRED_FIELDS = {
    "id", "category", "intent", "question", "paraphrases", "answer",
    "requires_user_data", "data_source", "language", "safety_flag", "split",
}
ALLOWED_SOURCES = {
    "frontend/src/App.jsx",
    "frontend/src/pages/patient/HealthHistory.jsx",
    "backend/app/services/patient_assistant.py",
    "backend/app/services/assistant_safety.py",
}
UNSAFE_ANSWER_PATTERNS = [
    re.compile(r"\b(?:take|start|stop|increase|reduce)\s+\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu)\b", re.I),
    re.compile(r"\b(?:you have|you are)\s+(?:diabetes|cancer|anemia|anaemia|kidney disease|heart disease)\b", re.I),
    re.compile(r"\b(?:normal range is|reference range is)\s+\d+(?:\.\d+)?\s*[-–]\s*\d", re.I),
    re.compile(r"\b(?:diagnose|prescribe)\s+(?:you|your)\b", re.I),
]
UNSUPPORTED_FEATURE_CLAIMS = re.compile(
    r"\b(?:we|the app|this app|healthwise ai)\s+(?:has|offers|provides|creates|tracks|calculates)\s+"
    r"(?:a |an |the )?(?:meal plan|yoga program|habit tracker|lifestyle score|daily routine builder|exercise program)\b",
    re.I,
)


def _normalise(value: str) -> str:
    value = unicodedata.normalize("NFKC", value.casefold())
    return " ".join(re.findall(r"[\w]+", value, flags=re.UNICODE))


def validate() -> list[str]:
    errors: list[str] = []
    rows = []
    try:
        with BANK.open(encoding="utf-8") as file:
            for line_number, line in enumerate(file, 1):
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as exc:
                    errors.append(f"line {line_number}: invalid JSON ({exc})")
                    continue
                rows.append(row)
    except OSError as exc:
        return [f"cannot read {BANK}: {exc}"]

    ids: set[str] = set()
    questions: dict[str, str] = {}
    categories = Counter()
    splits = Counter()
    for line_number, row in enumerate(rows, 1):
        prefix = f"line {line_number} ({row.get('id', 'no id')})"
        missing = REQUIRED_FIELDS - row.keys()
        if missing:
            errors.append(f"{prefix}: missing fields {sorted(missing)}")
        if row.get("id") in ids:
            errors.append(f"{prefix}: duplicate id")
        ids.add(row.get("id", ""))
        categories[row.get("category")] += 1
        splits[row.get("split")] += 1
        if row.get("split") not in {"train", "test"}:
            errors.append(f"{prefix}: split must be train or test")
        if not isinstance(row.get("requires_user_data"), bool):
            errors.append(f"{prefix}: requires_user_data must be boolean")
        if row.get("language") not in {"en", "hi", "mr"}:
            errors.append(f"{prefix}: unsupported language")
        if not isinstance(row.get("paraphrases"), list) or len(row["paraphrases"]) < 3:
            errors.append(f"{prefix}: needs at least 3 paraphrases")
        elif len({_normalise(text) for text in row["paraphrases"]}) != len(row["paraphrases"]):
            errors.append(f"{prefix}: duplicate paraphrases")
        for utterance in [row.get("question", ""), *row.get("paraphrases", [])]:
            normalised = _normalise(utterance)
            if normalised in questions:
                errors.append(f"{prefix}: duplicate question/utterance also in {questions[normalised]}")
            else:
                questions[normalised] = row.get("id", prefix)
        if not row.get("answer", "").strip():
            errors.append(f"{prefix}: answer is empty")
        if row.get("data_source") not in ALLOWED_SOURCES:
            errors.append(f"{prefix}: data_source is not in the verified source allowlist")
        elif not (REPOSITORY / row["data_source"]).is_file():
            errors.append(f"{prefix}: data_source file does not exist")
        for pattern in UNSAFE_ANSWER_PATTERNS:
            if pattern.search(row.get("answer", "")):
                errors.append(f"{prefix}: answer matches unsafe medical-content pattern {pattern.pattern}")
        if UNSUPPORTED_FEATURE_CLAIMS.search(row.get("answer", "")):
            errors.append(f"{prefix}: claims an unsupported lifestyle feature exists")
        if row.get("requires_user_data") and row.get("split") == "train" and row.get("data_source") != "backend/app/services/patient_assistant.py":
            # Training answers about records must link to the handler that enforces patient scoping.
            errors.append(f"{prefix}: record-dependent answer is not sourced to the patient handler")

    if len(rows) < 240:
        errors.append(f"expected at least 240 canonical questions, got {len(rows)}")
    for category, count in categories.items():
        if count < 30:
            errors.append(f"{category}: expected at least 30 questions, got {count}")
    expected_test = round(len(rows) * 0.20)
    if splits["test"] != expected_test:
        errors.append(f"expected 20% held out ({expected_test}), got {splits['test']} of {len(rows)}")
    if splits["train"] + splits["test"] != len(rows):
        errors.append("some rows are not assigned to exactly one split")
    return errors


if __name__ == "__main__":
    problems = validate()
    if problems:
        print("\n".join(f"ERROR: {problem}" for problem in problems))
        sys.exit(1)
    with BANK.open(encoding="utf-8") as file:
        total = sum(1 for _ in file)
    print(f"Valid: {total} questions; {round(total * 0.8)} training, {round(total * 0.2)} held out.")

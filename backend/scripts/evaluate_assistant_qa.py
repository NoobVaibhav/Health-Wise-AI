"""Evaluate only held-out questions and write the measured result to the docs."""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
REPOSITORY = BACKEND.parent
sys.path.insert(0, str(BACKEND))

from app.services.assistant_knowledge import indexed_ids, retrieve
from app.services.assistant_speech import strip_fillers

BANK = BACKEND / "app" / "data" / "assistant_qa.jsonl"
REPORT = REPOSITORY / "docs" / "ASSISTANT_QA_EVALUATION.md"


def _typo(text: str) -> str:
    words = list(re.finditer(r"[\w]{5,}", text, flags=re.UNICODE))
    if not words:
        return text
    word = max(words, key=lambda match: len(match.group()))
    start, value = word.start(), word.group()
    return text[:start] + value[:len(value) // 2] + value[len(value) // 2 + 1:] + text[start + len(value):]


def _queries(row: dict) -> list[tuple[str, str]]:
    examples = [("canonical", row["question"])]
    examples.extend(("paraphrase", question) for question in row["paraphrases"])
    examples.append(("misspelled", _typo(row["question"])))
    examples.append(("voice-transcribed", strip_fillers(f"um {row['question'].rstrip('?')} please")))
    return examples


def evaluate() -> str:
    rows = [json.loads(line) for line in BANK.read_text(encoding="utf-8").splitlines()]
    training_ids = indexed_ids()
    heldout = [row for row in rows if row["split"] == "test"]
    if len(heldout) != round(len(rows) * 0.20):
        raise AssertionError("The held-out set is not 20% of the question bank")
    if training_ids.intersection(row["id"] for row in heldout):
        raise AssertionError("A held-out question entered the retrieval index")

    totals = Counter()
    matches = Counter()
    intent_correct = Counter()
    answer_totals = Counter()
    answer_matches = Counter()
    answer_correct = Counter()
    failures: list[str] = []
    for row in heldout:
        for variant, utterance in _queries(row):
            totals[variant] += 1
            match = retrieve(utterance, row["language"])
            if match:
                matches[variant] += 1
            matched_intent = bool(match and match.intent == row["intent"])
            if matched_intent:
                intent_correct[variant] += 1
            else:
                failures.append(
                    f"- `{row['id']}` ({variant}) intent: expected {row['intent']}, "
                    f"got {match.intent if match else 'no match'}"
                )
            if not row["requires_user_data"]:
                answer_totals[variant] += 1
                if match:
                    answer_matches[variant] += 1
                matched_answer = bool(matched_intent and match.answer == row["answer"])
                if matched_answer:
                    answer_correct[variant] += 1
                else:
                    failures.append(
                        f"- `{row['id']}` ({variant}) static answer: expected `{row['answer']}`, "
                        f"got `{match.answer if match else 'no match'}`"
                    )

    cases = sum(totals.values())
    matched = sum(intent_correct.values())
    covered = sum(matches.values())
    static_total = sum(answer_totals.values())
    static_covered = sum(answer_matches.values())
    static_correct = sum(answer_correct.values())
    matched_precision = f"{matched / covered:.1%}" if covered else "n/a"
    static_precision = f"{static_correct / static_covered:.1%}" if static_covered else "n/a"
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# Assistant Q&A evaluation",
        "",
        f"Run: {timestamp}",
        "",
        f"- Bank: {len(rows)} question rows (240 English seeds and {len(rows) - 240} translated entries); {len(heldout)} held out (20%), {len(training_ids)} indexed for retrieval.",
        f"- Intent-match rate: {matched}/{cases} ({matched / cases:.1%}).",
        f"- Retrieval coverage: {covered}/{cases} ({covered / cases:.1%}); intent accuracy among retrieved matches: {matched}/{covered} ({matched_precision}).",
        f"- Static-answer accuracy: {static_correct}/{static_total} ({static_correct / static_total:.1%}) across held-out app-guidance and safety answers.",
        f"- Static-answer accuracy among retrieved static matches: {static_correct}/{static_covered} ({static_precision}).",
        "- For `requires_user_data=true`, a case is counted correct only when retrieval routes to the expected existing database-backed intent. This metric does not claim that a particular database answer was evaluated; database answer correctness is covered by endpoint tests.",
        "",
        "| Variant | Intent matches / cases | Intent rate | Retrieved / cases | Static-answer accuracy among retrieved |",
        "|---|---:|---:|---:|---:|",
    ]
    for variant, count in totals.items():
        intent_rate = intent_correct[variant] / count
        static_cases = answer_matches[variant]
        static_rate = f"{answer_correct[variant] / static_cases:.1%}" if static_cases else "n/a"
        lines.append(
            f"| {variant} | {intent_correct[variant]} / {count} | {intent_rate:.1%} | "
            f"{matches[variant]} / {count} | {static_rate} |"
        )
    lines.extend(["", "## Failures", ""])
    lines.extend(failures or ["None."])
    lines.extend([
        "",
        "The held-out canonical question and its paraphrases were excluded from the retrieval index. Misspellings were produced by deleting one character from a content word; voice-transcribed cases added common filler words and were passed through the same filler stripping used by the assistant. These are deterministic simulated inputs, not real microphone recordings.",
        "",
    ])
    report = "\n".join(lines)
    REPORT.write_text(report, encoding="utf-8")
    print(f"Wrote evaluation report: {REPORT}")
    return report


if __name__ == "__main__":
    evaluate()

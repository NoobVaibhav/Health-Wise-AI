"""Local lexical retrieval for curated, app-grounded assistant guidance.

Only the training split is indexed. Questions about patient records are routed
back to the existing database-backed handlers in patient_assistant.py.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path


_BANK_PATH = Path(__file__).resolve().parents[1] / "data" / "assistant_qa.jsonl"
_STOP_WORDS = {
    "a", "an", "and", "are", "app", "assistant", "can", "could", "do", "does", "doctor",
    "for", "healthwise", "how", "i", "in", "is", "it", "lab", "labs", "me", "medical",
    "of", "on", "or", "patient", "patients", "please", "record", "records", "result",
    "results", "should", "test", "tests", "the", "this", "to",
    "what", "when", "where", "which", "who", "why", "with", "would",
}
_DYNAMIC_INTENTS = {
    "TEST", "REPORT", "ABNORMAL", "COMPARE", "LAST_CHECKUP", "MEDICINES",
    "ALLERGY", "HISTORY", "INSTRUCTIONS", "APPOINTMENTS", "BILLS", "SCANS", "STAY",
}


@dataclass(frozen=True)
class KnowledgeMatch:
    id: str
    category: str
    intent: str
    answer: str
    requires_user_data: bool
    score: float


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text.casefold())
    return " ".join(re.findall(r"[\w]+", text, flags=re.UNICODE))


def _tokens(text: str) -> set[str]:
    return {word for word in _normalise(text).split() if word not in _STOP_WORDS and len(word) > 1}


def _one_edit_away(left: str, right: str) -> bool:
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) > len(right):
        left, right = right, left
    short_index = long_index = edits = 0
    while short_index < len(left) and long_index < len(right):
        if left[short_index] == right[long_index]:
            short_index += 1
            long_index += 1
        else:
            edits += 1
            if edits > 1:
                return False
            if len(left) == len(right):
                short_index += 1
            long_index += 1
    return edits + (long_index < len(right)) <= 1


def _similarity(
    query_norm: str,
    query_tokens: set[str],
    candidate_norm: str,
    candidate_tokens: set[str],
) -> float:
    if not query_norm or not candidate_norm:
        return 0.0
    matched = query_tokens & candidate_tokens
    unmatched_query = query_tokens - matched
    unmatched_candidate = candidate_tokens - matched
    for token in sorted(unmatched_query, key=len, reverse=True):
        if len(token) < 5:
            continue
        close = next((other for other in unmatched_candidate if _one_edit_away(token, other)), None)
        if close:
            matched.add(token)
            unmatched_candidate.remove(close)
    if not query_tokens or not candidate_tokens:
        return 0.0
    dice = 2 * len(matched) / (len(query_tokens) + len(candidate_tokens))
    query_coverage = len(matched) / len(query_tokens)
    return dice * query_coverage


def _load_training_rows() -> list[dict]:
    try:
        with _BANK_PATH.open(encoding="utf-8") as bank:
            rows = [json.loads(line) for line in bank]
            return [row for row in rows if row.get("split") == "train"]
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Unable to load assistant Q&A bank at {_BANK_PATH}") from exc


_TRAINING_ROWS = _load_training_rows()
_INDEX = [
    (
        row,
        tuple((_normalise(alias), _tokens(alias)) for alias in (row["question"], *row["paraphrases"])),
    )
    for row in _TRAINING_ROWS
]
def retrieve(message: str, language: str) -> KnowledgeMatch | None:
    """Return a confident training-set match; never retrieve held-out rows."""
    query = _normalise(message)
    if len(query) < 3:
        return None
    query_tokens = _tokens(query)

    candidates = [entry for entry in _INDEX if entry[0]["language"] == language]
    if not candidates and language != "en":
        candidates = [entry for entry in _INDEX if entry[0]["language"] == "en"]
    ranked: list[tuple[float, dict]] = []
    for row, aliases in candidates:
        score = max(_similarity(query, query_tokens, alias, tokens) for alias, tokens in aliases)
        ranked.append((score, row))
    if not ranked:
        return None
    ranked.sort(key=lambda item: item[0], reverse=True)
    best_score, best_row = ranked[0]
    next_score = ranked[1][0] if len(ranked) > 1 else 0.0
    if best_score < 0.52 or (best_score - next_score < 0.035 and ranked[1][1]["intent"] != best_row["intent"]):
        return None
    return KnowledgeMatch(
        id=best_row["id"], category=best_row["category"], intent=best_row["intent"],
        answer=best_row["answer"], requires_user_data=best_row["requires_user_data"],
        score=best_score,
    )


def is_dynamic_intent(intent: str) -> bool:
    return intent in _DYNAMIC_INTENTS


def indexed_ids() -> frozenset[str]:
    """Expose the indexed IDs for tests and the evaluation script."""
    return frozenset(row["id"] for row in _TRAINING_ROWS)

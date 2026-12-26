"""Helpers that connect the answer bank to the store."""

from __future__ import annotations

import json

from .profile import Profile, answer_bank_defaults, answers_for


def load_bank(store) -> dict[str, str]:
    bank = answer_bank_defaults()
    saved = store.get_document("answer_bank", "")
    if saved:
        bank.update({k: str(v) for k, v in json.loads(saved).items() if k in bank})
    return bank


def answer_rows_for(store, profile: Profile) -> list[dict]:
    return answers_for(load_bank(store), profile)


def load_learned(store) -> dict[str, str]:
    """Answers you typed for specific form questions, keyed by the normalized question."""
    raw = store.get_document("learned_answers", "")
    data = json.loads(raw) if raw else {}
    return {k: v["answer"] for k, v in data.items() if str(v.get("answer", "")).strip()}


def learned_entries(store) -> list[dict]:
    raw = store.get_document("learned_answers", "")
    data = json.loads(raw) if raw else {}
    return [
        {"key": k, "label": v.get("label", k), "answer": v.get("answer", "")}
        for k, v in sorted(data.items())
    ]


def save_learned(store, answers: dict[str, str]) -> int:
    from .formfill import norm_label

    raw = store.get_document("learned_answers", "")
    data = json.loads(raw) if raw else {}
    count = 0
    for label, answer in answers.items():
        answer = str(answer).strip()[:2000]
        key = norm_label(label)
        if not key:
            continue
        if answer:
            data[key] = {"label": label.strip()[:300], "answer": answer}
            count += 1
        else:
            data.pop(key, None)
    store.set_document("learned_answers", json.dumps(data))
    return count

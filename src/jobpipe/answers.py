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

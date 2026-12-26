"""Submitting an approved application. Every submit is started by a click in the dashboard.

Two modes:
- manual (default): the dashboard never touches a job site. You submit on the company site and
  click "I submitted it myself", which only records the fact.
- playwright (optional): for Greenhouse and Lever apply pages, a headed browser fills the form
  from your profile and clicks submit. It stops before submitting if any required field is
  empty or unknown (fail closed). It is not tested against live sites here, and the selectors
  in FIELD_MAP must be checked on the first real run.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

CONFIRMATION_PHRASES = (
    "thank you for applying",
    "thanks for applying",
    "application submitted",
    "we have received your application",
    "application received",
)

# Selectors for the standard fields on each supported board. Verify against the live pages.
FIELD_MAP = {
    "greenhouse": {
        "first_name": ("#first_name", "name_first"),
        "last_name": ("#last_name", "name_last"),
        "email": ("#email", "email"),
        "phone": ("#phone", "phone"),
        "resume": ("input[type=file]", "resume_path"),
    },
    "lever": {
        "name": ("input[name=name]", "name"),
        "email": ("input[name=email]", "email"),
        "phone": ("input[name=phone]", "phone"),
        "resume": ("input[type=file][name=resume]", "resume_path"),
    },
}
SUBMIT_SELECTOR = {
    "greenhouse": "input[type=submit], button[type=submit]",
    "lever": "button[type=submit]",
}


@dataclass
class SubmitResult:
    ok: bool
    message: str
    screenshot: str | None = None


class Submitter(Protocol):
    name: str

    def submit(self, job: dict, draft: str, contact: dict) -> SubmitResult: ...


class ManualSubmitter:
    """Does not touch the web. Automated submit buttons are disabled in this mode."""

    name = "manual"

    def submit(self, job: dict, draft: str, contact: dict) -> SubmitResult:
        return SubmitResult(
            False, "Manual mode: submit on the company site, then click 'I submitted it myself'."
        )


def board_of(url: str) -> str | None:
    host = urlparse(url).netloc.lower()
    if host.endswith("greenhouse.io"):
        return "greenhouse"
    if host == "jobs.lever.co":
        return "lever"
    return None


def apply_url(url: str, board: str) -> str:
    if board == "lever" and not url.rstrip("/").endswith("/apply"):
        return url.rstrip("/") + "/apply"
    return url


def fields_for(
    board: str, contact: dict, name_parts: tuple[str, str]
) -> dict[str, tuple[str, str]]:
    """Map each known form field to (css selector, value). Empty values are kept so they are caught."""
    first, last = name_parts
    values = {
        "name_first": first,
        "name_last": last,
        "name": f"{first} {last}".strip(),
        "email": contact.get("email", ""),
        "phone": contact.get("phone", ""),
        "resume_path": contact.get("resume_path", ""),
    }
    plan = {}
    for field_name, (selector, key) in FIELD_MAP[board].items():
        plan[field_name] = (selector, values.get(key, ""))
    return plan


def find_missing_required(required_fields: list[dict]) -> list[str]:
    """Pure check used before submitting: each item has label, required, and value (empty or not)."""
    return [
        f["label"]
        for f in required_fields
        if f.get("required") and not str(f.get("value", "")).strip()
    ]


class PlaywrightSubmitter:
    name = "playwright"

    def __init__(self, screenshots: str | Path = "screenshots", timeout_ms: int = 30000) -> None:
        self.screenshots = Path(screenshots)
        self.timeout_ms = timeout_ms

    def submit(self, job: dict, draft: str, contact: dict) -> SubmitResult:
        board = board_of(job["url"])
        if board is None:
            return SubmitResult(
                False, "Automated submit only supports Greenhouse and Lever. Use manual mode here."
            )
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            return SubmitResult(
                False,
                "Playwright is not installed: pip install playwright && playwright install chromium",
            )

        first, _, last = str(contact.get("name", "")).partition(" ")
        plan = fields_for(board, contact, (first, last))
        self.screenshots.mkdir(parents=True, exist_ok=True)
        shot = self.screenshots / f"{job['id'].replace(':', '_')}.png"

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=False)
            page = browser.new_page()
            try:
                page.goto(apply_url(job["url"], board), timeout=self.timeout_ms)
                for field_name, (selector, value) in plan.items():
                    element = page.query_selector(selector)
                    if element is None or not value:
                        continue
                    if field_name == "resume":
                        element.set_input_files(value)
                    else:
                        element.fill(value)
                # Read back every required input: anything still empty means we cannot submit.
                required = []
                for element in page.query_selector_all(
                    "input[required], textarea[required], select[required]"
                ):
                    label = (
                        element.get_attribute("name")
                        or element.get_attribute("id")
                        or "unnamed field"
                    )
                    filled = element.evaluate(
                        "e => e.type === 'file' ? e.files.length : (e.value || '')"
                    )
                    required.append({"label": label, "required": True, "value": str(filled)})
                missing = find_missing_required(required)
                if missing:
                    page.screenshot(path=str(shot))
                    return SubmitResult(
                        False,
                        "Stopped before submitting. Required fields not filled: "
                        + ", ".join(missing),
                        str(shot),
                    )
                page.screenshot(path=str(shot))
                page.click(SUBMIT_SELECTOR[board])
                page.wait_for_load_state(timeout=self.timeout_ms)
                text = page.inner_text("body").lower()
                if any(phrase in text for phrase in CONFIRMATION_PHRASES):
                    return SubmitResult(
                        True, "Submitted: confirmation text found on the page.", str(shot)
                    )
                return SubmitResult(
                    False,
                    "Submit clicked but no confirmation text was found. Check the company site before doing anything else.",
                    str(shot),
                )
            finally:
                browser.close()

"""Submission runners. Each runner is started by a Submit click in the dashboard.

Every runner reports progress through a callback (queued -> opening -> filling -> uploading ->
submitting -> done) and returns a final result that the service stores:

- DemoRunner: only for DEMO jobs. Walks the same steps with simulated delays and sends nothing.
  Two demo postings are built to hit real blockers (a CAPTCHA page, an unknown required question)
  so the exception path is visible.
- BrowserRunner: Greenhouse and Lever only, when the browser route is turned on. Playwright fills
  the form from your profile and answer bank and clicks Submit. It stops with needs_attention if
  a login or CAPTCHA page appears, if a required question has no matching answer, or if no
  resume is uploaded. It never tries to get past a blocker. If Submit was clicked but no
  confirmation text appears, it reports needs_attention rather than retrying, so nothing is
  sent twice.
- Manual route: a posting with no automated route is prepared as needs_attention with the
  packet, rather than sent to a company site by hand.

The browser runner was written against the standard Greenhouse and Lever form layouts. It was
not run against live job sites from the build sandbox; the first real run should be watched.
"""

from __future__ import annotations

import re
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

CONFIRMATION_PHRASES = (
    "thank you for applying",
    "thanks for applying",
    "application submitted",
    "we have received your application",
    "application received",
)
BLOCKER_PHRASES = (
    "captcha",
    "verify you are human",
    "sign in to continue",
    "log in to apply",
    "sign in to apply",
)
PROGRESS = ("queued", "opening", "filling", "uploading", "submitting", "done")
Progress = Callable[[str], None]
StopCheck = Callable[[], bool]


@dataclass
class RunResult:
    state: str  # confirmed | submitted | needs_attention | failed
    reason: str = ""
    confirmation: str = ""
    final_url: str = ""
    screenshot: str = ""


def board_of(url: str) -> str | None:
    host = urlparse(url).netloc.lower()
    if host.endswith("greenhouse.io"):
        return "greenhouse"
    if host == "jobs.lever.co":
        return "lever"
    return None


def route_for(job: dict, browser_route: bool) -> str:
    if job.get("demo"):
        return "demo"
    if browser_route and board_of(job.get("url", "")):
        return "browser"
    return "manual"


def manual_packet(job: dict, answers: list[dict], cover: str, tailored: str) -> dict:
    return {
        "company": job.get("company"),
        "title": job.get("title"),
        "url": job.get("url"),
        "cover": cover,
        "answers": [{"question": a["question"], "answer": a["answer"]} for a in answers],
        "tailored_resume": bool(tailored),
    }


def _apply_url(url: str, board: str) -> str:
    return url.rstrip("/") + (
        "/apply" if board == "lever" and not url.rstrip("/").endswith("/apply") else ""
    )


def match_known_field(label: str, contact: dict, answers: dict[str, str]) -> str | None:
    """Map a form label to a value from the profile or answer bank. None means unknown."""
    text = label.lower()
    if "first" in text and "name" in text:
        return contact.get("first_name", "")
    if "last" in text and "name" in text:
        return contact.get("last_name", "")
    if text.strip() in ("name", "full name", "your name"):
        return contact.get("name", "")
    if "email" in text:
        return contact.get("email", "")
    if "phone" in text:
        return contact.get("phone", "")
    if "linkedin" in text:
        return answers.get("linkedin_url", "")
    if "github" in text:
        return answers.get("github_url", "")
    if "authorized" in text or "authorised" in text or "authorization" in text:
        return answers.get("work_authorization", "")
    if "sponsor" in text:
        return answers.get("sponsorship_required", "")
    return None


def _split_name(full: str) -> tuple[str, str]:
    first, _, last = full.strip().partition(" ")
    return first, last


class DemoRunner:
    """Simulated submission. Nothing leaves the machine."""

    name = "demo"
    step_delay = 0.6

    def __init__(self, delay: float | None = None) -> None:
        if delay is not None:
            self.step_delay = delay

    def run(
        self, job: dict, packet: dict, contact: dict, progress: Progress, should_stop: StopCheck
    ) -> RunResult:
        key = job["id"].split(":", 1)[-1]
        for step in ("opening", "filling", "uploading", "submitting"):
            if should_stop():
                return RunResult("failed", "Stopped by emergency stop before the final click.")
            progress(step)
            time.sleep(self.step_delay)
            if key == "sponsor-2" and step == "opening":
                return RunResult(
                    "needs_attention",
                    "DEMO: the page shows a CAPTCHA. Complete it on the company site, then retry.",
                    final_url=job["url"],
                )
            if key == "sponsor-4" and step == "filling":
                return RunResult(
                    "needs_attention",
                    "DEMO: unknown required question: 'Describe your Graph RAG evaluation experience "
                    "in 150 words.' Answer it in the answer bank or on the packet, then retry.",
                    final_url=job["url"],
                )
        progress("done")
        return RunResult(
            "confirmed",
            confirmation=f"DEMO-{secrets.token_hex(3).upper()} (simulated, nothing sent)",
            final_url=f"https://example.com/demo/confirmation/{key}",
        )


class BrowserRunner:
    """Greenhouse and Lever only. Playwright fills the form and clicks Submit when you asked."""

    name = "browser"

    def __init__(
        self,
        screenshots: str | Path = "screenshots",
        headless: bool = True,
        timeout_ms: int = 30000,
    ) -> None:
        self.screenshots = Path(screenshots)
        self.headless = headless
        self.timeout_ms = timeout_ms

    def run(
        self,
        job: dict,
        packet: dict,
        contact: dict,
        progress: Progress,
        should_stop: StopCheck,
        resume_path: str = "",
    ) -> RunResult:
        board = board_of(job.get("url", ""))
        if board is None:
            return RunResult("needs_attention", "No automated route for this platform.")
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            return RunResult(
                "failed",
                "Playwright is not installed here: pip install playwright && "
                "playwright install chromium. Retry after installing it.",
            )
        self.screenshots.mkdir(parents=True, exist_ok=True)
        shot = str(self.screenshots / f"{job['id'].replace(':', '_').replace('/', '_')}.png")
        answers = {a["key"]: a["answer"] for a in packet.get("answer_rows", [])}
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=self.headless)
            page = browser.new_page()
            try:
                progress("opening")
                page.goto(_apply_url(job["url"], board), timeout=self.timeout_ms)
                body = page.inner_text("body").lower()
                if any(p in body for p in BLOCKER_PHRASES):
                    page.screenshot(path=shot, full_page=True)
                    return RunResult(
                        "needs_attention",
                        "The page asks for a login or a CAPTCHA. Complete it on the company "
                        "site, then retry from here.",
                        final_url=page.url,
                        screenshot=shot,
                    )
                progress("filling")
                unknown = []
                fills: list[tuple[str, str]] = []
                for el in page.query_selector_all(
                    "input[required], textarea[required], select[required]"
                ):
                    el_type = (el.get_attribute("type") or "").lower()
                    if el_type == "file":
                        continue
                    label = _label_for(page, el)
                    value = match_known_field(label, _contact_fields(contact), answers)
                    if value is None or not str(value).strip():
                        unknown.append(label or "unlabelled required field")
                    else:
                        fills.append(
                            (
                                el.evaluate(
                                    "e => e.id ? '#' + e.id : e.name ? '[name=\"' + e.name + '\"]' : ''"
                                ),
                                value,
                            )
                        )
                if unknown:
                    page.screenshot(path=shot, full_page=True)
                    return RunResult(
                        "needs_attention",
                        "Unknown required question(s): "
                        + "; ".join(unknown[:5])
                        + ". Answer them in the packet, then retry.",
                        final_url=page.url,
                        screenshot=shot,
                    )
                progress("uploading")
                if not resume_path:
                    return RunResult(
                        "needs_attention",
                        "No resume file is uploaded. Add one in Resume & Profile.",
                    )
                upload = page.query_selector("input[type=file]")
                if upload is None:
                    return RunResult(
                        "needs_attention",
                        "The form has no resume upload field.",
                        final_url=page.url,
                    )
                upload.set_input_files(resume_path)
                for selector, value in fills:
                    if selector:
                        el = page.query_selector(selector)
                        if el is not None:
                            el.fill(str(value))
                if should_stop():
                    return RunResult("failed", "Stopped by emergency stop before the final click.")
                progress("submitting")
                page.click("button[type=submit], input[type=submit]", timeout=self.timeout_ms)
                page.wait_for_load_state("networkidle", timeout=self.timeout_ms)
                after = page.inner_text("body")
                low = after.lower()
                page.screenshot(path=shot, full_page=True)
                for phrase in CONFIRMATION_PHRASES:
                    if phrase in low:
                        idx = low.index(phrase)
                        return RunResult(
                            "confirmed",
                            confirmation=" ".join(after[idx : idx + 120].split()),
                            final_url=page.url,
                            screenshot=shot,
                        )
                # Submit was clicked but no confirmation is visible. Do not retry automatically.
                return RunResult(
                    "needs_attention",
                    "Submit was clicked but no confirmation text appeared. Check the company "
                    "site before retrying, so the application is not sent twice.",
                    final_url=page.url,
                    screenshot=shot,
                )
            finally:
                browser.close()


def _contact_fields(contact: dict) -> dict:
    first, last = _split_name(contact.get("name", ""))
    return {**contact, "first_name": first, "last_name": last}


def _label_for(page, el) -> str:
    el_id = el.get_attribute("id")
    if el_id:
        label = page.query_selector(f"label[for='{el_id}']")
        if label:
            return label.inner_text().strip().rstrip("*").strip()
    for attr in ("aria-label", "placeholder", "name"):
        value = el.get_attribute(attr)
        if value:
            return re.sub(r"[_\-]", " ", value).strip()
    return ""

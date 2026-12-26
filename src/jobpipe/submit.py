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
    "thanks for your application",
    "your application has been submitted",
    "application has been received",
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
    """Greenhouse (and a basic Lever path). Fills the form from the prepared answers and, unless
    dry_run is set, clicks Submit. It never tries to get past a CAPTCHA: when a challenge appears
    in the visible window it waits for you to solve it there, up to captcha_wait_s seconds."""

    name = "browser"

    def __init__(
        self,
        screenshots: str | Path = "screenshots",
        headless: bool = True,
        timeout_ms: int = 30000,
        captcha_wait_s: int = 300,
    ) -> None:
        self.screenshots = Path(screenshots)
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.captcha_wait_s = captcha_wait_s

    def run(
        self,
        job: dict,
        packet: dict,
        contact: dict,
        progress: Progress,
        should_stop: StopCheck,
        resume_path: str = "",
        dry_run: bool = False,
    ) -> RunResult:
        board = board_of(job.get("url", ""))
        if board is None:
            return RunResult("needs_attention", "No automated route for this platform.")
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            return RunResult(
                "failed",
                "The form filler is not installed. Use Install form filler in Automation, then retry.",
            )
        if not resume_path or not Path(resume_path).is_file():
            return RunResult(
                "needs_attention",
                "No resume file uploaded. Add it in Resume & Profile, then retry.",
            )
        self.screenshots.mkdir(parents=True, exist_ok=True)
        shot = str(self.screenshots / f"{job['id'].replace(':', '_').replace('/', '_')}.png")
        rows = packet.get("answer_rows", [])
        form = [r for r in rows if r.get("form")]
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=self.headless)
            page = browser.new_page()
            page.set_default_timeout(self.timeout_ms)
            try:
                return self._run_page(
                    page,
                    job,
                    board,
                    form,
                    contact,
                    progress,
                    should_stop,
                    resume_path,
                    dry_run,
                    shot,
                )
            except Exception as exc:  # noqa: BLE001 - report with a screenshot instead of crashing
                try:
                    page.screenshot(path=shot, full_page=True)
                except Exception:  # noqa: BLE001
                    shot = ""
                first_line = str(exc).splitlines()[0][:200] if str(exc) else type(exc).__name__
                return RunResult(
                    "needs_attention",
                    f"The form did not behave as expected: {first_line}",
                    final_url=page.url,
                    screenshot=shot,
                )
            finally:
                browser.close()

    def _run_page(
        self, page, job, board, form, contact, progress, should_stop, resume_path, dry_run, shot
    ) -> RunResult:
        progress("opening")
        page.goto(_apply_url(job["url"], board))
        page.wait_for_load_state("domcontentloaded")
        body = page.inner_text("body").lower()
        if any(p in body for p in BLOCKER_PHRASES) and not page.query_selector(
            "#first_name, input[name=name]"
        ):
            page.screenshot(path=shot, full_page=True)
            return RunResult(
                "needs_attention",
                "The page asks for a login before applying. Sign in there, then retry.",
                final_url=page.url,
                screenshot=shot,
            )
        progress("filling")
        problem = (
            _fill_greenhouse(page, form, contact)
            if board == "greenhouse"
            else _fill_lever(page, contact)
        )
        if problem and not dry_run:
            page.screenshot(path=shot, full_page=True)
            return RunResult("needs_attention", problem, final_url=page.url, screenshot=shot)
        progress("uploading")
        upload = page.query_selector(
            "input[type=file]#resume, input[type=file][name=resume], input[type=file]"
        )
        if upload is None:
            return RunResult(
                "needs_attention", "The form has no resume upload field.", final_url=page.url
            )
        upload.set_input_files(resume_path)
        file_name = Path(resume_path).name
        try:
            page.wait_for_function(
                "name => document.body.innerText.includes(name)", arg=file_name, timeout=15000
            )
        except Exception:  # noqa: BLE001
            page.screenshot(path=shot, full_page=True)
            return RunResult(
                "needs_attention",
                "The resume did not attach on this form. Attach it on the job page, then retry.",
                final_url=page.url,
                screenshot=shot,
            )
        if dry_run:
            page.screenshot(path=shot, full_page=True)
            note = "Test fill complete. Nothing was submitted."
            if problem:
                note += " Still needed before a real submit: " + problem
            return RunResult("test", note, final_url=page.url, screenshot=shot)
        if should_stop():
            return RunResult("failed", "Stopped by emergency stop before the final click.")
        progress("submitting")
        page.click("button[type=submit], input[type=submit]")
        return self._await_confirmation(page, shot, progress)

    def _await_confirmation(self, page, shot: str, progress: Progress) -> RunResult:
        waited, asked = 0.0, False
        while waited <= self.captcha_wait_s:
            page.wait_for_timeout(2000)
            waited += 2
            text = page.inner_text("body")
            low = text.lower()
            for phrase in CONFIRMATION_PHRASES:
                if phrase in low:
                    idx = low.index(phrase)
                    page.screenshot(path=shot, full_page=True)
                    return RunResult(
                        "confirmed",
                        confirmation=" ".join(text[idx : idx + 140].split()),
                        final_url=page.url,
                        screenshot=shot,
                    )
            if "/confirmation" in page.url:
                page.screenshot(path=shot, full_page=True)
                return RunResult(
                    "confirmed",
                    confirmation="Confirmation page reached",
                    final_url=page.url,
                    screenshot=shot,
                )
            if _captcha_challenge_visible(page):
                if self.headless:
                    page.screenshot(path=shot, full_page=True)
                    return RunResult(
                        "needs_attention",
                        "A CAPTCHA challenge appeared. Start JobPipe with start-live.bat (visible browser) "
                        "and retry, then solve it in the window that opens.",
                        final_url=page.url,
                        screenshot=shot,
                    )
                if not asked:
                    progress("waiting for you: solve the CAPTCHA in the browser window")
                    asked = True
                continue
            if waited >= 30 and not asked:
                break
        page.screenshot(path=shot, full_page=True)
        return RunResult(
            "needs_attention",
            "Submit was clicked but no confirmation appeared. Check the company site or your email "
            "before retrying, so the application is not sent twice.",
            final_url=page.url,
            screenshot=shot,
        )


def _captcha_challenge_visible(page) -> bool:
    for frame_sel in (
        'iframe[src*="recaptcha/api2/bframe"]',
        'iframe[src*="recaptcha/enterprise/bframe"]',
        'iframe[src*="hcaptcha.com"][title*="challenge" i]',
    ):
        for el in page.query_selector_all(frame_sel):
            try:
                box = el.bounding_box()
            except Exception:  # noqa: BLE001
                box = None
            if box and box["width"] > 50 and box["height"] > 50:
                return True
    return False


def _norm_text(text: str) -> str:
    return " ".join("".join(ch if ch.isalnum() else " " for ch in str(text).lower()).split())


def _choose_combobox(page, selector: str, value: str) -> bool:
    """Try twice: a dropdown sometimes ignores the first open while another one is closing."""
    for _ in range(2):
        if _choose_combobox_once(page, selector, value):
            return True
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
    return False


def _choose_combobox_once(page, selector: str, value: str) -> bool:
    """Open a dropdown by clicking its visible control and click the option whose text matches.
    Options come from that dropdown's own list (aria-controls). Typing is only a fallback to
    narrow long lists. Never presses Enter, which could submit the form."""
    box = page.locator(selector).first
    if box.count() == 0:
        return False
    control = box.locator("xpath=ancestor::div[contains(@class,'control')][1]")
    target_el = control if control.count() else box
    target_el.scroll_into_view_if_needed(timeout=5000)
    target_el.click(timeout=5000)
    page.wait_for_timeout(400)

    def pick() -> bool:
        list_id = box.get_attribute("aria-controls")
        if not list_id:
            return False
        options = page.locator(f'[id="{list_id}"] [role="option"]')
        texts = [_norm_text(t) for t in options.all_inner_texts()]
        want = _norm_text(value)
        for i, text in enumerate(texts):
            if text == want:
                options.nth(i).click(timeout=5000)
                return True
        for i, text in enumerate(texts):
            if text.startswith(want) or want.startswith(text) and text:
                options.nth(i).click(timeout=5000)
                return True
        return False

    if pick():
        page.wait_for_timeout(300)
        return True
    page.keyboard.type(str(value).split(",")[0][:20], delay=25)
    page.wait_for_timeout(600)
    if pick():
        page.wait_for_timeout(300)
        return True
    page.keyboard.press("Escape")
    return False


def _type_text(page, selector: str, value: str) -> bool:
    """Type like a person so the page's own state sees the value, then read it back."""
    field = page.locator(selector).first
    if field.count() == 0:
        return False
    field.scroll_into_view_if_needed(timeout=5000)
    field.click(timeout=5000)
    field.fill("")
    field.press_sequentially(str(value), delay=8)
    page.wait_for_timeout(150)
    return field.input_value().strip() == str(value).strip()


EMPTY_REQUIRED_JS = """() => [...document.querySelectorAll(
    'input[aria-required="true"], textarea[aria-required="true"], select[aria-required="true"], input[required], textarea[required]')]
  .filter(e => e.id && e.type !== 'file' && e.type !== 'search')
  .filter(e => {
    if (e.getAttribute('role') === 'combobox') {
      const box = e.closest('[class*="select__control"], [class*="-control"]');
      return !(box && box.querySelector('[class*="single-value"], [class*="singleValue"], [class*="multi-value"]'));
    }
    return !e.value;
  })
  .map(e => (document.querySelector(`label[for="${CSS.escape(e.id)}"]`)?.innerText) || e.getAttribute('aria-label') || e.id)"""


def _fill_greenhouse(page, form: list[dict], contact: dict) -> str:
    page.wait_for_selector("#first_name")
    first, last = _split_name(contact.get("name", ""))
    basics = {
        "first_name": first,
        "last_name": last,
        "email": contact.get("email", ""),
        "phone": contact.get("phone", ""),
    }
    planned = {r["key"].split(":", 1)[1]: r for r in form}
    missing: list[str] = []
    for field_id, value in basics.items():
        value = planned.get(field_id, {}).get("answer", value)
        try:
            if (
                value
                and page.query_selector(f"#{field_id}")
                and not _type_text(page, f"#{field_id}", value)
            ):
                missing.append(field_id.replace("_", " "))
        except Exception:  # noqa: BLE001
            missing.append(field_id.replace("_", " "))
    try:
        if (
            page.query_selector("#country")
            and page.get_attribute("#country", "aria-required") == "true"
        ):
            _choose_combobox(page, "#country", "United States")
    except Exception:  # noqa: BLE001
        pass
    for name, row in planned.items():
        if name in basics or name in ("resume", "cover_letter"):
            continue
        value = row["answer"]
        try:
            if name == "candidate-location" or row.get("type") == "location":
                ok = _choose_combobox(page, "#candidate-location", value)
            else:
                selector = f"#{name}" if page.query_selector(f"#{name}") else f'[name="{name}"]'
                el = page.query_selector(selector)
                if el is None:
                    ok = False
                elif (el.get_attribute("role") or "") == "combobox":
                    ok = _choose_combobox(page, selector, value)
                elif el.evaluate("e => e.tagName") == "SELECT":
                    el.select_option(label=str(value), timeout=5000)
                    ok = True
                else:
                    ok = _type_text(page, selector, value)
        except Exception:  # noqa: BLE001 - one stuck field is reported by name
            ok = False
        if not ok:
            missing.append(row["question"])
    empty = [
        str(x).replace("*", "").strip() for x in page.evaluate(EMPTY_REQUIRED_JS) if str(x).strip()
    ]
    problems = missing + [e for e in empty if e not in missing]
    if problems:
        return (
            "Could not fill required field(s): "
            + "; ".join(problems[:6])
            + ". Answer them on this card, then retry."
        )
    return ""


def _fill_lever(page, contact: dict) -> str:
    for selector, value in (
        ("input[name=name]", contact.get("name", "")),
        ("input[name=email]", contact.get("email", "")),
        ("input[name=phone]", contact.get("phone", "")),
    ):
        if page.query_selector(selector) and value:
            page.fill(selector, value)
    empty = page.evaluate("""() => [...document.querySelectorAll('[required]')]
        .filter(e => e.type !== 'file' && !e.value).map(e => e.name || e.id || 'unlabelled field')""")
    if empty:
        return (
            "Unknown required question(s): "
            + "; ".join(str(x) for x in empty[:6])
            + ". Answer them on the site, then retry."
        )
    return ""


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

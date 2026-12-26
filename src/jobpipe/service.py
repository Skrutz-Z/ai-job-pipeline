"""The automation service: scheduler, daily run, submission worker, pause and emergency stop.

Threads:
- scheduler: once a day at the configured time, if automation is on, not paused, and not stopped.
- worker: one submission at a time, so progress is clear and one blocker never stops the others.
- run requests (Run now, scheduled, demo) execute on their own thread, guarded so only one runs.

Every store access happens under one lock. Long browser steps run outside the lock.
"""

from __future__ import annotations

import json
import queue
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from .demo import seed_demo
from .formfill import fetch_greenhouse_questions
from .pipeline import run_pipeline
from .profile import Profile
from .sources import fetch_boards
from .store import (
    CONFIRMED,
    FAILED,
    NEEDS_ATTENTION,
    SUBMIT_STATES,
    SUBMITTED,
    SUBMITTING,
    Store,
)
from .submit import BrowserRunner, DemoRunner, RunResult, manual_packet

FetchFn = Callable[[dict], tuple[list, list]]
MAX_RUN_RETRIES = 2
MAX_SUBMIT_RETRIES = 2


class Automation:
    def __init__(
        self,
        store: Store,
        fetch: FetchFn = fetch_boards,
        resume_dir: str | Path = "resumes",
        screenshots: str | Path = "screenshots",
        demo_delay: float = 0.6,
        headless: bool = True,
        sleep: Callable[[float], None] = time.sleep,
        start_threads: bool = True,
        question_fetcher=fetch_greenhouse_questions,
    ) -> None:
        self.question_fetcher = question_fetcher
        self.store = store
        self.fetch = fetch
        self.resume_dir = Path(resume_dir)
        self.screenshots = Path(screenshots)
        self.demo_delay = demo_delay
        self.headless = headless
        self.sleep = sleep
        self.lock = threading.RLock()
        self.work: queue.Queue[str] = queue.Queue()
        self._running_pipeline = False
        self._busy_job: str | None = None
        self.pending: set[str] = set()  # queued by a click, not yet claimed by the worker
        self._stop_threads = threading.Event()
        if start_threads:
            threading.Thread(target=self._worker, daemon=True, name="submit-worker").start()
            threading.Thread(target=self._scheduler, daemon=True, name="scheduler").start()

    # switches ---------------------------------------------------------------------------

    @property
    def emergency(self) -> bool:
        return self.store.switch("emergency_stop")

    @property
    def paused(self) -> bool:
        return self.store.switch("paused")

    @property
    def enabled(self) -> bool:
        return self.store.switch("automation_on")

    def state_label(self) -> str:
        if self.emergency:
            return "stopped"
        if not self.enabled:
            return "off"
        if self.paused:
            return "paused"
        if self._running_pipeline or self._busy_job:
            return "running"
        last = self.store.last_run()
        if last is not None and last["status"] == "blocked":
            return "blocked"
        return "on"

    def set_enabled(self, on: bool) -> None:
        with self.lock:
            self.store.set_switch("automation_on", on)
            self.store.log_event(
                None, "automation-" + ("on" if on else "off"), "automation switched", actor="you"
            )

    def set_paused(self, paused: bool) -> None:
        with self.lock:
            self.store.set_switch("paused", paused)
            self.store.log_event(None, "paused" if paused else "resumed", "by you", actor="you")

    def set_emergency(self, stop: bool) -> None:
        with self.lock:
            self.store.set_switch("emergency_stop", stop)
            if stop:
                self.store.set_switch("paused", True)
            self.store.log_event(
                None,
                "EMERGENCY-STOP" if stop else "emergency-cleared",
                "emergency stop: all automation halted" if stop else "stop cleared",
                actor="you",
            )

    # daily run --------------------------------------------------------------------------

    def run_now(self, trigger: str = "manual") -> dict:
        with self.lock:
            if self._running_pipeline:
                return {"ok": False, "error": "A run is already in progress."}
            if self.emergency:
                return {"ok": False, "error": "Emergency stop is on. Clear it in Automation first."}
            if not any(self.store.rules()["boards"].values()):
                return {
                    "ok": False,
                    "error": "No company boards yet. Add them in Automation > Company boards, then Run now.",
                }
            self._running_pipeline = True
        threading.Thread(target=self._run_thread, args=(trigger,), daemon=True).start()
        return {"ok": True, "started": True}

    def _run_thread(self, trigger: str) -> None:
        try:
            self._do_run(trigger)
        finally:
            with self.lock:
                self._running_pipeline = False

    def _do_run(self, trigger: str) -> None:
        with self.lock:
            run_id = self.store.start_run(trigger)
            rules = self.store.rules()
            profile = self._profile()
            base_resume = self.store.get_document("base_resume", "")
            browser_route = self.store.switch("browser_route")
        boards = rules["boards"]
        if not any(boards.values()):
            with self.lock:
                self.store.finish_run(
                    run_id, "blocked", {}, "No company boards are configured in Automation."
                )
            return
        jobs, errors = [], []
        for attempt in range(MAX_RUN_RETRIES + 1):
            jobs, errors = self.fetch(boards)
            if jobs or not errors:
                break
            self.sleep(2**attempt)  # every board failed: back off and retry
        with self.lock:
            if self.emergency:
                self.store.finish_run(run_id, "stopped", {}, "Emergency stop was on.")
                return
            report = run_pipeline(
                self.store,
                profile,
                jobs,
                base_resume=base_resume,
                rules=rules,
                browser_route=browser_route,
                errors=errors,
                run_id=run_id,
                question_fetcher=self._unlocked_fetch if browser_route else None,
                has_resume_file=bool(self._resume_path()) and Path(self._resume_path()).is_file(),
            )
            status = "blocked" if (errors and not jobs) else ("partial" if errors else "ok")
            self.store.finish_run(run_id, status, report.to_dict(), "; ".join(errors)[:600])
            self.store.log_event(
                None, "run-finished", f"{trigger} run: {status}", actor="automation"
            )

    def _unlocked_fetch(self, slug: str, job_id: str) -> list[dict]:
        """Read one job's form without holding the lock, so the dashboard stays responsive."""
        self.lock.release()
        try:
            return self.question_fetcher(slug, job_id)
        finally:
            self.lock.acquire()

    # form filler --------------------------------------------------------------------------

    @staticmethod
    def filler_installed() -> bool:
        import importlib.util

        return importlib.util.find_spec("playwright") is not None

    def install_form_filler(self) -> dict:
        with self.lock:
            if self.store.get_setting("filler_status") == "installing":
                return {"ok": False, "error": "The install is already running."}
            self.store.set_setting("filler_status", "installing")
            self.store.set_setting("filler_log", "")
        threading.Thread(target=self._install_thread, daemon=True).start()
        return {"ok": True}

    def _install_thread(self) -> None:
        import subprocess
        import sys

        steps = [
            [sys.executable, "-m", "pip", "install", "--upgrade", "playwright"],
            [sys.executable, "-m", "playwright", "install", "chromium"],
        ]
        log = []
        status = "ok"
        for cmd in steps:
            try:
                done = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
                log.append((done.stdout or "")[-1500:] + (done.stderr or "")[-1500:])
                if done.returncode != 0:
                    status = "error"
                    break
            except Exception as exc:  # noqa: BLE001
                log.append(str(exc))
                status = "error"
                break
        with self.lock:
            self.store.set_setting("filler_status", status)
            self.store.set_setting("filler_log", "\n".join(log)[-3000:])
            self.store.log_event(None, "form-filler", f"install {status}", actor="automation")

    def test_fill(self, job_id: str) -> dict:
        """Fill one real form in a browser window and stop before Submit. Nothing is sent."""
        with self.lock:
            row = self.store.get_application(job_id)
            if row is None:
                return {"ok": False, "error": "Unknown application."}
            if row["route"] != "browser":
                return {
                    "ok": False,
                    "error": "Test fill needs the browser route (Greenhouse or Lever).",
                }
            contact = self._contact()
            packet = self._packet(row, contact)
            self.store.log_event(
                job_id, "test-fill-started", "filling the form without submitting", actor="you"
            )
        threading.Thread(
            target=self._test_thread, args=(dict(row), packet, contact), daemon=True
        ).start()
        return {"ok": True}

    def _test_thread(self, row: dict, packet: dict, contact: dict) -> None:
        runner = BrowserRunner(self.screenshots, headless=self.headless)
        try:
            result = runner.run(
                {"id": row["id"], "url": row["url"]},
                packet,
                contact,
                lambda s: None,
                lambda: False,
                resume_path=self._resume_path(),
                dry_run=True,
            )
        except Exception as exc:  # noqa: BLE001
            result = RunResult(FAILED, f"Browser error: {exc}"[:300])
        with self.lock:
            detail = result.reason or result.confirmation or result.state
            self.store.log_event(
                row["id"], "test-fill", f"{result.state}: {detail}", actor="automation"
            )
            if result.screenshot:
                self.store.update_application(row["id"], screenshot=result.screenshot)
            self.store.set_setting(f"test:{row['id']}", f"{result.state}|{detail}")

    def answer_questions(self, answers: dict[str, str]) -> dict:
        """Remember your answers, then re-check every application blocked on unknown questions."""
        from .answers import save_learned

        with self.lock:
            saved = save_learned(self.store, answers)
            self.store.log_event(
                None, "answers-learned", f"{saved} answer(s) saved for future forms", actor="you"
            )
            blocked = [
                r["id"]
                for r in self.store.by_status("needs_attention")
                if (r["blocker"] or "").startswith("Unknown required question")
            ]
        threading.Thread(target=self._replan, args=(blocked,), daemon=True).start()
        return {"ok": True, "saved": saved, "rechecking": len(blocked)}

    def _replan(self, job_ids: list[str]) -> None:
        from .pipeline import form_rows

        for job_id in job_ids:
            if not job_id.startswith("greenhouse:"):
                continue
            _, slug, native = job_id.split(":", 2)
            try:
                questions = self.question_fetcher(slug, native)
            except Exception as exc:  # noqa: BLE001
                with self.lock:
                    self.store.log_event(job_id, "re-plan-failed", str(exc)[:200])
                continue
            with self.lock:
                row = self.store.get_application(job_id)
                if row is None or row["status"] != "needs_attention":
                    continue
                rows, unknown = form_rows(
                    json.loads(row["answers"] or "[]"),
                    questions,
                    self._profile(),
                    self.store,
                    {"company": row["company"], "title": row["title"]},
                )
                blocker = ""
                if unknown:
                    blocker = (
                        "Unknown required question(s): "
                        + "; ".join(unknown[:6])
                        + ". Answer them on this card once; your answers are remembered for later applications."
                    )
                self.store.reprepare(job_id, rows, blocker)

    def demo_run(self) -> dict:
        with self.lock:
            if self._running_pipeline:
                return {"ok": False, "error": "A run is already in progress."}
            run_id = self.store.start_run("demo")
            rules = self.store.rules()
            report = seed_demo(self.store, rules=rules, run_id=run_id)
            self.store.finish_run(run_id, "ok", report, "")
            self.store.log_event(
                None, "demo-run", "demo discovery run loaded (fictional postings)", actor="you"
            )
        return {"ok": True, "report": report}

    def demo_clear(self) -> int:
        with self.lock:
            return self.store.delete_demo()

    def _scheduler(self) -> None:
        while not self._stop_threads.wait(30):
            try:
                self._maybe_schedule()
            except Exception as exc:  # noqa: BLE001 - never let the scheduler die
                with self.lock:
                    self.store.log_event(None, "scheduler-error", str(exc)[:300])

    def _maybe_schedule(self) -> None:
        with self.lock:
            if not self.enabled or self.paused or self.emergency or self._running_pipeline:
                return
            run_time = self.store.rules()["run_time"]
            now = datetime.now()
            today = now.date().isoformat()
            if now.strftime("%H:%M") < run_time or self.store.get_setting("scheduled_on") == today:
                return
            self.store.set_setting("scheduled_on", today)
        self.run_now("schedule")

    # submission -------------------------------------------------------------------------

    def submit(self, job_ids: list[str]) -> list[dict]:
        """Queue one or more prepared applications. Returns a per-job result, so one refusal
        never blocks the others."""
        results = []
        with self.lock:
            for job_id in job_ids:
                row = self.store.get_application(job_id)
                if self.emergency:
                    results.append(
                        {"job_id": job_id, "accepted": False, "reason": "Emergency stop is on."}
                    )
                elif self.paused:
                    results.append(
                        {
                            "job_id": job_id,
                            "accepted": False,
                            "reason": "Automation is paused. Resume it to submit.",
                        }
                    )
                elif row is None:
                    results.append({"job_id": job_id, "accepted": False, "reason": "Not prepared."})
                elif job_id in self.pending:
                    results.append(
                        {
                            "job_id": job_id,
                            "accepted": False,
                            "reason": "Already queued. Duplicate submit blocked.",
                        }
                    )
                elif row["status"] in (SUBMITTING, SUBMITTED, CONFIRMED):
                    results.append(
                        {
                            "job_id": job_id,
                            "accepted": False,
                            "reason": f"Already {row['status']}. Duplicate submit blocked.",
                        }
                    )
                elif row["status"] not in SUBMIT_STATES:
                    results.append(
                        {
                            "job_id": job_id,
                            "accepted": False,
                            "reason": f"Cannot submit a {row['status']} application.",
                        }
                    )
                else:
                    self.store.log_event(
                        job_id, "submit-requested", "you clicked Submit", actor="you"
                    )
                    self.pending.add(job_id)
                    self.work.put(job_id)
                    results.append(
                        {"job_id": job_id, "accepted": True, "reason": "Queued for submission."}
                    )
        return results

    def _worker(self) -> None:
        while not self._stop_threads.is_set():
            job_id = self.work.get()
            try:
                self._submit_one(job_id)
            except Exception as exc:  # noqa: BLE001 - one bad application must not stop the worker
                with self.lock:
                    self._busy_job = None
                    self.store.finish_submit(job_id, FAILED, f"Unexpected error: {exc}"[:400])
            finally:
                self.work.task_done()

    def _submit_one(self, job_id: str) -> None:
        with self.lock:
            self.pending.discard(job_id)
            if self.emergency or self.paused:
                self.store.log_event(
                    job_id,
                    "held",
                    "automation paused or stopped; left as prepared",
                    actor="automation",
                )
                return
            attempt = self.store.claim_for_submit(job_id)
            if attempt is None:
                return  # already submitting or submitted: duplicate click
            self._busy_job = job_id
            row = self.store.get_application(job_id)
            contact = self._contact()
            packet = self._packet(row, contact)

        result = self._execute(row, packet, contact)

        with self.lock:
            self._busy_job = None
            self.store.finish_submit(
                job_id,
                self._final_state(result),
                result.reason,
                result.confirmation,
                result.final_url,
                result.screenshot,
            )
            if result.state == CONFIRMED or result.state == SUBMITTED:
                self.store.log_event(
                    job_id,
                    "auto-submitted",
                    "submission completed on the company site",
                    actor="automation",
                )

    def _execute(self, row, packet: dict, contact: dict) -> RunResult:
        route = row["route"]
        if route == "manual":
            return RunResult(
                NEEDS_ATTENTION, "No automated route for this platform. Use the packet."
            )
        job = {
            "id": row["id"],
            "url": row["url"],
            "demo": bool(row["demo"]),
            "company": row["company"],
        }
        for attempt in range(MAX_SUBMIT_RETRIES + 1):

            def progress(step: str) -> None:
                with self.lock:
                    self.store.set_step(row["id"], step)

            try:
                if route == "demo":
                    runner = DemoRunner(self.demo_delay)
                    result = runner.run(job, packet, contact, progress, lambda: self.emergency)
                else:
                    runner = BrowserRunner(self.screenshots, headless=self.headless)
                    resume = self._resume_path()
                    result = runner.run(
                        job, packet, contact, progress, lambda: self.emergency, resume_path=resume
                    )
            except Exception as exc:  # noqa: BLE001
                result = RunResult(FAILED, f"Browser error: {exc}")
            transient = result.state == FAILED and "Timeout" in result.reason
            if not transient or attempt == MAX_SUBMIT_RETRIES:
                return result
            with self.lock:
                self.store.set_step(row["id"], "retrying")
            self.sleep(2**attempt)
        return result

    @staticmethod
    def _final_state(result: RunResult) -> str:
        if result.state in (CONFIRMED, SUBMITTED, NEEDS_ATTENTION, FAILED):
            return result.state
        return FAILED

    # helpers ----------------------------------------------------------------------------

    def _profile(self) -> Profile:
        raw = self.store.get_document("profile", "")
        return Profile.from_dict(json.loads(raw)) if raw else Profile()

    def _contact(self) -> dict:
        profile = self._profile()
        contact = dict(profile.contact)
        contact["name"] = profile.name
        contact["resume_path"] = self._resume_path()
        return contact

    def _resume_path(self) -> str:
        return self.store.get_setting("resume_path", "")

    def _packet(self, row, contact: dict) -> dict:
        answers = json.loads(row["answers"] or "[]")
        packet = manual_packet(dict(row), answers, row["cover"], row["tailored"])
        packet["answer_rows"] = answers
        return packet

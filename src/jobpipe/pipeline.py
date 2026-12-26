"""One discovery-and-preparation pass. Nothing here submits anything.

For each new posting:
1. Skip it if already seen, or if the same company + title + location exists (duplicate).
2. Apply hard rejects, excluded companies and keywords, and the title/location/age rules.
3. Score 0-100. Sponsorship must be Confirmed or Likely (Unknown is listed, never prepared).
4. Prepare the application: tailored resume, cover note, answers, and a route. A posting whose
   route is not automated, or whose answer bank is incomplete, is prepared as needs_attention
   with the exact blocker instead of being dropped.
5. Stop preparing once the daily cap (submitted today plus already prepared) is reached.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from .answers import answer_rows_for
from .profile import Profile, cover_letter, tailor_resume
from .scoring import assess
from .sources import Job
from .store import NEEDS_ATTENTION, PREPARED, Store, dedupe_key
from .submit import route_for

REQUIRED_ANSWERS = ("work_authorization", "sponsorship_required")


@dataclass
class RunReport:
    discovered: int = 0
    new: int = 0
    already_seen: int = 0
    duplicates: int = 0
    prepared: list[str] = field(default_factory=list)
    exceptions: list[str] = field(default_factory=list)
    unknown_sponsorship: int = 0
    rejected: int = 0
    below: int = 0
    held_by_cap: int = 0
    reject_reasons: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "discovered": self.discovered,
            "new": self.new,
            "already_seen": self.already_seen,
            "duplicates": self.duplicates,
            "prepared": len(self.prepared),
            "exceptions": len(self.exceptions),
            "unknown_sponsorship": self.unknown_sponsorship,
            "rejected": self.rejected,
            "below": self.below,
            "held_by_cap": self.held_by_cap,
            "reject_reasons": self.reject_reasons,
            "errors": self.errors,
        }


def _filters(job: Job, rules: dict) -> list[str]:
    company = job.company.lower()
    blob = f"{job.title}\n{job.description}".lower()
    reasons = []
    for name in rules.get("excluded_companies", []):
        if name and name.lower() in company:
            reasons.append(f"excluded company: {name}")
    for word in rules.get("excluded_keywords", []):
        if word and word.lower() in blob:
            reasons.append(f"excluded keyword: {word}")
    return reasons


def run_pipeline(
    store: Store,
    profile: Profile,
    jobs: list[Job],
    base_resume: str = "",
    rules: dict | None = None,
    browser_route: bool = False,
    today: date | None = None,
    errors: list[str] | None = None,
    run_id: int | None = None,
) -> RunReport:
    rules = rules or store.rules()
    report = RunReport(discovered=len(jobs), errors=list(errors or []))
    skills = profile.skill_set()
    allowed = set(rules["sponsorship_allowed"])
    in_flight = len(store.by_status("prepared", "submitting", "needs_attention"))
    open_slots = max(rules["daily_cap"] - store.count_submitted_today() - in_flight, 0)
    bank_ok = _bank_complete(answer_rows_for(store, profile))

    for job in jobs:
        if store.job_exists(job.id):
            report.already_seen += 1
            continue
        key = dedupe_key(job.company, job.title, job.location)
        original = store.find_duplicate(key)
        if original:
            store.add_job(job, _empty(), "duplicate", key, duplicate_of=original, run_id=run_id)
            report.duplicates += 1
            continue
        report.new += 1

        extra = _filters(job, rules)
        result = assess(job.title, job.description, job.location, job.posted, skills, today)
        rejects = extra + result.rejects
        if rejects:
            payload = result.to_dict()
            payload["rejects"] = rejects
            store.add_job(job, payload, "rejected", key, run_id=run_id)
            report.rejected += 1
            for reason in rejects:
                report.reject_reasons[reason] = report.reject_reasons.get(reason, 0) + 1
            continue

        if result.sponsorship == "Unknown":
            store.add_job(job, result.to_dict(), "check", key, run_id=run_id)
            report.unknown_sponsorship += 1
            continue
        if result.sponsorship not in allowed or result.total < rules["min_score"]:
            store.add_job(job, result.to_dict(), "below", key, run_id=run_id)
            report.below += 1
            continue

        if open_slots <= 0:
            store.add_job(job, result.to_dict(), "below", key, run_id=run_id)
            report.held_by_cap += 1
            continue

        store.add_job(job, result.to_dict(), "queue", key, run_id=run_id)
        cover = cover_letter(profile, job.title, job.company, result.matched_skills)
        tailored, diff = tailor_resume(base_resume, job.title, job.description)
        answers = answer_rows_for(store, profile)
        route = route_for({"url": job.url, "demo": job.demo}, browser_route)
        blocker = ""
        if not bank_ok:
            blocker = "Answer bank incomplete: " + ", ".join(
                a["question"] for a in answers if a["key"] in REQUIRED_ANSWERS and a["needs_you"]
            )
        elif not base_resume.strip() and not job.demo:
            blocker = "No base resume text: paste your resume in Resume & Profile"
        elif route == "manual":
            blocker = (
                "No automated route for this platform. Automated submission is supported for "
                "Greenhouse and Lever only (turn on the browser route in Automation)."
            )
        status = NEEDS_ATTENTION if blocker else PREPARED
        store.create_application(
            job.id,
            status,
            cover,
            tailored,
            diff,
            resume_variant=f"tailored-{key[:8]}" if tailored else "base",
            answers=answers,
            blocker=blocker,
            route=route,
        )
        if blocker:
            report.exceptions.append(job.id)
        else:
            report.prepared.append(job.id)
        open_slots -= 1
    store.set_setting("last_run_at", datetime.now().isoformat(timespec="seconds"))
    return report


def _bank_complete(rows: list[dict]) -> bool:
    return all(not r["needs_you"] for r in rows if r["key"] in REQUIRED_ANSWERS)


def _empty() -> dict:
    return {
        "total": 0,
        "breakdown": {},
        "notes": {"duplicate": "same company, title and location as an earlier posting"},
        "rejects": [],
        "sponsorship": "Unknown",
        "sponsorship_evidence": "",
        "matched_skills": [],
        "missing_skills": [],
    }

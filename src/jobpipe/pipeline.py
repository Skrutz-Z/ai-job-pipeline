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

from .answers import answer_rows_for, load_bank, load_learned
from .formfill import plan_answers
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
    question_fetcher=None,
    has_resume_file: bool = True,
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
            if store.get_application(job.id) is not None:
                report.already_seen += 1
                continue
            # Never applied to: assess it again, so changed rules apply on the next run.
            store.forget_job(job.id)
        key = dedupe_key(job.company, job.title, job.location)
        original = store.find_duplicate(key)
        if original:
            store.add_job(job, _empty(), "duplicate", key, duplicate_of=original, run_id=run_id)
            report.duplicates += 1
            continue
        report.new += 1

        extra = _filters(job, rules)
        result = assess(
            job.title,
            job.description,
            job.location,
            job.posted,
            skills,
            today,
            rules.get("target_roles"),
        )
        rejects = extra + result.rejects
        if rejects:
            payload = result.to_dict()
            payload["rejects"] = rejects
            store.add_job(job, payload, "rejected", key, run_id=run_id)
            report.rejected += 1
            for reason in rejects:
                report.reject_reasons[reason] = report.reject_reasons.get(reason, 0) + 1
            continue

        if result.sponsorship == "Unknown" and _is_known_sponsor(job.company, job.id, rules):
            # Employer-level evidence from your sponsor list, shown as such.
            result.sponsorship = "Likely"
            result.sponsorship_evidence = (
                f"{job.company} is on your list of employers with past H-1B filings. "
                "The posting itself does not mention sponsorship."
            )
            result.breakdown["sponsorship"] = 7
            result.notes["sponsorship"] = "Likely (employer H-1B history)"
            result.total = min(sum(result.breakdown.values()), 100)
        if result.sponsorship == "Unknown" and not rules.get("include_unknown_sponsorship"):
            store.add_job(job, result.to_dict(), "check", key, run_id=run_id)
            report.unknown_sponsorship += 1
            continue
        if result.sponsorship == "Unknown":
            allowed = allowed | {"Unknown"}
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
        elif route == "browser" and not has_resume_file:
            blocker = "No resume file uploaded: add it in Resume & Profile, then retry"
        elif route == "manual":
            blocker = (
                "No automated route for this platform. Automated submission is supported for "
                "Greenhouse and Lever only (turn on the browser route in Automation)."
            )
        if (
            not blocker
            and route == "browser"
            and question_fetcher
            and job.id.startswith("greenhouse:")
        ):
            _, slug, native = job.id.split(":", 2)
            try:
                questions = question_fetcher(slug, native)
                answers, unknown = form_rows(
                    answers, questions, profile, store, {"company": job.company, "title": job.title}
                )
                if unknown:
                    blocker = (
                        "Unknown required question(s): "
                        + "; ".join(unknown[:6])
                        + ". Answer them on this card once; your answers are remembered for later applications."
                    )
            except Exception as exc:  # noqa: BLE001 - a form we cannot read is an exception, not a crash
                blocker = f"Could not read this job's application form: {exc}"[:300]
        status = NEEDS_ATTENTION if blocker else PREPARED
        store.create_application(
            job.id,
            status,
            cover,
            tailored,
            diff,
            resume_variant=f"tailored-{key[:8]}"
            if tailored.strip()
            else "uploaded resume (not tailored)",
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


def form_rows(
    base_rows: list[dict], questions: list[dict], profile, store, context: dict | None = None
) -> tuple[list[dict], list[str]]:
    """Add the planned form answers, and the unanswered required questions, to the answer rows."""
    plan, unknown = plan_answers(questions, profile, load_bank(store), load_learned(store), context)
    rows = [r for r in base_rows if not r.get("form") and not r.get("unknown")]
    rows += [
        {
            "key": f"form:{p['name']}",
            "question": p["label"],
            "answer": p["value"],
            "needs_you": False,
            "form": True,
            "type": p["type"],
        }
        for p in plan
    ]
    by_label = {q["label"]: q for q in questions}
    rows += [
        {
            "key": f"unknown:{by_label[label]['name']}",
            "question": label,
            "answer": "",
            "needs_you": True,
            "unknown": True,
            "type": by_label[label]["type"],
            "options": by_label[label].get("options", []),
        }
        for label in unknown
        if label in by_label
    ]
    return rows, unknown


def _is_known_sponsor(company: str, job_id: str, rules: dict) -> bool:
    slug = job_id.split(":")[1] if job_id.count(":") >= 2 else ""
    names = {company.lower().strip(), slug.lower()}
    norm = lambda t: "".join(ch for ch in t.lower() if ch.isalnum())  # noqa: E731
    known = {norm(k) for k in rules.get("known_sponsors", []) if k.strip()}
    return any(norm(n) in known for n in names if n)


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

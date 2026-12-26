"""The daily run: fetch, score, de-duplicate, draft, and queue for your approval.

Nothing in this module submits an application. Approved drafts are listed with their apply URL.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .profile import Profile, draft_note
from .scoring import score_job
from .sources import Job
from .store import Store


@dataclass
class RunReport:
    fetched: int = 0
    new: int = 0
    queued: int = 0
    excluded: int = 0
    below_threshold: int = 0
    errors: list[str] = field(default_factory=list)


def run_daily(
    store: Store,
    profile: Profile,
    jobs: list[Job],
    min_score: float,
    max_queue: int,
    errors: list[str] | None = None,
) -> RunReport:
    report = RunReport(fetched=len(jobs), errors=list(errors or []))
    skills = profile.skill_set()
    candidates = []
    for job in jobs:
        if store.job_exists(job.id):
            continue
        report.new += 1
        result = score_job(job.title, job.description, job.location, skills)
        store.add_job(job, result.total, result.excluded, result.matched, result.missing_skills)
        if result.excluded:
            report.excluded += 1
        elif result.total < min_score:
            report.below_threshold += 1
        else:
            candidates.append((result.total, job))

    candidates.sort(key=lambda pair: -pair[0])
    for _, job in candidates[:max_queue]:
        draft = draft_note(profile, job.title, job.company, job.description)
        store.queue_application(job.id, draft)
        report.queued += 1
    store.conn.commit()
    return report

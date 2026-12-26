"""Score a posting from 0 to 100 with a visible breakdown.

Weights: skills 30, title 25, seniority 15, location 10, sponsorship 10, recency 10.
Hard rejects are kept separate from the score: a rejected posting is shown with its reasons,
never with a number that could make it look close to a match.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from .rules import (
    classify_sponsorship,
    hard_rejects,
    location_fit,
    recency_fit,
    seniority_fit,
    title_fit,
)

WEIGHTS = {
    "skills": 30,
    "title": 25,
    "seniority": 15,
    "location": 10,
    "sponsorship": 10,
    "recency": 10,
}
SPONSOR_POINTS = {"Confirmed": 10, "Likely": 7, "Unknown": 3, "No": 0}
LOCATION_POINTS = {"remote": 10, "local": 10, "unclear": 5, "reject": 0}
SKILL_VOCAB = [
    "python",
    "pytorch",
    "tensorflow",
    "langchain",
    "llamaindex",
    "rag",
    "graph rag",
    "neo4j",
    "vector database",
    "pinecone",
    "faiss",
    "embeddings",
    "fine-tuning",
    "evaluation",
    "agents",
    "agentic",
    "fastapi",
    "flask",
    "rest api",
    "azure",
    "aws",
    "gcp",
    "docker",
    "kubernetes",
    "sql",
    "nlp",
    "mlops",
    "spark",
    "prompt engineering",
]


@dataclass
class Assessment:
    total: int
    breakdown: dict[str, int]
    notes: dict[str, str]
    rejects: list[str]
    sponsorship: str
    sponsorship_evidence: str
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    recency_note: str = ""
    too_old: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def _has(text: str, term: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text, re.I) is not None


def skill_fit(
    description: str, title: str, profile_skills: set[str]
) -> tuple[int, list[str], list[str]]:
    blob = f"{title}\n{description}".lower()
    posted = [s for s in SKILL_VOCAB if _has(blob, s)]
    have = {s.lower() for s in profile_skills}
    matched = [s for s in posted if s in have]
    missing = [s for s in posted if s not in have]
    if not posted:
        return 15, matched, missing  # nothing specific to check: neutral
    return round(WEIGHTS["skills"] * len(matched) / len(posted)), matched, missing


def assess(
    title: str,
    description: str,
    location: str,
    posted: str,
    profile_skills: set[str],
    today=None,
    target_roles: list[str] | None = None,
) -> Assessment:
    rejects = hard_rejects(title, description, location, target_roles)
    sponsor = classify_sponsorship(description)
    skills, matched, missing = skill_fit(description, title, profile_skills)
    t_pts, t_note = title_fit(title, description, target_roles)
    s_pts, s_note = seniority_fit(title)
    loc = location_fit(location, description)
    r_pts, r_note, too_old = recency_fit(posted, today)
    if too_old:
        rejects.append("posting is older than 30 days")

    breakdown = {
        "skills": skills,
        "title": t_pts,
        "seniority": s_pts,
        "location": LOCATION_POINTS[loc.fit],
        "sponsorship": SPONSOR_POINTS[sponsor.level],
        "recency": r_pts,
    }
    notes = {
        "skills": f"{len(matched)} of {len(matched) + len(missing)} posted skills in your profile"
        if (matched or missing)
        else "no specific skills named",
        "title": t_note,
        "seniority": s_note,
        "location": loc.note,
        "sponsorship": f"{sponsor.level} sponsorship",
        "recency": r_note,
    }
    total = sum(breakdown.values()) if not rejects else 0
    return Assessment(
        total=min(total, 100),
        breakdown=breakdown,
        notes=notes,
        rejects=rejects,
        sponsorship=sponsor.level,
        sponsorship_evidence=sponsor.evidence,
        matched_skills=matched,
        missing_skills=missing,
        recency_note=r_note,
        too_old=too_old,
    )

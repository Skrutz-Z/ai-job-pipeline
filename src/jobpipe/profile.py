"""Your profile and the drafting of cover notes from it.

The draft only uses facts you put in profile.json. It never invents experience. Every draft
is shown to you before you apply, and nothing is sent by this tool.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .scoring import SKILL_VOCAB


@dataclass
class Project:
    name: str
    summary: str
    url: str = ""
    tags: list[str] = field(default_factory=list)


@dataclass
class Profile:
    name: str
    headline: str
    skills: list[str]
    projects: list[Project]
    locations: list[str]
    contact: dict = field(
        default_factory=dict
    )  # email, phone, resume_path, used only for form fills

    @classmethod
    def load(cls, path: str | Path) -> Profile:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(
            name=data["name"],
            headline=data["headline"],
            skills=[s.lower() for s in data.get("skills", [])],
            projects=[Project(**p) for p in data.get("projects", [])],
            locations=data.get("locations", []),
            contact=data.get("contact", {}),
        )

    def skill_set(self) -> set[str]:
        return set(self.skills)


def best_projects(profile: Profile, description: str, limit: int = 2) -> list[Project]:
    """Pick projects whose tags or name appear in the posting."""
    lowered = description.lower()
    scored = []
    for project in profile.projects:
        hits = sum(1 for tag in project.tags if tag.lower() in lowered)
        scored.append((hits, project))
    scored.sort(key=lambda pair: -pair[0])
    return [p for hits, p in scored[:limit] if hits > 0] or profile.projects[:1]


def draft_note(profile: Profile, title: str, company: str, description: str) -> str:
    projects = best_projects(profile, description)
    postings_skills = [s for s in SKILL_VOCAB if s in description.lower() and s in profile.skills]
    lines = [
        f"Dear {company} hiring team,",
        "",
        f"I am applying for the {title} role. I work as {profile.headline}.",
    ]
    if postings_skills:
        lines.append(
            "The posting's focus on "
            + ", ".join(postings_skills[:4])
            + " matches work I have done."
        )
    for project in projects:
        lines.append(
            f"- {project.name}: {project.summary}" + (f" ({project.url})" if project.url else "")
        )
    lines += [
        "",
        "Thank you for your time. I would welcome a conversation.",
        "",
        profile.name,
    ]
    return "\n".join(lines)

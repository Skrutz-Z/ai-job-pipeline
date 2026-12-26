"""Your profile, the answer bank, and tailoring.

Everything written for you comes from facts you entered. The generated cover note and resume
variant never add a skill, employer, date, metric or project that is not already in your data.
Questions the bank cannot answer are flagged for you instead of guessed.
"""

from __future__ import annotations

import difflib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .rules import WORK_AUTH_ANSWER

# Keys the answer bank always has. Empty values are flagged as "needs you".
ANSWER_QUESTIONS = [
    ("work_authorization", "Are you legally authorized to work in the US?", WORK_AUTH_ANSWER),
    ("sponsorship_required", "Will you now or in the future require sponsorship?", "Yes"),
    (
        "years_experience",
        "How many years of professional ML or AI engineering experience do you have?",
        "",
    ),
    ("salary_expectation", "What are your salary expectations?", ""),
    ("start_date", "When could you start?", ""),
    ("highest_degree", "What is your highest degree, and in what field?", ""),
    ("linkedin_url", "LinkedIn profile URL", ""),
    ("github_url", "GitHub profile URL", ""),
    ("relocation", "Are you willing to relocate?", ""),
    ("how_heard", "How did you hear about this job?", ""),
    ("professional_summary", "Professional summary (used to draft open-ended answers)", ""),
]
ANSWER_KEYS = {key for key, _, _ in ANSWER_QUESTIONS}


@dataclass
class Project:
    name: str
    summary: str
    url: str = ""
    tags: list[str] = field(default_factory=list)


@dataclass
class Profile:
    name: str = ""
    headline: str = ""
    skills: list[str] = field(default_factory=list)
    projects: list[Project] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)
    contact: dict = field(default_factory=dict)  # email, phone

    @classmethod
    def from_dict(cls, data: dict) -> Profile:
        return cls(
            name=str(data.get("name", "")).strip(),
            headline=str(data.get("headline", "")).strip(),
            skills=[str(s).strip() for s in data.get("skills", []) if str(s).strip()],
            projects=[
                Project(
                    name=str(p.get("name", "")),
                    summary=str(p.get("summary", "")),
                    url=str(p.get("url", "")),
                    tags=list(p.get("tags", [])),
                )
                for p in data.get("projects", [])
            ],
            locations=[str(x) for x in data.get("locations", [])],
            contact={k: str(v) for k, v in dict(data.get("contact", {})).items()},
        )

    @classmethod
    def load(cls, path: str | Path) -> Profile:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def to_dict(self) -> dict:
        return asdict(self)

    def skill_set(self) -> set[str]:
        return {s.lower() for s in self.skills}


def answer_bank_defaults() -> dict[str, str]:
    return {key: default for key, _, default in ANSWER_QUESTIONS}


def answers_for(bank: dict[str, str], profile: Profile) -> list[dict]:
    """Answers for a standard application. Anything empty is marked as needing you."""
    values = {
        "full_name": profile.name,
        "email": profile.contact.get("email", ""),
        "phone": profile.contact.get("phone", ""),
        "location": ", ".join(profile.locations[:1]),
    }
    rows = [
        {
            "key": "full_name",
            "question": "Full name",
            "answer": values["full_name"],
            "source": "profile",
        },
        {"key": "email", "question": "Email", "answer": values["email"], "source": "profile"},
        {"key": "phone", "question": "Phone", "answer": values["phone"], "source": "profile"},
        {
            "key": "location",
            "question": "Current location",
            "answer": values["location"],
            "source": "profile",
        },
    ]
    for key, question, _ in ANSWER_QUESTIONS:
        answer = bank.get(key, "")
        rows.append({"key": key, "question": question, "answer": answer, "source": "bank"})
    for row in rows:
        row["needs_you"] = not row["answer"].strip()
    return rows


def cover_letter(profile: Profile, title: str, company: str, matched: list[str]) -> str:
    """A short note built only from profile facts and the posting's title and company."""
    skills = ", ".join(matched[:5]) if matched else ", ".join(profile.skills[:4])
    project = profile.projects[0] if profile.projects else None
    lines = [
        f"Dear {company} hiring team,",
        "",
        f"I am applying for the {title} role. My background is {profile.headline or 'in AI engineering'}.",
    ]
    if skills:
        lines.append(f"The parts of the role I can speak to most directly are {skills}.")
    if project:
        lines.append(f"A project that shows this work is {project.name}: {project.summary}")
    lines += ["", "Thank you for your time. I would welcome a conversation.", "", profile.name]
    return "\n".join(line for line in lines if line is not None)


_BULLET = re.compile(r"^\s*[-*] ")


def tailor_resume(base: str, title: str, description: str) -> tuple[str, str]:
    """Reorder what is already in the base resume so posting keywords come first.

    Only the order changes: skills listed in the posting move to the front of the skills line,
    and bullets that mention posting keywords move to the top of their section. No word is added
    that was not in the base text. Returns (tailored_text, unified_diff).
    """
    blob = f"{title} {description}".lower()
    lines = base.splitlines()
    out: list[str] = []
    section: list[str] = []

    def flush() -> None:
        if not section:
            return
        bullets = [ln for ln in section if _BULLET.match(ln)]
        others = [ln for ln in section if not _BULLET.match(ln)]
        ranked = sorted(bullets, key=lambda ln: -sum(1 for w in _words(ln) if w in blob))
        out.extend(others[:1] + ranked + others[1:] if others else ranked)
        section.clear()

    for line in lines:
        if line.lower().startswith("skills:"):
            flush()
            items = [s.strip() for s in line.split(":", 1)[1].split(",") if s.strip()]
            hits = [s for s in items if s.lower() in blob]
            rest = [s for s in items if s not in hits]
            out.append("Skills: " + ", ".join(hits + rest))
        elif line.strip() == "":
            flush()
            out.append(line)
        else:
            section.append(line)
    flush()
    tailored = "\n".join(out) + ("\n" if base.endswith("\n") else "")
    diff = "\n".join(
        difflib.unified_diff(
            base.splitlines(), tailored.splitlines(), "base resume", "tailored resume", lineterm=""
        )
    )
    return tailored, diff


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+#.\-]{2,}", text.lower()))

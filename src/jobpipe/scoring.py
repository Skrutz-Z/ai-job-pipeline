"""Decide which postings match an AI engineering search, and what the gaps are.

Scoring is deliberately simple and explainable:
- Title terms count the most (for example "AI engineer", "RAG", "agentic").
- Description terms count less.
- Exclusion terms (intern, director, sales) remove a job.
- Gap analysis lists skills the posting asks for that are missing from your profile.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

TARGET_TERMS = {
    "ai engineer": 3,
    "ml engineer": 3,
    "machine learning engineer": 3,
    "applied scientist": 2,
    "llm": 2,
    "agentic": 3,
    "ai agent": 3,
    "agents": 2,
    "rag": 3,
    "retrieval": 2,
    "generative ai": 2,
    "genai": 2,
    "langchain": 2,
    "llamaindex": 2,
    "vector": 1,
    "embeddings": 1,
    "fine-tuning": 1,
    "prompt": 1,
    "machine learning": 2,
    "deep learning": 1,
    "pytorch": 1,
    "nlp": 1,
}
EXCLUDE_TERMS = [
    "intern",
    "internship",
    "director",
    "vp ",
    "sales",
    "recruiter",
    "marketing",
    "security clearance",
    "staff ",
    "principal",
]
# Skills to check in a posting against the profile's skills list.
SKILL_VOCAB = [
    "python",
    "pytorch",
    "tensorflow",
    "langchain",
    "llamaindex",
    "rag",
    "vector database",
    "pinecone",
    "faiss",
    "kubernetes",
    "docker",
    "aws",
    "gcp",
    "azure",
    "sql",
    "spark",
    "fastapi",
    "react",
    "evaluation",
    "fine-tuning",
    "agents",
    "mlops",
    "airflow",
]


@dataclass
class Score:
    total: float
    excluded: bool
    matched: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)


def _contains(text: str, term: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text) is not None


def score_job(title: str, description: str, location: str, profile_skills: set[str]) -> Score:
    t, d = title.lower(), description.lower()
    if any(_contains(t, term.strip()) for term in EXCLUDE_TERMS):
        return Score(total=0.0, excluded=True)

    total = 0.0
    matched = []
    for term, weight in TARGET_TERMS.items():
        in_title = _contains(t, term)
        in_desc = _contains(d, term)
        if in_title:
            total += weight * 2
        elif in_desc:
            total += weight * 0.5
        if in_title or in_desc:
            matched.append(term)

    posted_skills = [s for s in SKILL_VOCAB if _contains(d, s) or _contains(t, s)]
    missing = sorted(s for s in posted_skills if s not in profile_skills)
    if "remote" in location.lower():
        total += 1

    return Score(
        total=round(min(total, 30.0), 1),
        excluded=False,
        matched=matched,
        missing_skills=missing,
    )

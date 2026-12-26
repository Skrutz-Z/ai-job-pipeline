"""Where job postings come from.

Two public job-board APIs are supported. Both are designed for this kind of read-only
access, and both are listed per company board:

- Greenhouse: https://boards-api.greenhouse.io/v1/boards/<company>/jobs?content=true
- Lever:      https://api.lever.co/v0/postings/<company>?mode=json

A local JSON file in the same shape as the normalized job records is also accepted, so the
pipeline can be tested without network access.
"""

from __future__ import annotations

import html
import json
import re
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

USER_AGENT = "jobpipe/0.1 (personal job search pipeline; read-only)"
TIMEOUT = 30.0


@dataclass(frozen=True)
class Job:
    id: str
    company: str
    title: str
    location: str
    url: str
    description: str
    source: str

    def to_dict(self) -> dict:
        return asdict(self)


def _strip_html(text: str) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _get_json(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return json.load(response)


def parse_greenhouse(payload: dict, company: str) -> list[Job]:
    jobs = []
    for item in payload.get("jobs", []):
        jobs.append(
            Job(
                id=f"greenhouse:{company}:{item.get('id')}",
                company=company,
                title=str(item.get("title", "")).strip(),
                location=str((item.get("location") or {}).get("name", "")).strip(),
                url=str(item.get("absolute_url", "")),
                description=_strip_html(item.get("content", "")),
                source="greenhouse",
            )
        )
    return jobs


def parse_lever(payload: list, company: str) -> list[Job]:
    jobs = []
    for item in payload:
        categories = item.get("categories") or {}
        parts = [item.get("descriptionPlain") or _strip_html(item.get("description", ""))]
        for block in item.get("lists", []):
            parts.append(_strip_html(block.get("content", "")))
        jobs.append(
            Job(
                id=f"lever:{company}:{item.get('id')}",
                company=company,
                title=str(item.get("text", "")).strip(),
                location=str(categories.get("location", "")).strip(),
                url=str(item.get("hostedUrl", "")),
                description=" ".join(p for p in parts if p),
                source="lever",
            )
        )
    return jobs


def fetch_company_boards(greenhouse: list[str], lever: list[str]) -> tuple[list[Job], list[str]]:
    """Fetch every configured board. Returns (jobs, errors); one bad board never stops the run."""
    jobs: list[Job] = []
    errors: list[str] = []
    for slug in greenhouse:
        try:
            payload = _get_json(
                f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
            )
            jobs += parse_greenhouse(payload, slug)
        except (urllib.error.URLError, ValueError) as exc:
            errors.append(f"greenhouse/{slug}: {exc}")
    for slug in lever:
        try:
            payload = _get_json(f"https://api.lever.co/v0/postings/{slug}?mode=json")
            jobs += parse_lever(payload, slug)
        except (urllib.error.URLError, ValueError) as exc:
            errors.append(f"lever/{slug}: {exc}")
    return jobs, errors


def load_local_jobs(path: str | Path) -> list[Job]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Job(**item) for item in data]

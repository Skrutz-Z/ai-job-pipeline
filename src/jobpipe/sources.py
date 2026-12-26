"""Where job postings come from.

Public, read-only board APIs. Each company board is listed in Settings:

- Greenhouse:      https://boards-api.greenhouse.io/v1/boards/<slug>/jobs?content=true
- Lever:           https://api.lever.co/v0/postings/<slug>?mode=json
- Ashby:           https://api.ashbyhq.com/posting-api/job-board/<slug>
- Workable:        https://apply.workable.com/api/v1/widget/accounts/<slug>
- SmartRecruiters: https://api.smartrecruiters.com/v1/companies/<slug>/postings

Jobs can also be imported one at a time by URL (see import_from_url), and a local JSON file
in the normalized shape can be loaded for offline use. A board that fails is reported and the
rest of the run continues. Parsers are covered by fixture tests; they were not checked against
live endpoints from the build sandbox.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path

USER_AGENT = "jobpipe/0.2 (personal job search; read-only; respects robots and rate limits)"
TIMEOUT = 20.0


@dataclass(frozen=True)
class Job:
    id: str
    company: str
    title: str
    location: str
    url: str
    description: str
    source: str
    posted: str = ""  # ISO date (YYYY-MM-DD) when known
    demo: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def strip_html(text: str) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _iso_date(value) -> str:
    """Accept ISO strings or epoch milliseconds; return YYYY-MM-DD or ''."""
    if value in (None, ""):
        return ""
    if isinstance(value, (int, float)):
        return date.fromtimestamp(value / 1000).isoformat()
    text = str(value)[:10]
    try:
        return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
    except ValueError:
        return ""


def _job_id(source: str, company: str, native_id) -> str:
    return f"{source}:{company}:{native_id}"


def parse_greenhouse(payload: dict, company: str, display_name: str = "") -> list[Job]:
    # The Greenhouse-hosted page is used even when a company links its own careers site,
    # because that is the form the browser route knows how to fill.
    return [
        Job(
            id=_job_id("greenhouse", company, item.get("id")),
            company=display_name or company,
            title=str(item.get("title", "")).strip(),
            location=str((item.get("location") or {}).get("name", "")).strip(),
            url=f"https://job-boards.greenhouse.io/{company}/jobs/{item.get('id')}",
            description=strip_html(item.get("content", "")),
            source="greenhouse",
            posted=_iso_date(item.get("first_published") or item.get("updated_at")),
        )
        for item in payload.get("jobs", [])
    ]


def parse_lever(payload: list, company: str) -> list[Job]:
    jobs = []
    for item in payload:
        categories = item.get("categories") or {}
        parts = [item.get("descriptionPlain") or strip_html(item.get("description", ""))]
        parts += [strip_html(block.get("content", "")) for block in item.get("lists", [])]
        jobs.append(
            Job(
                id=_job_id("lever", company, item.get("id")),
                company=company,
                title=str(item.get("text", "")).strip(),
                location=str(categories.get("location", "")).strip(),
                url=str(item.get("hostedUrl", "")),
                description=" ".join(p for p in parts if p),
                source="lever",
                posted=_iso_date(item.get("createdAt")),
            )
        )
    return jobs


def parse_ashby(payload: dict, company: str) -> list[Job]:
    jobs = []
    for item in payload.get("jobs", []):
        if item.get("isListed") is False:
            continue
        jobs.append(
            Job(
                id=_job_id("ashby", company, item.get("id")),
                company=company,
                title=str(item.get("title", "")).strip(),
                location=str(item.get("location") or item.get("address") or "").strip(),
                url=str(item.get("jobUrl") or item.get("applyUrl") or ""),
                description=str(
                    item.get("descriptionPlain") or strip_html(item.get("descriptionHtml", ""))
                ),
                source="ashby",
                posted=_iso_date(item.get("publishedAt") or item.get("publishedDate")),
            )
        )
    return jobs


def parse_workable(payload: dict, company: str) -> list[Job]:
    jobs = []
    for item in payload.get("jobs", []):
        place = ", ".join(
            part for part in (item.get("city"), item.get("state"), item.get("country")) if part
        )
        if item.get("telecommuting"):
            place = f"Remote, {place}" if place else "Remote"
        jobs.append(
            Job(
                id=_job_id("workable", company, item.get("shortcode")),
                company=company,
                title=str(item.get("title", "")).strip(),
                location=place,
                url=str(item.get("url") or item.get("application_url") or ""),
                description=strip_html(item.get("description", "")),
                source="workable",
                posted=_iso_date(item.get("published_on")),
            )
        )
    return jobs


def parse_smartrecruiters(payload: dict, company: str) -> list[Job]:
    jobs = []
    for item in payload.get("content", []):
        loc = item.get("location") or {}
        place = ", ".join(p for p in (loc.get("city"), loc.get("region"), loc.get("country")) if p)
        if loc.get("remote"):
            place = f"Remote, {place}" if place else "Remote"
        jobs.append(
            Job(
                id=_job_id("smartrecruiters", company, item.get("id")),
                company=company,
                title=str(item.get("name", "")).strip(),
                location=place,
                url=str(item.get("ref") or ""),
                description=strip_html(
                    item.get("jobAd", {})
                    .get("sections", {})
                    .get("jobDescription", {})
                    .get("text", "")
                ),
                source="smartrecruiters",
                posted=_iso_date(item.get("releasedDate")),
            )
        )
    return jobs


BOARD_URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{slug}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{slug}",
    "workable": "https://apply.workable.com/api/v1/widget/accounts/{slug}",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{slug}/postings",
}
PARSERS = {
    "greenhouse": parse_greenhouse,
    "lever": parse_lever,
    "ashby": parse_ashby,
    "workable": parse_workable,
    "smartrecruiters": parse_smartrecruiters,
}


def _get_json(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return json.load(response)


def fetch_boards(boards: dict[str, list[str]]) -> tuple[list[Job], list[str]]:
    """boards maps a platform name to company slugs. Returns (jobs, errors)."""
    jobs: list[Job] = []
    errors: list[str] = []
    for platform, slugs in boards.items():
        if platform not in BOARD_URLS:
            errors.append(f"{platform}: not a supported board type")
            continue
        for slug in slugs:
            try:
                payload = _get_json(BOARD_URLS[platform].format(slug=slug))
                if platform == "greenhouse":
                    try:
                        name = _get_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}").get(
                            "name", ""
                        )
                    except (urllib.error.URLError, ValueError, OSError):
                        name = ""
                    jobs += parse_greenhouse(payload, slug, name)
                    continue
                jobs += PARSERS[platform](payload, slug)
            except (urllib.error.URLError, ValueError, OSError) as exc:
                errors.append(f"{platform}/{slug}: {exc}")
    return jobs, errors


def job_from_fields(url: str, title: str, company: str, location: str, description: str) -> Job:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
    return Job(
        id=f"import:{digest}",
        company=company.strip() or "Unknown company",
        title=title.strip(),
        location=location.strip(),
        url=url.strip(),
        description=strip_html(description)[:20000],
        source="import",
    )


def load_local_jobs(path: str | Path) -> list[Job]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Job(**item) for item in data]

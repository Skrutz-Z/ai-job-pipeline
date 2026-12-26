"""Read replies from a mailbox export (mbox) and update application statuses.

Export your mail yourself (for example Google Takeout produces an mbox file). This tool never
logs into your mail account. It reads the file, looks for messages from companies you applied
to, and classifies them with explainable rules. Each match is recorded as an event with the
sentence that triggered it, so you can check the decision.
"""

from __future__ import annotations

import mailbox
import re
from dataclasses import dataclass
from email.utils import parseaddr
from pathlib import Path

from .store import Store

OFFER_PATTERN = r"pleased to offer|offer letter|we are excited to offer|extend (you )?an offer"
INTERVIEW_PATTERN = (
    r"interview|phone screen|schedule (a|some) (call|time)|next steps?|availability for"
)
REJECT_PATTERN = r"unfortunately|not (be )?moving forward|decided (not )?to (move|pursue|proceed)|other candidates|not (be )?selected|we regret|will not be proceeding"
ACK_PATTERN = r"(thank you|thanks) for (applying|your application|your interest)|received your application|application (has been )?received"
REPLY_PATTERN = r"thanks for (reaching out|your interest)|we have reviewed|we'd like|we would like"

RULES = [
    ("offer", OFFER_PATTERN),
    ("interview", INTERVIEW_PATTERN),
    ("rejected", REJECT_PATTERN),
    ("acknowledged", ACK_PATTERN),
    ("replied", REPLY_PATTERN),
]
# Reasons that often appear in rejection emails, with plain-language labels for the dashboard.
REASON_PATTERNS = [
    ("more experience needed", r"experience|years of|seniority|level"),
    (
        "location or work authorization",
        r"location|relocat|visa|sponsor|authori[sz]ation|onsite|on-site",
    ),
    ("skills mismatch", r"skill|requirement|qualification|background|stack|technolog"),
    ("other candidates", r"other candidates|other applicants|competitive|pool"),
]


@dataclass
class Classification:
    status: str
    evidence: str


def _body_text(message) -> str:
    if message.is_multipart():
        parts = []
        for part in message.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True) or b""
                parts.append(
                    payload.decode(part.get_content_charset() or "utf-8", errors="replace")
                )
        return "\n".join(parts)
    payload = message.get_payload(decode=True) or b""
    return payload.decode(message.get_content_charset() or "utf-8", errors="replace")


def classify(text: str) -> Classification | None:
    """Return the strongest status the text supports, with the sentence that matched."""
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    for status, pattern in RULES:
        for sentence in sentences:
            if re.search(pattern, sentence, re.IGNORECASE):
                return Classification(status, sentence.strip()[:300])
    return None


def rejection_reasons(text: str) -> list[dict]:
    """Likely reasons, each with the sentence it came from. The email rarely gives a real reason."""
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    found = []
    for label, pattern in REASON_PATTERNS:
        for sentence in sentences:
            if re.search(pattern, sentence, re.IGNORECASE):
                found.append({"reason": label, "evidence": sentence.strip()[:300]})
                break
    return found


def _company_matches(company: str, sender: str, subject: str, body: str) -> bool:
    needle = company.lower().strip()
    if not needle:
        return False
    domain = sender.split("@")[-1].lower() if "@" in sender else ""
    return (
        needle.replace(" ", "") in domain.replace("-", "").replace(".", "")
        or needle in subject.lower()
        or needle in body.lower()
    )


def process_mbox(store: Store, path: str | Path) -> dict:
    """Match messages to applications and record status changes. Returns a summary."""
    summary = {"messages": 0, "matched": 0, "updated": 0, "unmatched": 0}
    apps = store.conn.execute(
        "SELECT j.id, j.company, a.status FROM applications a JOIN jobs j ON j.id=a.job_id "
        "WHERE a.status IN ('applied','acknowledged','replied','interview')"
    ).fetchall()
    for message in mailbox.mbox(str(path)):
        summary["messages"] += 1
        sender = parseaddr(message.get("From", ""))[1]
        subject = str(message.get("Subject", ""))
        body = _body_text(message)
        result = classify(f"{subject}. {body}")
        if result is None:
            continue
        matched = [a for a in apps if _company_matches(a["company"], sender, subject, body)]
        if not matched:
            summary["unmatched"] += 1
            continue
        summary["matched"] += 1
        for app in matched:
            detail = f'{result.status}: "{result.evidence}" (from {sender or "unknown"})'
            if store.advance_status(app["id"], result.status, detail):
                summary["updated"] += 1
            if result.status == "rejected":
                for reason in rejection_reasons(body):
                    store.log_event(
                        app["id"],
                        "rejection-reason",
                        f'{reason["reason"]}: "{reason["evidence"]}"',
                    )
    store.conn.commit()
    return summary

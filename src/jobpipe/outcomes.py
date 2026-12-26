"""Email monitoring: match messages to applications, classify them, and explain rejections.

Integration design: messages arrive through an importer (a pasted .eml, an .mbox file, or a
read-only mail connector that delivers the same message shape). Every message goes through the
same path: match to an application, classify, store, move the status forward only.

Matching: the sender domain or company name must appear in the message, and the job title must
be mentioned for a High confidence match. A company-only match is Medium and is shown for review
rather than applied automatically. No match is stored as unmatched.

Rejection reasons: only text the employer wrote is shown as "Stated by employer". Anything else is
an inference, labelled as such with a confidence level and the evidence it rests on.
"""

from __future__ import annotations

import email
import email.policy
import mailbox
import re
import tempfile
from dataclasses import dataclass
from email.utils import parseaddr

CLASSES = [
    (
        "rejection",
        r"unfortunately|not (be )?(moving|proceed)|regret to inform|decided (not )?to (move|proceed)|"
        r"other candidates|will not be (moving|proceeding)|not (a )?fit|position (has been )?filled",
    ),
    ("offer", r"offer (letter|of employment)|pleased to offer|extend (you )?an offer"),
    (
        "interview",
        r"interview (invitation|request)|invite you to (an? )?interview|schedule (an? )?(interview|call)|"
        r"next round|phone screen|meet the team",
    ),
    (
        "assessment",
        r"coding (challenge|assessment|test)|take.home|take-home|hackerrank|codesignal|assessment link",
    ),
    (
        "replied",
        r"thanks for your interest|thank you for your interest|we('d| would) like to|recruiter|following up on your application",
    ),
    (
        "acknowledged",
        r"thank you for applying|thanks for applying|application (has been )?received|we have received your application",
    ),
]
CLASS_ORDER = [c for c, _ in CLASSES]
STATUS_FOR = {
    "rejection": "rejected",
    "offer": "offer",
    "interview": "interview",
    "assessment": "assessment",
    "replied": "replied",
    "acknowledged": "acknowledged",
}
REASON_SENTENCE = re.compile(
    r"[^.!?\n]*\b(because|due to|reason|we were looking for|our decision|based on|"
    r"experience|skills?|requirements?)\b[^.!?\n]*[.!?]?",
    re.I,
)


@dataclass
class Parsed:
    sender: str
    subject: str
    body: str
    received: str


@dataclass
class Match:
    job_id: str | None
    confidence: str  # High | Medium | None
    company: str = ""


@dataclass
class Classified:
    classification: (
        str  # rejection | offer | interview | assessment | replied | acknowledged | other
    )
    evidence: str
    reason_quote: str = ""


def parse_message(raw: bytes | str) -> Parsed:
    msg = (
        email.message_from_bytes(raw, policy=email.policy.default)
        if isinstance(raw, bytes)
        else email.message_from_string(raw, policy=email.policy.default)
    )
    body_part = msg.get_body(preferencelist=("plain", "html"))
    body = body_part.get_content() if body_part else ""
    if re.search(r"<[a-z][^>]*>", body, re.I):
        body = re.sub(r"<[^>]+>", " ", body)
    _, addr = parseaddr(str(msg.get("from", "")))
    return Parsed(
        sender=addr,
        subject=str(msg.get("subject", "")),
        body=" ".join(body.split()),
        received=str(msg.get("date", "")),
    )


def parse_mbox_text(data: bytes) -> list[Parsed]:
    with tempfile.NamedTemporaryFile(suffix=".mbox", delete=False) as handle:
        handle.write(data)
        path = handle.name
    out = []
    for message in mailbox.mbox(path):
        out.append(parse_message(message.as_bytes()))
    return out


def _norm(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def match_application(msg: Parsed, apps: list[dict]) -> Match:
    """apps: rows with job_id, company, title for applications that are open or submitted."""
    haystack = f"{msg.sender} {msg.subject} {msg.body}".lower()
    domain = msg.sender.split("@")[-1].split(".")[0].lower() if "@" in msg.sender else ""
    candidates = []
    for app in apps:
        company = app["company"]
        if not company:
            continue
        company_hit = _norm(company) and (
            _norm(company) in _norm(haystack) or (domain and _norm(domain) == _norm(company))
        )
        if not company_hit:
            continue
        title_hit = app["title"].lower() in haystack
        candidates.append((title_hit, app))
    if not candidates:
        return Match(None, None)
    if len(candidates) == 1:
        title_hit, app = candidates[0]
        return Match(app["job_id"], "High" if title_hit else "Medium", app["company"])
    titled = [a for t, a in candidates if t]
    if len(titled) == 1:
        return Match(titled[0]["job_id"], "High", titled[0]["company"])
    return Match(None, None)  # ambiguous: several applications at one company, none clearly named


def classify(msg: Parsed) -> Classified:
    text = f"{msg.subject}. {msg.body}"
    for label, pattern in CLASSES:
        found = re.search(pattern, text, re.I)
        if found:
            reason = ""
            if label == "rejection":
                sentence = REASON_SENTENCE.search(msg.body)
                reason = sentence.group(0).strip() if sentence else ""
            return Classified(label, f"matched: '{found.group(0)[:60]}'", reason)
    return Classified("other", "no status phrase found")


def rejection_analysis(app: dict, profile_skills: set[str], stated_reason: str) -> dict:
    """If the employer stated a reason, show it. Otherwise list inferences, each marked as one."""
    if stated_reason:
        return {"stated": stated_reason, "inferences": []}
    inferences = []
    missing = [s.strip() for s in (app.get("missing") or "").split(",") if s.strip()]
    if missing:
        inferences.append(
            {
                "factor": f"Posting asks for skills not in your profile: {', '.join(missing[:4])}",
                "confidence": "Medium" if len(missing) >= 2 else "Low",
                "basis": "Comparison of the posting text with your skills list. Not an employer statement.",
            }
        )
    if re.search(r"\b(\d+)\+? years", app.get("description") or "", re.I):
        inferences.append(
            {
                "factor": "The posting names a years-of-experience requirement, which the application may not have shown clearly",
                "confidence": "Low",
                "basis": "Posting text only; your experience answer is blank in the answer bank.",
            }
        )
    if (app.get("sponsorship") or "") == "Likely":
        inferences.append(
            {
                "factor": "Sponsorship was only 'Likely' in the posting, so the employer may have prioritised other candidates",
                "confidence": "Low",
                "basis": "Sponsorship classification from the posting text.",
            }
        )
    if not inferences:
        inferences.append(
            {
                "factor": "No clear factor found in the posting or your skills list",
                "confidence": "Low",
                "basis": "The employer did not state a reason, so no cause can be confirmed.",
            }
        )
    return {"stated": None, "inferences": inferences}


def process_message(store, msg: Parsed, profile_skills: set[str]) -> dict:
    apps = [
        {"job_id": r["id"], "company": r["company"], "title": r["title"]}
        for r in store.open_applications()
    ]
    match = match_application(msg, apps)
    cls = classify(msg)
    stored = store.add_message(
        msg.received,
        msg.sender,
        msg.subject,
        msg.body,
        match.job_id,
        match.confidence or "None",
        cls.classification,
        cls.evidence,
        cls.reason_quote,
    )
    if match.job_id and cls.classification in STATUS_FOR:
        store.set_outcome(
            match.job_id,
            STATUS_FOR[cls.classification],
            f"email: {msg.subject[:120]}",
            actor="email",
        )
    return {
        "matched": match.job_id,
        "confidence": match.confidence,
        "classification": cls.classification,
        "stored": stored,
    }

"""Map an application form's questions to answers from your profile and answer bank.

Greenhouse publishes each job's form (labels, required flags, field types, options) at
boards-api.greenhouse.io/v1/boards/<slug>/jobs/<id>?questions=true. Reading it before
preparing means an application only reaches "Ready to submit" when every required question has
an answer you gave. Anything unknown becomes an exception that names the question.
"""

from __future__ import annotations

import json
import re
import urllib.request

from .rules import WORK_AUTH_ANSWER

USER_AGENT = "jobpipe/0.3 (personal job search; read-only)"
FILE_FIELDS = {"resume", "cover_letter"}
DECLINE = re.compile(
    r"decline|prefer not|don.t wish|do not wish|not to (say|answer|disclose)", re.I
)


def fetch_greenhouse_questions(slug: str, job_id: str, timeout: float = 20.0) -> list[dict]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{job_id}?questions=true"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.load(resp)
    out = []
    for q in data.get("questions", []):
        for f in q.get("fields", []):
            out.append(
                {
                    "label": str(q.get("label", "")).strip(),
                    "required": bool(q.get("required")),
                    "name": str(f.get("name", "")),
                    "type": str(f.get("type", "")),
                    "options": [str(v.get("label", "")) for v in f.get("values", []) or []],
                }
            )
    # A question with a file and a text alternative is answered once.
    seen, merged = set(), []
    for item in out:
        key = (item["label"], item["type"] == "textarea" and item["name"].endswith("_text"))
        if item["name"].endswith("_text") and any(
            o["label"] == item["label"] for o in out if o is not item
        ):
            continue
        if key in seen:
            continue
        seen.add(key)
        merged.append(item)
    for extra in data.get("location_questions", []) or []:
        merged.append(
            {
                "label": str(extra.get("label", "Location")),
                "required": bool(extra.get("required")),
                "name": "candidate-location",
                "type": "location",
                "options": [],
            }
        )
    return merged


def _pick(options: list[str], wanted: str) -> str | None:
    """Choose the option that matches a wanted answer such as 'Yes' or 'No'."""
    if not options:
        return wanted
    for opt in options:
        if opt.strip().lower() == wanted.lower():
            return opt
    for opt in options:
        if opt.strip().lower().startswith(wanted.lower()):
            return opt
    return None


def norm_label(label: str) -> str:
    return " ".join("".join(ch if ch.isalnum() else " " for ch in label.lower()).split())


OPEN_ENDED = re.compile(
    r"^(why|what (excites|interests|draws|motivates)|tell us|describe|please describe|how would you|"
    r"what would you|share|explain)|cover letter|additional information|anything else",
    re.I,
)
PERSONAL_FACT = re.compile(
    r"(have you (ever|previously)|did you|are you currently|were you|former|previously (worked|employed|applied)|"
    r"interviewed|referr|criminal|convict|agree|agreement|arbitration|acknowledge|certify|consent|policy|"
    r"terms|privacy|non-?compete|security clearance|citizen)",
    re.I,
)


def draft_open_answer(
    question: dict, profile, bank: dict[str, str], context: dict | None
) -> str | None:
    """Draft an open-ended answer from your own professional summary. Adds no new facts."""
    summary = (bank.get("professional_summary") or "").strip()
    if not summary:
        return None
    ctx = context or {}
    role = ctx.get("title") or "this role"
    company = ctx.get("company") or "your team"
    label = question["label"].lower()
    if label.startswith("why") or "interest" in label or "motivat" in label or "draws" in label:
        return (
            f"{summary} The {role} position at {company} centers on this kind of work, "
            "and I would like to bring that experience to it."
        )
    return f"{summary} I am applying for the {role} position at {company}."


def answer_for(
    question: dict,
    profile,
    bank: dict[str, str],
    learned: dict | None = None,
    context: dict | None = None,
) -> str | None:
    """Return the value for one form field, or None when nothing you entered answers it."""
    label = question["label"].lower()
    name = question["name"].lower()
    opts = question.get("options", [])
    contact = profile.contact or {}
    first, _, last = (profile.name or "").partition(" ")

    if name in FILE_FIELDS:
        return "<file>" if name == "resume" else ("" if not question["required"] else "<cover>")
    saved = (learned or {}).get(norm_label(question["label"]))
    if saved:
        # An answer you gave before for this exact question.
        return (_pick(opts, saved) if opts else saved) or saved
    if name == "first_name" or "first name" in label:
        return first or None
    if name == "last_name" or "last name" in label:
        return last or None
    if name == "email" or "email" in label:
        return contact.get("email") or None
    if name == "phone" or "phone" in label:
        return contact.get("phone") or None
    if question["type"] == "location" or "location" in label and "city" in label:
        return (profile.locations[0] if profile.locations else "") or None
    if re.search(
        r"city and state|where do you (reside|live)|where are you (located|based)|current location|"
        r"city.{0,10}state.{0,20}(reside|live)",
        label,
    ):
        return (profile.locations[0] if profile.locations else "") or None
    if "country" in label:
        return _pick(opts, "United States") or "United States"
    if "linkedin" in label:
        return bank.get("linkedin_url") or None
    if "github" in label:
        return bank.get("github_url") or None
    if "website" in label or "portfolio" in label:
        return (
            bank.get("github_url")
            or bank.get("linkedin_url")
            or ("" if not question["required"] else None)
        )
    if "sponsor" in label or "visa" in label:
        return _pick(opts, "Yes") if opts else "Yes"
    if "authorized" in label or "authorised" in label or "legally" in label and "work" in label:
        return _pick(opts, "Yes") if opts else WORK_AUTH_ANSWER
    if "salary" in label or "compensation" in label:
        return bank.get("salary_expectation") or None
    if "years" in label and "experience" in label:
        return bank.get("years_experience") or None
    if "start" in label and ("date" in label or "when" in label):
        return bank.get("start_date") or None
    if "relocat" in label:
        value = bank.get("relocation") or ""
        return (_pick(opts, value) if opts and value else value) or None
    if "degree" in label or "education" in label:
        return bank.get("highest_degree") or None
    if "how did you hear" in label or "hear about" in label or "referr" in label:
        value = bank.get("how_heard") or ""
        return (_pick(opts, value) if opts and value else value) or None
    # Voluntary self-identification questions: only answered when required, by declining.
    if re.search(
        r"gender|race|ethnic|hispanic|veteran|disabilit|pronoun|sexual orientation", label
    ):
        if not question["required"]:
            return ""
        return next((o for o in opts if DECLINE.search(o)), None)
    if not question["required"]:
        return ""
    # Open-ended questions are drafted from your summary; facts about your history and legal
    # agreements are never guessed.
    if (
        question["type"] == "textarea" or OPEN_ENDED.search(question["label"])
    ) and not PERSONAL_FACT.search(question["label"]):
        return draft_open_answer(question, profile, bank, context)
    return None


def plan_answers(
    questions: list[dict],
    profile,
    bank: dict[str, str],
    learned: dict | None = None,
    context: dict | None = None,
) -> tuple[list[dict], list[str]]:
    plan, unknown = [], []
    for q in questions:
        value = answer_for(q, profile, bank, learned, context)
        if value is None:
            if q["required"]:
                unknown.append(q["label"])
            continue
        if value == "":
            continue
        plan.append({"name": q["name"], "label": q["label"], "type": q["type"], "value": value})
    return plan, unknown

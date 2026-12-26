"""Rules that decide whether a posting is worth your time, and why.

Hard rejects remove a posting outright and show the reason. Sponsorship is classified as
Confirmed, Likely, Unknown or No, with the sentence that supports the call. Only Confirmed and
Likely postings can enter the automatic review queue; Unknown goes to a check-first list.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

WORK_AUTH_ANSWER = (
    "I am authorized to work in the US, and I will require H-1B sponsorship now or in the future."
)
MAX_POSTING_AGE_DAYS = 30

HARD_REJECTS = [
    ("internship", r"\binterns?\b|\binternship\b|\bco-?op\b"),
    (
        "contract role",
        r"\b(c2c|1099|corp[- ]to[- ]corp)\b|\bcontract (position|role|basis|engagement|assignment)\b|"
        r"\b(is|be) an? (\d+[- ]month )?contract\b|\bw-?2 contract\b",
    ),
    ("part-time", r"\bpart[- ]time\b"),
    (
        "security clearance",
        r"security clearance|secret clearance|\bts/sci\b|top secret|public trust",
    ),
    (
        "US citizens only",
        r"(u\.?s\.? citizens?|us citizenship|citizens? of the (u\.?s\.?|united states)|"
        r"permanent residents? only|green card holders?)[^.]{0,30}(only|required|must)|"
        r"must be (a )?(u\.?s\.? )?citizen",
    ),
    (
        "no visa sponsorship",
        r"\b(no|not|unable to|cannot|can't|won't|will not|do not|does not|don't)\b"
        r"[^.]{0,20}\bsponsor(ship)?\b|\bwithout (visa )?sponsorship\b|"
        r"not eligible for (visa |h-?1b )?sponsorship",
    ),
    (
        "leadership role",
        r"\b(director|vice president|vp of|head of|chief|cto|cio|manager|management)\b",
    ),
    ("outside target role", r"\b(sales|recruiter|marketing|account executive|designer)\b"),
]
_HARD = [(label, re.compile(pattern, re.I)) for label, pattern in HARD_REJECTS]

POSITIVE_SPONSOR = re.compile(
    r"(we|company|team)[^.]{0,25}(sponsor|provide)[^.]{0,25}(visa|h-?1b|work authorization)"
    r"|(visa|h-?1b) sponsorship (is )?(available|offered|provided)"
    r"|sponsorship (is )?available|will sponsor|can sponsor|we sponsor",
    re.I,
)
LIKELY_SPONSOR = re.compile(
    r"open to (visa )?sponsorship|sponsorship (may|might) be|visa sponsorship (may|might)"
    r"|candidates? (who )?(require|need) sponsorship (are|is) welcome|sponsorship case[- ]by[- ]case"
    r"|h-?1b (candidates|applicants) (welcome|considered)",
    re.I,
)
TARGET_TITLE = re.compile(
    r"\b(ai|llm|generative ai|genai|gen ai|applied ai|ml|machine learning)\b[^a-z]{0,3}"
    r"(engineer|developer|scientist)|\bllm\b|\bagentic\b",
    re.I,
)
LLM_FOCUS = re.compile(
    r"\b(llm|large language|rag|retrieval|generative|agentic|agents?|transformer)\b", re.I
)
SENIOR = re.compile(r"\bsenior\b|\bsr\.? \b|\blead\b", re.I)
JUNIOR = re.compile(r"\bjunior\b|\bjr\.?\b|\bentry[- ]level\b|\bassociate\b", re.I)
PRINCIPAL = re.compile(r"\bstaff\b|\bprincipal\b|\bdistinguished\b", re.I)
US_LOCAL = re.compile(
    r"new jersey|\bnj\b|princeton|new york|\bnyc\b|manhattan|brooklyn|jersey city|hoboken|"
    r"newark|new brunswick|edison|parsippany|iselin|\bny\b",
    re.I,
)
NON_US = re.compile(
    r"\b(uk|united kingdom|london|europe|emea|apac|canada|toronto|vancouver|india|bangalore|"
    r"bengaluru|hyderabad|pune|germany|berlin|france|paris|spain|madrid|ireland|dublin|"
    r"netherlands|amsterdam|brazil|mexico|latam|singapore|australia|sydney|japan|tokyo|"
    r"poland|warsaw|israel|tel aviv|philippines|manila)\b",
    re.I,
)
ONSITE = re.compile(r"\bhybrid\b|\bon[- ]?site\b|in[- ]office", re.I)
REMOTE_ONLY_US = re.compile(r"remote[^.]{0,20}(u\.?s\.?|united states|usa|us-based)", re.I)


@dataclass
class Sponsorship:
    level: str  # Confirmed | Likely | Unknown | No
    evidence: str


@dataclass
class Location:
    fit: str  # remote | local | unclear | reject
    note: str


def _snippet(text: str, match: re.Match) -> str:
    start = max(match.start() - 60, 0)
    end = min(match.end() + 60, len(text))
    return " ".join(text[start:end].split())


CONTRACT_TITLE = re.compile(r"\b(contract|contractor|temporary|temp)\b(?![- ]to[- ]hire)", re.I)
# Which hard-reject labels are checked against the title only, and which against the full text.
TITLE_ONLY = {"internship", "leadership role", "outside target role"}


_ROLE_NORM = [
    (r"generative ai|gen[- ]ai", "genai"),
    (r"machine learning", "ml"),
    (r"large language models?|\bllms\b", "llm"),
    (r"natural language processing", "nlp"),
    (r"knowledge graphs?", "knowledgegraph"),
    (r"\ba\.i\.", "ai"),
]


def _role_tokens(text: str) -> set[str]:
    t = text.lower()
    for pattern, repl in _ROLE_NORM:
        t = re.sub(pattern, repl, t)
    return set(re.findall(r"[a-z0-9+]+", t))


def expand_roles(roles: list[str]) -> list[str]:
    """'MLOps / LLMOps Engineer' becomes 'MLOps Engineer' and 'LLMOps Engineer'."""
    out = []
    for role in roles:
        parts = [p.strip() for p in role.split("/") if p.strip()]
        if len(parts) > 1:
            last = parts[-1].split()[-1]
            for part in parts:
                out.append(part if part.split()[-1].lower() == last.lower() else f"{part} {last}")
        elif parts:
            out.append(parts[0])
    return out


def match_role(title: str, roles: list[str]) -> str | None:
    """Return the most specific target role whose words all appear in the title."""
    words = _role_tokens(title)
    best = None
    for role in expand_roles(roles):
        need = _role_tokens(role)
        if need and need <= words and (best is None or len(need) > len(_role_tokens(best))):
            best = role
    return best


def hard_rejects(
    title: str, description: str, location: str, roles: list[str] | None = None
) -> list[str]:
    reasons = []
    blob = f"{title}\n{description}"
    for label, pattern in _HARD:
        target = title if label in TITLE_ONLY else blob
        if pattern.search(target) or (label == "contract role" and CONTRACT_TITLE.search(title)):
            reasons.append(label)
    loc_check = location_fit(location, description)
    if loc_check.fit == "reject":
        reasons.append(loc_check.note)
    if roles:
        if match_role(title, roles) is None:
            reasons.append("title is not one of your target roles")
    elif not TARGET_TITLE.search(title) and not (
        re.search(r"\b(machine learning|ml|ai|data science)\b", title, re.I)
        and LLM_FOCUS.search(description)
    ):
        reasons.append("title is not an AI or LLM engineering role")
    return reasons


def classify_sponsorship(description: str) -> Sponsorship:
    text = description or ""
    for label in ("US citizens only", "no visa sponsorship"):
        found = dict((lbl, pat) for lbl, pat in _HARD)[label].search(text)
        if found:
            return Sponsorship("No", _snippet(text, found))
    found = POSITIVE_SPONSOR.search(text)
    if found:
        return Sponsorship("Confirmed", _snippet(text, found))
    found = LIKELY_SPONSOR.search(text)
    if found:
        return Sponsorship("Likely", _snippet(text, found))
    return Sponsorship("Unknown", "The posting does not mention visa sponsorship.")


def location_fit(location: str, description: str = "") -> Location:
    loc = location or ""
    text = f"{loc} {description[:400]}"
    if NON_US.search(loc) or (re.search(r"remote", loc, re.I) and NON_US.search(description[:400])):
        return Location("reject", "location is outside the US")
    if re.search(r"remote", loc, re.I):
        return Location("remote", "remote role")
    if US_LOCAL.search(loc):
        if ONSITE.search(text):
            return Location("local", "hybrid or on-site near NJ or NYC")
        return Location("local", "in NJ or NYC")
    if ONSITE.search(text):
        return Location("reject", "on-site or hybrid outside NJ or NYC")
    if REMOTE_ONLY_US.search(text):
        return Location("remote", "remote, US-restricted")
    return Location("unclear", "location is not stated clearly")


def title_fit(title: str, description: str, roles: list[str] | None = None) -> tuple[int, str]:
    """Return (points out of 25, label)."""
    if roles:
        role = match_role(title, roles)
        if role is None:
            return 0, "not one of your target roles"
        if _role_tokens(role) <= {"ml", "engineer"} and not LLM_FOCUS.search(description):
            return 20, f"matches {role} (no LLM focus in the posting)"
        return 25, f"matches your role: {role}"
    if re.search(
        r"\b(ai|llm|generative ai|genai|gen ai|applied ai)\b[^a-z]{0,3}(engineer|developer)",
        title,
        re.I,
    ):
        return 25, "AI or LLM engineer title"
    if TARGET_TITLE.search(title):
        return 22, "target title"
    if re.search(r"\b(ml|machine learning)\b[^a-z]{0,3}(engineer|scientist)", title, re.I):
        return (20 if LLM_FOCUS.search(description) else 12), "ML title"
    if re.search(r"\b(software|backend|data)\b", title, re.I) and LLM_FOCUS.search(description):
        return 8, "general title with an LLM focus"
    return 0, "not a target title"


def seniority_fit(title: str) -> tuple[int, str]:
    if PRINCIPAL.search(title):
        return 6, "staff or principal level (stretch)"
    if SENIOR.search(title):
        return 15, "senior level"
    if JUNIOR.search(title):
        return 4, "junior level"
    return 12, "mid level or not stated"


def posting_age_days(posted: str, today: date | None = None) -> int | None:
    if not posted:
        return None
    try:
        day = date.fromisoformat(posted)
    except ValueError:
        return None
    return ((today or date.today()) - day).days


def recency_fit(posted: str, today: date | None = None) -> tuple[int, str, bool]:
    """Return (points out of 10, label, too_old)."""
    age = posting_age_days(posted, today)
    if age is None:
        return 5, "posting date not stated", False
    if age <= 7:
        return 10, f"posted {age} days ago", False
    if age <= 14:
        return 7, f"posted {age} days ago", False
    if age <= MAX_POSTING_AGE_DAYS:
        return 3, f"posted {age} days ago", False
    return 0, f"posted {age} days ago", True

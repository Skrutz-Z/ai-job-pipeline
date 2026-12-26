from datetime import date

from jobpipe.profile import Profile, answer_bank_defaults, answers_for, tailor_resume
from jobpipe.rules import WORK_AUTH_ANSWER, classify_sponsorship, hard_rejects, location_fit
from jobpipe.scoring import assess
from jobpipe.store import dedupe_key


def test_sponsorship_levels_with_evidence():
    assert classify_sponsorship("We sponsor H-1B visas.").level == "Confirmed"
    assert classify_sponsorship("Open to visa sponsorship for strong candidates.").level == "Likely"
    assert classify_sponsorship("Build RAG systems.").level == "Unknown"
    no = classify_sponsorship("We are unable to sponsor visas at this time.")
    assert no.level == "No" and "sponsor" in no.evidence


def test_citizen_only_is_no_and_rejected():
    assert classify_sponsorship("Must be a US citizen.").level == "No"
    assert "US citizens only" in hard_rejects("AI Engineer", "Must be a U.S. citizen.", "Remote")


def test_no_word_inside_other_words_is_not_negative():
    assert classify_sponsorship("Innovation lab. We will sponsor visas.").level == "Confirmed"


def test_hard_rejects():
    assert "internship" in hard_rejects("LLM Engineer Intern", "", "Remote")
    assert "contract role" in hard_rejects("AI Engineer", "This is a 6 month contract.", "Remote")
    assert "security clearance" in hard_rejects("AI Engineer", "Active TS/SCI required", "Remote")
    assert any("title" in r for r in hard_rejects("Data Analyst", "SQL", "Remote"))


def test_location_rules():
    assert location_fit("Remote - US").fit == "remote"
    assert location_fit("Princeton, NJ (Hybrid)").fit == "local"
    assert location_fit("San Francisco, CA (On-site)").fit == "reject"
    assert location_fit("London, UK").fit == "reject"


def test_score_breakdown_sums_and_caps():
    a = assess(
        "Generative AI Engineer",
        "RAG with Python and FastAPI. We sponsor visas.",
        "Remote - US",
        "2026-12-20",
        {"python", "rag", "fastapi"},
        today=date(2026, 12, 26),
    )
    assert a.total == sum(a.breakdown.values()) <= 100
    assert set(a.breakdown) == {
        "skills",
        "title",
        "seniority",
        "location",
        "sponsorship",
        "recency",
    }


def test_rejected_job_has_zero_score_and_reasons():
    a = assess("AI Engineer", "We do not offer sponsorship.", "Remote", "", set())
    assert a.total == 0 and a.rejects


def test_old_posting_rejected():
    a = assess(
        "LLM Engineer", "We sponsor visas.", "Remote", "2026-10-01", set(), today=date(2026, 12, 26)
    )
    assert "posting is older than 30 days" in a.rejects


def test_dedupe_key_normalizes():
    assert dedupe_key("Example Labs", "LLM Engineer", "Remote - US") == dedupe_key(
        "example labs", "LLM engineer", "remote, us"
    )


def test_tailoring_only_reorders():
    base = "Skills: Java, Python, RAG\n\n- Java batch jobs\n- RAG service in Python\n"
    tailored, diff = tailor_resume(base, "LLM Engineer", "RAG and Python")

    def words(t):
        return sorted(w.strip(",") for w in t.split())

    assert words(base) == words(tailored)
    assert tailored.index("Python") < tailored.index("Java")
    assert diff.startswith("--- base resume")


def test_work_authorization_answer_is_exact_and_unknowns_flagged():
    rows = answers_for(answer_bank_defaults(), Profile(name="A"))
    auth = next(r for r in rows if r["key"] == "work_authorization")
    assert auth["answer"] == WORK_AUTH_ANSWER
    assert next(r for r in rows if r["key"] == "salary_expectation")["needs_you"] is True


def test_titles_match_the_users_role_list():
    from jobpipe.rules import match_role
    from jobpipe.store import DEFAULT_RULES

    roles = DEFAULT_RULES["target_roles"]
    assert match_role("Senior LLMOps Engineer", roles) == "LLMOps Engineer"
    assert (
        match_role("GenAI Solutions Architect, Public Sector", roles) == "GenAI Solutions Architect"
    )
    assert match_role("Knowledge Graph Engineer", roles) == "Knowledge Graph Engineer"
    assert match_role("Data Analyst", roles) is None
    assert match_role("Software Engineer", roles) is None
    assert any("target roles" in r for r in hard_rejects("Data Analyst", "", "Remote - US", roles))

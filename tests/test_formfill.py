from jobpipe.formfill import plan_answers
from jobpipe.pipeline import run_pipeline
from jobpipe.profile import Profile, answer_bank_defaults
from jobpipe.sources import Job, parse_greenhouse

PROFILE = Profile(
    name="Ada Lovelace",
    skills=["python", "rag"],
    locations=["Princeton, NJ"],
    contact={"email": "ada@example.com", "phone": "+1 555 0100"},
)
QUESTIONS = [
    {
        "label": "First Name",
        "required": True,
        "name": "first_name",
        "type": "input_text",
        "options": [],
    },
    {"label": "Resume/CV", "required": True, "name": "resume", "type": "input_file", "options": []},
    {
        "label": "LinkedIn Profile",
        "required": True,
        "name": "question_1",
        "type": "input_text",
        "options": [],
    },
    {
        "label": "Will you now or in the future require visa sponsorship?",
        "required": True,
        "name": "question_2",
        "type": "multi_value_single_select",
        "options": ["Yes", "No"],
    },
    {
        "label": "Gender",
        "required": False,
        "name": "gender",
        "type": "multi_value_single_select",
        "options": ["Male", "Decline to self-identify"],
    },
    {
        "label": "Why do you want to work here?",
        "required": True,
        "name": "question_3",
        "type": "textarea",
        "options": [],
    },
]


def test_plan_answers_flags_unknown_required_only():
    bank = answer_bank_defaults() | {"linkedin_url": "https://linkedin.com/in/ada"}
    plan, unknown = plan_answers(QUESTIONS, PROFILE, bank)
    values = {p["name"]: p["value"] for p in plan}
    assert values["first_name"] == "Ada"
    assert values["question_1"] == "https://linkedin.com/in/ada"
    assert values["question_2"] == "Yes"  # truthful: will require sponsorship
    assert "gender" not in values  # optional self-identification is left blank
    assert unknown == ["Why do you want to work here?"]


def test_missing_linkedin_is_unknown():
    _, unknown = plan_answers(QUESTIONS[:3], PROFILE, answer_bank_defaults())
    assert unknown == ["LinkedIn Profile"]


def test_greenhouse_url_uses_hosted_board():
    jobs = parse_greenhouse(
        {"jobs": [{"id": 7, "title": "AI Engineer", "absolute_url": "https://acme.com/careers/7"}]},
        "acme",
        "Acme",
    )
    assert (
        jobs[0].url == "https://job-boards.greenhouse.io/acme/jobs/7" and jobs[0].company == "Acme"
    )


def _gh_job(desc="Build RAG services in Python.", company="Acme"):
    return Job(
        id="greenhouse:acme:1",
        company=company,
        title="LLM Engineer",
        location="Remote - US",
        url="https://job-boards.greenhouse.io/acme/jobs/1",
        description=desc,
        source="greenhouse",
    )


def test_known_sponsor_makes_unknown_likely_with_evidence(services):
    store, _, _ = services
    rules = store.rules() | {"known_sponsors": ["Acme"], "min_score": 50}
    report = run_pipeline(
        store,
        PROFILE,
        [_gh_job()],
        rules=rules,
        browser_route=True,
        question_fetcher=lambda s, j: QUESTIONS[:2],
    )
    job = store.get_job("greenhouse:acme:1")
    assert job["sponsorship"] == "Likely" and "past H-1B filings" in job["sponsorship_evidence"]
    assert report.prepared == ["greenhouse:acme:1"]


def test_unknown_required_question_becomes_exception(services):
    store, _, _ = services
    rules = store.rules() | {"known_sponsors": ["acme"], "min_score": 50}
    run_pipeline(
        store,
        PROFILE,
        [_gh_job()],
        rules=rules,
        browser_route=True,
        question_fetcher=lambda s, j: QUESTIONS,
    )
    app = store.get_application("greenhouse:acme:1")
    assert app["status"] == "needs_attention" and "Why do you want to work here?" in app["blocker"]


def test_unknown_sponsorship_toggle(services):
    store, _, _ = services
    off = run_pipeline(store, PROFILE, [_gh_job()], rules=store.rules() | {"min_score": 50})
    assert off.unknown_sponsorship == 1
    store2_job = Job(**{**_gh_job().__dict__, "id": "greenhouse:acme:2", "title": "AI Engineer"})
    on = run_pipeline(
        store,
        PROFILE,
        [store2_job],
        rules=store.rules() | {"min_score": 50, "include_unknown_sponsorship": True},
    )
    assert on.unknown_sponsorship == 0 and (on.prepared or on.exceptions)


def test_run_now_refuses_without_boards(services):
    _, automation, _ = services
    result = automation.run_now("x")
    assert result["ok"] is False and "boards" in result["error"]


def test_learned_answer_unblocks_and_is_reused(services):
    from jobpipe.answers import save_learned

    store, _, _ = services
    rules = store.rules() | {"known_sponsors": ["acme"], "min_score": 50}
    run_pipeline(
        store,
        PROFILE,
        [_gh_job()],
        rules=rules,
        browser_route=True,
        question_fetcher=lambda s, j: QUESTIONS,
    )
    assert store.get_application("greenhouse:acme:1")["status"] == "needs_attention"
    save_learned(
        store,
        {
            "Why do you want to work here?": "I build production RAG systems.",
            "LinkedIn Profile": "https://linkedin.com/in/example",
        },
    )
    other = Job(**{**_gh_job().__dict__, "id": "greenhouse:acme:9", "title": "RAG Engineer"})
    report = run_pipeline(
        store,
        PROFILE,
        [other],
        rules=rules,
        browser_route=True,
        question_fetcher=lambda s, j: QUESTIONS,
    )
    assert report.prepared == ["greenhouse:acme:9"]


def test_city_state_question_uses_profile_location():
    from jobpipe.formfill import answer_for

    q = {
        "label": "If located in the US, in what city and state do you reside?",
        "required": True,
        "name": "question_5",
        "type": "input_text",
        "options": [],
    }
    assert answer_for(q, PROFILE, answer_bank_defaults()) == "Princeton, NJ"


def test_open_ended_drafted_from_summary_but_history_never_guessed():
    from jobpipe.formfill import answer_for

    bank = answer_bank_defaults() | {
        "professional_summary": "AI engineer building production RAG systems."
    }
    why = {
        "label": "Why Anthropic?",
        "required": True,
        "name": "q1",
        "type": "textarea",
        "options": [],
    }
    draft = answer_for(
        why, PROFILE, bank, None, {"company": "Anthropic", "title": "Applied AI Architect"}
    )
    assert draft.startswith("AI engineer building production RAG systems.") and "Anthropic" in draft
    before = {
        "label": "Have you ever interviewed at Anthropic before?",
        "required": True,
        "name": "q2",
        "type": "multi_value_single_select",
        "options": ["Yes", "No"],
    }
    assert answer_for(before, PROFILE, bank) is None
    agree = {
        "label": "Please read the arbitration agreement below",
        "required": True,
        "name": "q3",
        "type": "textarea",
        "options": [],
    }
    assert answer_for(agree, PROFILE, bank) is None
    assert answer_for(why, PROFILE, answer_bank_defaults()) is None  # no summary: nothing invented

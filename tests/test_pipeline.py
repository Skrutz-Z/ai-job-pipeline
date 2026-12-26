import mailbox
from email.message import EmailMessage
from pathlib import Path

from jobpipe.dashboard import build_dashboard
from jobpipe.inbox import classify, process_mbox, rejection_reasons
from jobpipe.pipeline import run_daily
from jobpipe.profile import Profile, draft_note
from jobpipe.scoring import score_job
from jobpipe.sources import Job, load_local_jobs, parse_greenhouse, parse_lever
from jobpipe.store import Store

ROOT = Path(__file__).resolve().parents[1]
PROFILE = Profile.load(ROOT / "examples" / "profile.example.json")


def _store(tmp_path) -> Store:
    return Store(tmp_path / "test.db")


def test_greenhouse_payload_is_normalized():
    payload = {
        "jobs": [
            {
                "id": 7,
                "title": "AI Engineer",
                "location": {"name": "Remote"},
                "absolute_url": "https://x.invalid/7",
                "content": "&lt;p&gt;Build RAG systems&lt;/p&gt;",
            }
        ]
    }
    job = parse_greenhouse(payload, "acme")[0]
    assert job.id == "greenhouse:acme:7"
    assert job.description == "Build RAG systems"


def test_lever_payload_is_normalized():
    payload = [
        {
            "id": "abc",
            "text": "ML Engineer",
            "categories": {"location": "NYC"},
            "hostedUrl": "https://x.invalid/abc",
            "descriptionPlain": "Agents and LLM evaluation.",
            "lists": [{"content": "<li>PyTorch</li>"}],
        }
    ]
    job = parse_lever(payload, "beta")[0]
    assert job.id == "lever:beta:abc"
    assert "PyTorch" in job.description


def test_target_role_scores_above_threshold_and_exclusions_drop():
    good = score_job(
        "Machine Learning Engineer, RAG",
        "LangChain vector database agents",
        "Remote",
        PROFILE.skill_set(),
    )
    assert good.total >= 10 and not good.excluded
    intern = score_job("AI Intern", "LLM prompts", "Remote", PROFILE.skill_set())
    assert intern.excluded


def test_missing_skills_are_reported_as_gaps():
    result = score_job(
        "Applied AI Engineer",
        "Kubernetes and Spark for LLM features",
        "Remote",
        PROFILE.skill_set(),
    )
    assert "kubernetes" in result.missing_skills
    assert "spark" in result.missing_skills


def test_draft_uses_only_profile_facts():
    job = load_local_jobs(ROOT / "examples" / "fixture_jobs.json")[0]
    note = draft_note(PROFILE, job.title, job.company, job.description)
    assert "Retrieval evaluation bench" in note or "Text-to-SQL guard" in note
    assert "Kubernetes" not in note  # not in the profile, so never claimed


def test_daily_run_is_idempotent_and_respects_queue_limit(tmp_path):
    store = _store(tmp_path)
    jobs = load_local_jobs(ROOT / "examples" / "fixture_jobs.json")
    first = run_daily(store, PROFILE, jobs, min_score=10, max_queue=1)
    assert first.new == 5
    assert first.excluded >= 2
    assert first.queued == 1
    second = run_daily(store, PROFILE, jobs, min_score=10, max_queue=5)
    assert second.new == 0
    assert len(store.queued()) == 1  # nothing re-queued, nothing applied without approval
    store.close()


def test_status_only_moves_forward(tmp_path):
    store = _store(tmp_path)
    job = Job("t:1", "Acme", "AI Engineer", "Remote", "https://x", "RAG", "test")
    store.add_job(job, 20, False, [], [])
    store.queue_application("t:1", "draft")
    store.set_status("t:1", "applied")
    assert store.advance_status("t:1", "interview", "invite")
    assert not store.advance_status("t:1", "replied", "auto reply")
    assert store.get_job("t:1")["status"] == "interview"
    store.close()


def test_classifier_reads_common_reply_types():
    assert classify("Thanks for applying. We will be in touch.").status == "acknowledged"
    assert classify("We would like to schedule a phone screen next week.").status == "interview"
    assert (
        classify("Unfortunately we have decided to move forward with other candidates.").status
        == "rejected"
    )
    assert classify("Lunch on Friday?") is None


def test_rejection_reasons_point_at_evidence():
    text = (
        "Thank you for interviewing. Unfortunately we are looking for more years of "
        "experience in production ML. Other candidates matched more closely."
    )
    reasons = {r["reason"] for r in rejection_reasons(text)}
    assert "more experience needed" in reasons
    assert "other candidates" in reasons


def test_mbox_updates_matching_application_and_logs_reason(tmp_path):
    store = _store(tmp_path)
    job = Job("m:1", "Northwind Data", "Applied AI Engineer", "Remote", "https://x", "LLM", "test")
    store.add_job(job, 20, False, [], [])
    store.queue_application("m:1", "draft")
    store.set_status("m:1", "applied")

    mbox_path = tmp_path / "inbox.mbox"
    box = mailbox.mbox(str(mbox_path))
    msg = EmailMessage()
    msg["From"] = "Recruiting <jobs@northwind-data.example>"
    msg["Subject"] = "Your application to Northwind Data"
    msg.set_content(
        "Unfortunately, we are not moving forward. We need more experience with "
        "production ML systems. Best wishes."
    )
    box.add(msg)
    box.flush()
    box.close()

    summary = process_mbox(store, mbox_path)
    assert summary["updated"] == 1
    assert store.get_job("m:1")["status"] == "rejected"
    kinds = [e["kind"] for e in store.events_for("m:1")]
    assert "rejection-reason" in kinds
    store.close()


def test_dashboard_escapes_untrusted_text(tmp_path):
    store = _store(tmp_path)
    job = Job("d:1", "Evil <script>", "AI Engineer", "Remote", "https://x", "RAG", "test")
    store.add_job(job, 20, False, [], [])
    store.queue_application("d:1", "<img src=x onerror=alert(1)>")
    store.set_status("d:1", "applied")
    page = build_dashboard(store)
    assert "<script>" not in page
    assert "&lt;script&gt;" in page
    assert "<img" not in page  # the tag arrives escaped, so the browser shows it as text
    store.close()

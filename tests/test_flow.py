import base64
import json

from conftest import drain

from jobpipe.app import make_app_server
from jobpipe.demo import seed_demo
from jobpipe.outcomes import parse_message, process_message
from jobpipe.pipeline import run_pipeline
from jobpipe.profile import Profile
from jobpipe.sources import (
    Job,
    parse_ashby,
    parse_greenhouse,
    parse_lever,
    parse_smartrecruiters,
    parse_workable,
)

SKILLS = Profile(name="T", skills=["python", "rag", "fastapi", "azure"])
GOOD = "Build RAG services in Python with FastAPI on Azure. We sponsor H-1B visas."


def job(i, **kw):
    base = dict(
        id=f"t:{i}",
        company=f"Co{i}",
        title="LLM Engineer",
        location="Remote - US",
        url=f"https://example.com/{i}",
        description=GOOD,
        source="test",
        demo=True,
    )
    base.update(kw)
    return Job(**base)


def test_parsers():
    assert (
        parse_greenhouse(
            {
                "jobs": [
                    {
                        "id": 1,
                        "title": "AI Engineer",
                        "location": {"name": "Remote"},
                        "absolute_url": "u",
                        "content": "&lt;p&gt;RAG&lt;/p&gt;",
                    }
                ]
            },
            "c",
        )[0].description
        == "RAG"
    )
    assert parse_lever(
        [
            {
                "id": "x",
                "text": "LLM Engineer",
                "categories": {"location": "NYC"},
                "createdAt": 1766700000000,
            }
        ],
        "c",
    )[0].posted
    assert (
        parse_ashby(
            {
                "jobs": [
                    {
                        "id": "a",
                        "title": "AI Engineer",
                        "location": "Remote",
                        "jobUrl": "u",
                        "publishedAt": "2026-12-20T00:00:00Z",
                    }
                ]
            },
            "c",
        )[0].posted
        == "2026-12-20"
    )
    assert parse_workable(
        {
            "jobs": [
                {"shortcode": "w", "title": "AI Engineer", "telecommuting": True, "country": "US"}
            ]
        },
        "c",
    )[0].location.startswith("Remote")
    assert (
        parse_smartrecruiters(
            {
                "content": [
                    {
                        "id": "s",
                        "name": "AI Engineer",
                        "location": {"city": "Newark", "region": "NJ"},
                    }
                ]
            },
            "c",
        )[0].location
        == "Newark, NJ"
    )


def test_pipeline_buckets_dedupe_and_cap(services):
    store, _, _ = services
    rules = store.rules() | {"daily_cap": 2}
    jobs = [
        job(1),
        job(2),
        job(3),
        job(4, company="Co1"),  # job 4 duplicates job 1
        job(5, description="Python RAG. We do not offer sponsorship."),
        job(6, description="Build RAG services in Python with FastAPI on Azure."),
    ]
    report = run_pipeline(store, SKILLS, jobs, base_resume="Skills: Python", rules=rules)
    assert report.duplicates == 1
    assert len(report.prepared) == 2 and report.held_by_cap == 1
    assert report.rejected == 1 and report.unknown_sponsorship == 1
    again = run_pipeline(store, SKILLS, jobs, rules=rules)
    # Jobs with an application are skipped; the rest are re-checked under the current rules.
    assert again.already_seen == 2
    assert again.prepared == [] and len(store.applications()) == 2


def test_unknown_sponsorship_never_prepared(services):
    store, _, _ = services
    run_pipeline(
        store, SKILLS, [job(1, description="RAG in Python and FastAPI.")], rules=store.rules()
    )
    assert store.get_application("t:1") is None


def test_real_job_without_automated_route_becomes_exception(services):
    store, _, _ = services
    report = run_pipeline(
        store,
        SKILLS,
        [job(1, demo=False, url="https://www.linkedin.com/jobs/1")],
        base_resume="Skills: Python",
        rules=store.rules(),
    )
    assert report.exceptions == ["t:1"]
    assert "No automated route" in store.get_application("t:1")["blocker"]


def test_demo_submit_progress_confirmation_and_exceptions(services):
    store, automation, _ = services
    seed_demo(store)
    ready = [r["id"] for r in store.by_status("prepared")]
    results = automation.submit(ready)
    assert all(r["accepted"] for r in results)
    drain(automation)
    states = {r["id"]: r for r in store.applications()}
    assert (
        states["demo:sponsor-2"]["status"] == "needs_attention"
        and "CAPTCHA" in states["demo:sponsor-2"]["blocker"]
    )
    assert (
        states["demo:sponsor-4"]["status"] == "needs_attention"
        and "unknown required question" in states["demo:sponsor-4"]["blocker"]
    )
    assert states["demo:sponsor-3"]["confirmation"].startswith("DEMO-")


def test_duplicate_submit_is_blocked(services):
    store, automation, _ = services
    run_pipeline(store, SKILLS, [job(1)], base_resume="x", rules=store.rules())
    assert store.claim_for_submit("t:1") == 1
    assert store.claim_for_submit("t:1") is None  # second click while submitting
    assert automation.submit(["t:1"])[0]["accepted"] is False
    store.finish_submit("t:1", "confirmed", confirmation="c")
    assert store.claim_for_submit("t:1") is None


def test_pause_and_emergency_hold_submissions(services):
    store, automation, _ = services
    run_pipeline(store, SKILLS, [job(1)], base_resume="x", rules=store.rules())
    automation.set_paused(True)
    assert automation.submit(["t:1"])[0]["accepted"] is False
    automation.set_paused(False)
    automation.submit(["t:1"])
    automation.set_emergency(True)
    drain(automation)
    assert store.get_application("t:1")["status"] == "prepared"


def test_run_without_boards_is_blocked(services):
    store, automation, _ = services
    automation._do_run("test")
    assert store.last_run()["status"] == "blocked"


def test_run_retries_when_all_boards_fail(services):
    store, automation, _ = services
    calls = []

    def fetch(boards):
        calls.append(1)
        return ([], ["greenhouse/x: down"]) if len(calls) < 3 else ([job(9)], [])

    automation.fetch = fetch
    store.save_rules(
        store.rules()
        | {
            "boards": {
                "greenhouse": ["x"],
                "lever": [],
                "ashby": [],
                "workable": [],
                "smartrecruiters": [],
            }
        }
    )
    automation._do_run("test")
    assert len(calls) == 3 and store.last_run()["status"] == "ok"


def test_email_matching_and_stated_rejection(services):
    store, _, controller = services
    seed_demo(store)
    app = next(a for a in controller.state()["applications"] if a["id"] == "demo:sponsor-1")
    assert app["status"] == "rejected"
    assert "production RAG evaluation" in app["rejection"]["stated"]


def test_rejection_without_reason_is_labelled_inference(services):
    store, _, controller = services
    run_pipeline(
        store,
        SKILLS,
        [job(1, description=GOOD + " Kubernetes and Spark required. 5+ years.")],
        base_resume="x",
        rules=store.rules(),
    )
    store.claim_for_submit("t:1")
    store.finish_submit("t:1", "confirmed", confirmation="c")
    raw = "From: jobs@co1.example\nSubject: Update from Co1\nContent-Type: text/plain\n\nUnfortunately we will not be moving forward.\n"
    result = process_message(store, parse_message(raw), set())
    assert result["matched"] == "t:1" and result["classification"] == "rejection"
    view = next(a for a in controller.state()["applications"] if a["id"] == "t:1")
    assert view["rejection"]["stated"] is None
    assert all(i["confidence"] in ("Low", "Medium") for i in view["rejection"]["inferences"])


def test_resume_upload_validation(services):
    _, _, controller = services
    bad = controller.act(
        "resume", {"filename": "r.pdf", "content_b64": base64.b64encode(b"not a pdf").decode()}
    )
    assert bad[0] == 400
    wrong = controller.act(
        "resume", {"filename": "r.exe", "content_b64": base64.b64encode(b"MZ").decode()}
    )
    assert wrong[0] == 400
    ok = controller.act(
        "resume", {"filename": "r.pdf", "content_b64": base64.b64encode(b"%PDF-1.4 x").decode()}
    )
    assert ok[0] == 200


def test_rules_validation(services):
    _, _, controller = services
    assert controller.act("rules", {"rules": {"sponsorship_allowed": ["Unknown"]}})[0] == 400
    assert controller.act("rules", {"rules": {"min_score": 101}})[0] == 400
    assert controller.act("rules", {"rules": {"daily_cap": 5}})[0] == 200


def test_server_requires_token_and_local_host(services):
    import http.client
    import threading

    _, _, controller = services
    server = make_app_server(controller, port=0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port)
        conn.request("GET", "/api/state")
        assert conn.getresponse().status == 403
        conn = http.client.HTTPConnection("127.0.0.1", port)
        conn.request(
            "GET", "/api/state", headers={"x-dashboard-token": server.token, "host": "evil.example"}
        )
        assert conn.getresponse().status == 403
        conn = http.client.HTTPConnection("127.0.0.1", port)
        conn.request("GET", "/api/state", headers={"x-dashboard-token": server.token})
        resp = conn.getresponse()
        assert resp.status == 200 and "automation" in json.loads(resp.read())
    finally:
        server.shutdown()


def test_refuses_non_local_bind(services):
    import pytest

    _, _, controller = services
    with pytest.raises(ValueError):
        make_app_server(controller, host="0.0.0.0", port=0)


def test_queued_but_unclaimed_click_is_blocked(services):
    store, automation, _ = services
    run_pipeline(store, SKILLS, [job(1)], base_resume="x", rules=store.rules())
    assert automation.submit(["t:1"])[0]["accepted"] is True
    assert automation.submit(["t:1"])[0]["accepted"] is False  # still in the queue
    drain(automation)
    assert "t:1" not in automation.pending

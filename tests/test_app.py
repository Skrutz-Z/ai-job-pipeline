import json
import threading
import urllib.error
import urllib.request

import pytest

from jobpipe.app import Controller, draft_hash, make_app_server
from jobpipe.sources import Job
from jobpipe.store import Store
from jobpipe.submit import (
    ManualSubmitter,
    SubmitResult,
    apply_url,
    board_of,
    fields_for,
    find_missing_required,
)


class FakeAuto:
    name = "playwright"

    def __init__(self, ok=True, message="Submitted: confirmation text found on the page."):
        self.ok = ok
        self.message = message
        self.calls = 0

    def submit(self, job, draft, contact):
        self.calls += 1
        return SubmitResult(self.ok, self.message, None if self.ok else "shot.png")


def _seed(store, job_id="g:1", url="https://job-boards.greenhouse.io/acme/jobs/1"):
    job = Job(job_id, "Acme", "AI Engineer", "Remote", url, "RAG and agents", "greenhouse")
    store.add_job(job, 20, False, ["rag"], [])
    store.queue_application(job_id, "Dear Acme, I build RAG systems.")
    store.conn.commit()


def _store(tmp_path):
    return Store(tmp_path / "t.db")


def _approved(controller, store, job_id="g:1"):
    assert controller.act("approve", {"job_id": job_id})[0] == 200


def test_approve_then_manual_record(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    c = Controller(store, ManualSubmitter())
    _approved(c, store)
    assert c.act("manual", {"job_id": "g:1"})[0] == 200
    assert store.get_job("g:1")["status"] == "applied"
    store.close()


def test_submit_refused_in_manual_mode(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    c = Controller(store, ManualSubmitter())
    _approved(c, store)
    status, body = c.act(
        "submit", {"job_id": "g:1", "draft_sha256": draft_hash(store.get_job("g:1")["draft"])}
    )
    assert status == 409 and "manual" in body["error"]
    store.close()


def test_submit_needs_the_exact_reviewed_draft(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    fake = FakeAuto()
    c = Controller(store, fake)
    _approved(c, store)
    status, body = c.act("submit", {"job_id": "g:1", "draft_sha256": "not-the-draft"})
    assert status == 409 and "changed" in body["error"]
    assert fake.calls == 0
    store.close()


def test_editing_an_approved_draft_sends_it_back_to_review(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    c = Controller(store, FakeAuto())
    _approved(c, store)
    assert c.act("draft", {"job_id": "g:1", "draft": "new text"})[0] == 200
    assert store.get_job("g:1")["status"] == "queued"
    store.close()


def test_auto_submit_records_applied_and_counts_toward_limit(tmp_path):
    store = _store(tmp_path)
    _seed(store, "g:1")
    _seed(store, "g:2", "https://jobs.lever.co/beta/2")
    fake = FakeAuto()
    c = Controller(store, fake, max_auto_per_day=1)
    for job_id in ("g:1", "g:2"):
        _approved(c, store, job_id)
    sha = draft_hash(store.get_job("g:1")["draft"])
    assert c.act("submit", {"job_id": "g:1", "draft_sha256": sha})[0] == 200
    assert store.get_job("g:1")["status"] == "applied"
    sha2 = draft_hash(store.get_job("g:2")["draft"])
    status, body = c.act("submit", {"job_id": "g:2", "draft_sha256": sha2})
    assert status == 429 and "limit" in body["error"]
    assert fake.calls == 1
    store.close()


def test_failed_submit_is_marked_and_not_retried_automatically(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    fake = FakeAuto(ok=False, message="Stopped before submitting. Required fields not filled: org")
    c = Controller(store, fake)
    _approved(c, store)
    status, body = c.act(
        "submit", {"job_id": "g:1", "draft_sha256": draft_hash(store.get_job("g:1")["draft"])}
    )
    assert status == 502
    assert store.get_job("g:1")["status"] == "submit_failed"
    store.close()


def test_there_is_no_submit_all_route(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    c = Controller(store, FakeAuto())
    assert c.act("submit_all", {})[0] == 404
    store.close()


def test_http_requires_token_and_local_host(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    server = make_app_server(Controller(store, FakeAuto()), port=0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{port}/api/applications"
        with pytest.raises(urllib.error.HTTPError) as no_token:
            urllib.request.urlopen(url, timeout=5)
        assert no_token.value.code == 403

        req = urllib.request.Request(url, headers={"x-dashboard-token": server.token})
        with urllib.request.urlopen(req, timeout=5) as resp:
            listing = json.load(resp)
        assert listing["applications"][0]["id"] == "g:1"

        bad_host = urllib.request.Request(
            url, headers={"x-dashboard-token": server.token, "host": "evil.example"}
        )
        with pytest.raises(urllib.error.HTTPError) as wrong_host:
            urllib.request.urlopen(bad_host, timeout=5)
        assert wrong_host.value.code == 403

        post = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/approve",
            data=json.dumps({"job_id": "g:1"}).encode(),
            method="POST",
            headers={"content-type": "application/json", "x-dashboard-token": server.token},
        )
        with urllib.request.urlopen(post, timeout=5) as resp:
            assert json.load(resp)["status"] == "approved"
    finally:
        server.shutdown()
        server.server_close()
        store.close()


def test_server_refuses_non_local_bind():
    with pytest.raises(ValueError):
        make_app_server(Controller(None), host="0.0.0.0", port=0)


def test_board_detection_and_apply_url():
    assert board_of("https://job-boards.greenhouse.io/acme/jobs/1") == "greenhouse"
    assert board_of("https://jobs.lever.co/beta/abc") == "lever"
    assert board_of("https://example.com/careers/1") is None
    assert apply_url("https://jobs.lever.co/beta/abc", "lever").endswith("/apply")


def test_fields_come_from_contact_only():
    plan = fields_for(
        "greenhouse",
        {"email": "a@b.example", "phone": "", "resume_path": "/r.pdf"},
        ("Ada", "Lovelace"),
    )
    assert plan["email"] == ("#email", "a@b.example")
    assert plan["last_name"] == ("#last_name", "Lovelace")
    assert plan["phone"][1] == ""  # empty values are kept so the check can catch them


def test_required_empty_fields_block_submit():
    fields = [
        {"label": "org", "required": True, "value": ""},
        {"label": "email", "required": True, "value": "a@b.example"},
        {"label": "cover", "required": False, "value": ""},
    ]
    assert find_missing_required(fields) == ["org"]


import base64  # noqa: E402

from jobpipe.app import MAX_RESUME_BYTES, ResumeError, save_resume  # noqa: E402


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_resume_accepts_real_pdf_and_stores_it_under_a_safe_name(tmp_path):
    path = save_resume(tmp_path / "r", "Ada Resume (final).pdf", b"%PDF-1.4 minimal")
    assert path.exists()
    assert "(" not in path.name and " " not in path.name
    assert path.name.endswith("Ada_Resume__final_.pdf")


def test_resume_rejects_wrong_contents_and_bad_extensions(tmp_path):
    with pytest.raises(ResumeError, match="do not match"):
        save_resume(tmp_path, "cv.pdf", b"<html>not a pdf</html>")
    with pytest.raises(ResumeError, match="PDF or DOCX"):
        save_resume(tmp_path, "cv.exe", b"MZ")
    with pytest.raises(ResumeError, match="5 MB"):
        save_resume(tmp_path, "cv.pdf", b"%PDF" + b"0" * MAX_RESUME_BYTES)


def test_resume_upload_route_saves_and_listing_shows_name(tmp_path):
    store = _store(tmp_path)
    c = Controller(store, FakeAuto(), resume_dir=tmp_path / "resumes")
    status, body = c.act("resume", {"filename": "cv.pdf", "content_b64": _b64(b"%PDF-1.7 data")})
    assert status == 200 and body["name"].endswith("cv.pdf")
    assert c.listing()["resume"]["name"].endswith("cv.pdf")
    status, body = c.act("resume", {"filename": "cv.pdf", "content_b64": "!!not base64!!"})
    assert status == 400
    store.close()


def test_contact_saved_in_settings_is_used_for_submit(tmp_path):
    store = _store(tmp_path)
    c = Controller(
        store,
        FakeAuto(),
        contact={"name": "Profile Name", "email": "old@example.com"},
        resume_dir=tmp_path / "resumes",
    )
    assert (
        c.act("contact", {"name": "Ada Lovelace", "email": "ada@example.com", "phone": "+1 555"})[0]
        == 200
    )
    merged = c.contact_for_submit()
    assert merged["name"] == "Ada Lovelace"
    assert merged["email"] == "ada@example.com"
    store.close()


def test_resume_path_reaches_the_submitter(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    seen = {}

    class Capture(FakeAuto):
        def submit(self, job, draft, contact):
            seen.update(contact)
            return SubmitResult(True, "Submitted: confirmation text found on the page.")

    c = Controller(store, Capture(), resume_dir=tmp_path / "resumes")
    c.act("resume", {"filename": "cv.pdf", "content_b64": _b64(b"%PDF-1.7 data")})
    _approved(c, store)
    c.act("submit", {"job_id": "g:1", "draft_sha256": draft_hash(store.get_job("g:1")["draft"])})
    assert seen["resume_path"].endswith("cv.pdf")
    store.close()

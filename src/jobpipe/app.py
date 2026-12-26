"""Interactive dashboard with human-in-the-loop controls.

Every change goes through a POST that needs a per-run token and a local Host header. A submit
needs the exact draft you reviewed (its SHA-256). There is no "submit all" route, and automated
submits are capped per day. The server binds to 127.0.0.1.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .store import Store
from .submit import ManualSubmitter, Submitter
from .ui import PAGE

MAX_BODY_BYTES = 20_000
MAX_RESUME_BYTES = 5 * 1024 * 1024
MAX_RESUME_BODY_BYTES = 8 * 1024 * 1024  # base64 adds about a third
MAX_DRAFT_CHARS = 8_000
CONTACT_FIELDS = ("name", "email", "phone")
RESUME_TYPES = {".pdf": b"%PDF", ".docx": b"PK\x03\x04"}


def draft_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ResumeError(ValueError):
    pass


def save_resume(folder: Path, filename: str, data: bytes) -> Path:
    """Check the file type and size, then store it under a safe name. Raises ResumeError."""
    suffix = Path(filename).suffix.lower()
    if suffix not in RESUME_TYPES:
        raise ResumeError("Choose a PDF or DOCX file.")
    if len(data) == 0 or len(data) > MAX_RESUME_BYTES:
        raise ResumeError("The resume must be between 1 byte and 5 MB.")
    if not data.startswith(RESUME_TYPES[suffix]):
        raise ResumeError("The file contents do not match its extension.")
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)[:80] or f"resume{suffix}"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{hashlib.sha256(data).hexdigest()[:10]}-{safe}"
    target.write_bytes(data)
    return target


class Controller:
    def __init__(
        self,
        store: Store,
        submitter: Submitter | None = None,
        contact: dict | None = None,
        max_auto_per_day: int = 5,
        resume_dir: str | Path = "resumes",
    ) -> None:
        self.store = store
        self.submitter = submitter or ManualSubmitter()
        self.contact = contact or {}
        self.max_auto_per_day = max_auto_per_day
        self.resume_dir = Path(resume_dir)
        self._lock = threading.Lock()  # one SQLite connection shared by request threads

    def listing(self) -> dict:
        with self._lock:
            return self._listing()

    def contact_for_submit(self) -> dict:
        merged = dict(self.contact)
        for field_name in CONTACT_FIELDS:
            saved = self.store.get_setting(f"contact.{field_name}")
            if saved:
                merged[field_name] = saved
        merged["resume_path"] = self.store.get_setting("resume_path") or merged.get(
            "resume_path", ""
        )
        return merged

    def _resume_name(self) -> str | None:
        path = self.store.get_setting("resume_path")
        return Path(path).name.split("-", 1)[-1] if path else None

    def _listing(self) -> dict:
        rows = []
        for row in self.store.applications():
            item = dict(row)
            item["draft_sha256"] = draft_hash(item.get("draft") or "")
            item["events"] = [dict(e) for e in self.store.events_for(row["id"])]
            rows.append(item)
        return {
            "submitter": self.submitter.name,
            "auto_today": self.store.count_auto_today(),
            "auto_limit": self.max_auto_per_day,
            "resume": {"name": self._resume_name()},
            "contact": {f: self.store.get_setting(f"contact.{f}") for f in CONTACT_FIELDS},
            "applications": rows,
        }

    def act(self, action: str, body: dict) -> tuple[int, dict]:
        with self._lock:
            return self._act(action, body)

    def _act(self, action: str, body: dict) -> tuple[int, dict]:
        if action == "contact":
            for field_name in CONTACT_FIELDS:
                value = str(body.get(field_name, "")).strip()[:200]
                self.store.set_setting(f"contact.{field_name}", value)
            return 200, {"ok": True}
        if action == "resume":
            try:
                raw = base64.b64decode(str(body.get("content_b64", "")), validate=True)
                path = save_resume(self.resume_dir, str(body.get("filename", "")), raw)
            except (ValueError, binascii.Error) as exc:
                return 400, {
                    "error": str(exc)
                    if isinstance(exc, ResumeError)
                    else "Could not read that file."
                }
            self.store.set_setting("resume_path", str(path))
            return 200, {"ok": True, "name": path.name.split("-", 1)[-1]}

        job_id = str(body.get("job_id", ""))
        row = self.store.get_job(job_id) if job_id else None
        if row is None:
            return 404, {"error": "unknown job"}
        status = row["status"]

        if action == "draft":
            if status not in ("queued", "approved"):
                return 409, {"error": f"cannot edit a {status} application"}
            draft = str(body.get("draft", ""))[:MAX_DRAFT_CHARS]
            self.store.update_draft(job_id, draft)
            return 200, {"ok": True, "status": "queued"}

        if action == "approve":
            if status != "queued":
                return 409, {"error": f"only queued drafts can be approved (this is {status})"}
            self.store.set_status(job_id, "approved", "approved by you in the dashboard")
            return 200, {"ok": True, "status": "approved"}

        if action == "skip":
            if status not in ("queued", "approved"):
                return 409, {"error": f"cannot skip a {status} application"}
            self.store.set_status(job_id, "skipped", "skipped by you")
            return 200, {"ok": True, "status": "skipped"}

        if action == "manual":
            if status != "approved":
                return 409, {"error": "approve the draft before recording a submission"}
            self.store.set_status(job_id, "applied", "submitted by you on the company site")
            self.store.log_event(job_id, "manual-submitted", "you submitted this yourself")
            self.store.conn.commit()
            return 200, {"ok": True, "status": "applied"}

        if action == "submit":
            if status != "approved":
                return 409, {"error": "approve the draft before submitting"}
            if body.get("draft_sha256") != draft_hash(row["draft"] or ""):
                return 409, {
                    "error": "the draft changed after you reviewed it; reload and review again"
                }
            if self.submitter.name == "manual":
                return 409, {
                    "error": "automated submit is off (manual mode). Submit on the site and record it."
                }
            if self.store.count_auto_today() >= self.max_auto_per_day:
                return 429, {"error": "daily automated submit limit reached"}
            result = self.submitter.submit(dict(row), row["draft"], self.contact_for_submit())
            if result.ok:
                self.store.set_status(job_id, "applied", f"auto-submitted: {result.message}")
                self.store.log_event(job_id, "auto-submitted", result.message)
                self.store.conn.commit()
                return 200, {"ok": True, "status": "applied", "message": result.message}
            self.store.set_status(job_id, "submit_failed", result.message)
            return 502, {
                "error": result.message,
                "status": "submit_failed",
                "screenshot": result.screenshot,
            }

        return 404, {"error": "unknown action"}


class _Handler(BaseHTTPRequestHandler):
    server_version = "JobPipe/0.1"

    def _allowed_host(self) -> bool:
        host = (self.headers.get("host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("content-type", content_type)
        self.send_header("content-length", str(len(body)))
        self.send_header("x-content-type-options", "nosniff")
        self.send_header("cache-control", "no-store")
        self.send_header(
            "content-security-policy", "default-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
        )
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict) -> None:
        self._send(status, "application/json", json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def _authorized(self) -> bool:
        return self._allowed_host() and secrets.compare_digest(
            self.headers.get("x-dashboard-token", ""),
            self.server.token,  # type: ignore[attr-defined]
        )

    def do_GET(self) -> None:
        if not self._allowed_host():
            self._json(403, {"error": "forbidden host"})
            return
        if self.path in ("/", "/index.html"):
            page = PAGE.replace("__TOKEN__", json.dumps(self.server.token))  # type: ignore[attr-defined]
            self._send(200, "text/html; charset=utf-8", page.encode("utf-8"))
            return
        if self.path == "/api/applications":
            if not self._authorized():
                self._json(403, {"error": "missing or wrong token"})
                return
            self._json(200, self.server.controller.listing())  # type: ignore[attr-defined]
            return
        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        if not self._authorized():
            self._json(403, {"error": "missing or wrong token"})
            return
        if not self.path.startswith("/api/"):
            self._json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("content-length", "0"))
        except ValueError:
            length = -1
        limit = MAX_RESUME_BODY_BYTES if self.path == "/api/resume" else MAX_BODY_BYTES
        if length < 0 or length > limit:
            self._json(413, {"error": "request too large"})
            return
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "body must be JSON"})
            return
        if not isinstance(body, dict):
            self._json(400, {"error": "body must be an object"})
            return
        action = self.path[len("/api/") :]
        status, data = self.server.controller.act(action, body)  # type: ignore[attr-defined]
        self._json(status, data)

    def log_message(self, format: str, *args) -> None:
        return


def make_app_server(
    controller: Controller, host: str = "127.0.0.1", port: int = 8766
) -> ThreadingHTTPServer:
    if host not in ("127.0.0.1", "localhost"):
        raise ValueError("the dashboard only binds to localhost")
    server = ThreadingHTTPServer((host, port), _Handler)
    server.controller = controller  # type: ignore[attr-defined]
    server.token = secrets.token_urlsafe(24)  # type: ignore[attr-defined]
    return server

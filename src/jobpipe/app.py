"""Local HTTP server for the dashboard.

Security: binds to 127.0.0.1 only, requires a per-run token on every API call, rejects any Host
header other than localhost, caps request sizes, and sends a restrictive CSP. Submissions still
need a Submit click, and the server never submits more than the daily cap allows.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import secrets
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .answers import learned_entries, load_bank
from .outcomes import parse_mbox_text, parse_message, process_message, rejection_analysis
from .pipeline import run_pipeline
from .profile import ANSWER_KEYS, ANSWER_QUESTIONS, Profile, answer_bank_defaults
from .rules import WORK_AUTH_ANSWER
from .service import Automation
from .sources import job_from_fields
from .store import (
    CONFIRMED,
    NEEDS_ATTENTION,
    OUTCOMES,
    PREPARED,
    SUBMIT_STATES,
    SUBMITTED,
    Store,
)
from .ui import PAGE

MAX_BODY_BYTES = 200_000
MAX_RESUME_BYTES = 5 * 1024 * 1024
MAX_RESUME_BODY_BYTES = 8 * 1024 * 1024
RESUME_TYPES = {".pdf": b"%PDF", ".docx": b"PK\x03\x04"}
RULE_LIMITS = {"min_score": (0, 100), "daily_cap": (1, 200)}


class ResumeError(ValueError):
    pass


def save_resume(folder: Path, filename: str, data: bytes) -> Path:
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


def clean_rules(raw: dict, current: dict) -> dict:
    """Validate rule changes. Unknown sponsorship is never allowed into preparation."""
    out = dict(current)
    for key, (low, high) in RULE_LIMITS.items():
        if key in raw:
            value = int(raw[key])
            if not low <= value <= high:
                raise ValueError(f"{key} must be between {low} and {high}")
            out[key] = value
    if "sponsorship_allowed" in raw:
        allowed = [s for s in raw["sponsorship_allowed"] if s in ("Confirmed", "Likely")]
        if not allowed:
            raise ValueError("Allow at least one of Confirmed or Likely.")
        out["sponsorship_allowed"] = allowed
    if "run_time" in raw:
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(raw["run_time"])):
            raise ValueError("run_time must be HH:MM")
        out["run_time"] = str(raw["run_time"])
    if "include_unknown_sponsorship" in raw:
        out["include_unknown_sponsorship"] = bool(raw["include_unknown_sponsorship"])
    for key in (
        "excluded_companies",
        "excluded_keywords",
        "target_roles",
        "locations",
        "known_sponsors",
    ):
        if key in raw:
            out[key] = [str(x).strip()[:120] for x in raw[key] if str(x).strip()][:100]
    if "boards" in raw:
        boards = {}
        for platform in current["boards"]:
            slugs = raw["boards"].get(platform, [])
            boards[platform] = [
                re.sub(r"[^A-Za-z0-9_.-]", "", str(s))[:80] for s in slugs if str(s).strip()
            ][:50]
        out["boards"] = boards
    return out


class Controller:
    def __init__(
        self, store: Store, automation: Automation, resume_dir: str | Path = "resumes"
    ) -> None:
        self.store = store
        self.automation = automation
        self.resume_dir = Path(resume_dir)
        self.lock = automation.lock

    # reading ----------------------------------------------------------------------------

    def state(self) -> dict:
        with self.lock:
            return self._state()

    def _profile(self) -> Profile:
        raw = self.store.get_document("profile", "")
        return Profile.from_dict(json.loads(raw)) if raw else Profile()

    def _state(self) -> dict:
        today = date.today().isoformat()
        apps = [self._app_view(r) for r in self.store.applications()]
        jobs = [self._job_view(r) for r in self.store.list_jobs()]
        counts = {}
        for r in self.store.list_jobs():
            counts[r["bucket"]] = counts.get(r["bucket"], 0) + 1
        ready = [a for a in apps if a["status"] == PREPARED]
        exceptions = [a for a in apps if a["status"] == NEEDS_ATTENTION or a["status"] == "failed"]
        highlights = self._highlights()
        last = self.store.last_run()
        return {
            "automation": {
                "state": self.automation.state_label(),
                "on": self.automation.enabled,
                "paused": self.automation.paused,
                "emergency": self.automation.emergency,
                "browser_route": self.store.switch("browser_route"),
                "run_time": self.store.rules()["run_time"],
                "last_run": dict(last) if last else None,
                "busy_job": self.automation._busy_job,
                "pending": sorted(self.automation.pending),
                "running_pipeline": self.automation._running_pipeline,
                "filler": {
                    "installed": self.automation.filler_installed(),
                    "status": self.store.get_setting("filler_status", ""),
                    "log": self.store.get_setting("filler_log", "")[-1200:],
                },
            },
            "rules": self.store.rules(),
            "demo_loaded": bool(self.store.get_document("demo_seeded")),
            "digest": self._digest(today),
            "highlights": highlights,
            "ready": ready,
            "exceptions": exceptions,
            "applications": apps,
            "jobs": jobs,
            "counts": counts,
            "funnel": self._funnel(),
            "series": self._series(),
            "scores": self._score_buckets(),
            "activity": [dict(r) for r in self.store.audit(150)],
            "runs": [
                dict(r) | {"summary": json.loads(r["summary"] or "{}")} for r in self.store.runs(20)
            ],
            "messages": [dict(r) for r in self.store.messages(limit=60)],
            "profile": self._profile().to_dict(),
            "base_resume": self.store.get_document("base_resume", ""),
            "answer_bank": load_bank(self.store),
            "learned": learned_entries(self.store),
            "answer_questions": [{"key": k, "question": q} for k, q, _ in ANSWER_QUESTIONS],
            "resume": {"name": self._resume_name()},
            "has_base_resume": bool(self.store.get_document("base_resume", "").strip()),
            "work_auth_text": WORK_AUTH_ANSWER,
        }

    def _resume_name(self) -> str | None:
        path = self.store.get_setting("resume_path")
        return Path(path).name.split("-", 1)[-1] if path else None

    def _job_view(self, r) -> dict:
        return {
            "id": r["id"],
            "company": r["company"],
            "title": r["title"],
            "location": r["location"],
            "url": r["url"],
            "score": r["score"],
            "breakdown": json.loads(r["breakdown"] or "{}"),
            "notes": json.loads(r["notes"] or "{}"),
            "rejects": json.loads(r["rejects"] or "[]"),
            "sponsorship": r["sponsorship"],
            "sponsorship_evidence": r["sponsorship_evidence"],
            "matched": r["matched"],
            "missing": r["missing"],
            "bucket": r["bucket"],
            "source": r["source"],
            "demo": bool(r["demo"]),
            "posted": r["posted"],
            "first_seen": r["first_seen"],
            "duplicate_of": r["duplicate_of"],
            "status": r["status"],
            "description": r["description"][:4000],
        }

    def _app_view(self, r) -> dict:
        answers = json.loads(r["answers"] or "[]")
        view = {
            "id": r["id"],
            "company": r["company"],
            "title": r["title"],
            "location": r["location"],
            "url": r["url"],
            "score": r["score"],
            "breakdown": json.loads(r["breakdown"] or "{}"),
            "notes": json.loads(r["notes"] or "{}"),
            "sponsorship": r["sponsorship"],
            "sponsorship_evidence": r["sponsorship_evidence"],
            "status": r["status"],
            "step": r["step"],
            "blocker": r["blocker"],
            "cover": r["cover"],
            "tailored": r["tailored"],
            "diff": r["diff"],
            "resume_variant": r["resume_variant"],
            "answers": answers,
            "attempts": r["attempts"],
            "applied_at": r["applied_at"],
            "submitted_at": r["submitted_at"],
            "follow_up": r["follow_up"],
            "confirmation": r["confirmation"],
            "final_url": r["final_url"],
            "screenshot": r["screenshot"],
            "route": r["route"],
            "demo": bool(r["demo"]),
            "source": r["source"],
            "outcome": r["outcome"],
            "updated": r["updated"],
            "matched": r["matched"],
            "missing": r["missing"],
            "events": [dict(e) for e in self.store.events_for(r["id"])],
            "attempt_log": [dict(a) for a in self.store.attempts_for(r["id"])[:5]],
            "messages": [dict(m) for m in self.store.messages(r["id"])],
            "test": self.store.get_setting(f"test:{r['id']}", ""),
            "packet": {
                "company": r["company"],
                "title": r["title"],
                "url": r["url"],
                "cover": r["cover"],
                "answers": answers,
                "resume_variant": r["resume_variant"],
            },
        }
        if r["status"] == "rejected":
            stated = next(
                (
                    m["reason_quote"]
                    for m in view["messages"]
                    if m["classification"] == "rejection" and m["reason_quote"]
                ),
                "",
            )
            view["rejection"] = rejection_analysis(
                {
                    "missing": r["missing"],
                    "description": r["description"],
                    "sponsorship": r["sponsorship"],
                },
                self._profile().skill_set(),
                stated,
            )
        return view

    def _highlights(self) -> list[dict]:
        out = []
        for m in self.store.messages(limit=40):
            if m["classification"] in ("interview", "replied", "assessment", "offer"):
                out.append(
                    {
                        "kind": m["classification"],
                        "subject": m["subject"],
                        "company": m["sender"],
                        "match": m["match_confidence"],
                        "job_id": m["job_id"],
                        "received": m["received"],
                    }
                )
        return out[:6]

    def _digest(self, today: str) -> dict:
        def count(sql: str, params: tuple = ()) -> int:
            return int(self.store.conn.execute(sql, params).fetchone()[0])

        return {
            "date": today,
            "found_today": count("SELECT COUNT(*) FROM jobs WHERE first_seen=?", (today,)),
            "prepared": count("SELECT COUNT(*) FROM applications WHERE status='prepared'"),
            "submitted_today": count(
                "SELECT COUNT(*) FROM applications WHERE submitted_at=? AND status IN (?,?)",
                (today, SUBMITTED, CONFIRMED),
            ),
            "filtered_today": count(
                "SELECT COUNT(*) FROM jobs WHERE first_seen=? AND bucket IN ('rejected','below','check','duplicate')",
                (today,),
            ),
            "exceptions": count(
                "SELECT COUNT(*) FROM applications WHERE status IN ('needs_attention','failed')"
            ),
            "replies": count(
                "SELECT COUNT(*) FROM messages WHERE classification IN ('replied','acknowledged')"
            ),
            "interviews": count("SELECT COUNT(*) FROM applications WHERE status='interview'"),
            "rejections": count("SELECT COUNT(*) FROM applications WHERE status='rejected'"),
            "follow_ups_due": len(self.store.follow_ups_due()),
            "cap": self.store.rules()["daily_cap"],
        }

    def _funnel(self) -> list[dict]:
        def n(sql: str) -> int:
            return int(self.store.conn.execute(sql).fetchone()[0])

        return [
            {"label": "Discovered", "n": n("SELECT COUNT(*) FROM jobs")},
            {"label": "Prepared", "n": n("SELECT COUNT(*) FROM applications")},
            {
                "label": "Submitted",
                "n": n(
                    "SELECT COUNT(*) FROM applications WHERE status IN ('submitted','confirmed','acknowledged','replied','assessment','interview','offer','rejected','no_response')"
                ),
            },
            {
                "label": "Confirmed",
                "n": n("SELECT COUNT(*) FROM applications WHERE confirmation!=''"),
            },
            {
                "label": "Interview",
                "n": n("SELECT COUNT(*) FROM applications WHERE status IN ('interview','offer')"),
            },
        ]

    def _series(self) -> dict:
        days = [(date.today() - timedelta(days=i)).isoformat() for i in range(13, -1, -1)]
        found = {d: 0 for d in days}
        sent = {d: 0 for d in days}
        for row in self.store.conn.execute(
            "SELECT first_seen d, COUNT(*) n FROM jobs GROUP BY first_seen"
        ):
            if row["d"] in found:
                found[row["d"]] = row["n"]
        for row in self.store.conn.execute(
            "SELECT submitted_at d, COUNT(*) n FROM applications WHERE submitted_at!='' GROUP BY submitted_at"
        ):
            if row["d"] in sent:
                sent[row["d"]] = row["n"]
        sponsorship = {}
        for row in self.store.conn.execute(
            "SELECT sponsorship, COUNT(*) n FROM jobs WHERE bucket!='duplicate' GROUP BY sponsorship"
        ):
            sponsorship[row["sponsorship"]] = row["n"]
        return {
            "days": days,
            "found": [found[d] for d in days],
            "submitted": [sent[d] for d in days],
            "sponsorship": sponsorship,
        }

    def _score_buckets(self) -> list[dict]:
        buckets = [(0, 19), (20, 39), (40, 59), (60, 74), (75, 89), (90, 100)]
        rows = self.store.conn.execute(
            "SELECT score FROM jobs WHERE bucket!='duplicate'"
        ).fetchall()
        return [
            {"range": f"{lo}-{hi}", "n": sum(1 for r in rows if lo <= r[0] <= hi)}
            for lo, hi in buckets
        ]

    # actions ----------------------------------------------------------------------------

    def act(self, action: str, body: dict) -> tuple[int, dict]:
        try:
            return self._act(action, body)
        except (ValueError, KeyError, TypeError) as exc:
            return 400, {"error": str(exc)}

    def _act(self, action: str, body: dict) -> tuple[int, dict]:
        a = self.automation
        if action == "automation":
            a.set_enabled(bool(body.get("on")))
            return 200, {"ok": True}
        if action == "pause":
            a.set_paused(bool(body.get("paused")))
            return 200, {"ok": True}
        if action == "emergency":
            a.set_emergency(bool(body.get("stop")))
            return 200, {"ok": True}
        if action == "run_now":
            result = a.run_now("manual")
            return (200 if result["ok"] else 409), result
        if action == "shutdown":
            server = getattr(self, "server", None)
            if server is None:
                return 409, {"error": "Shutdown is not available here."}
            threading.Timer(0.5, server.shutdown).start()
            return 200, {
                "ok": True,
                "message": "Server stopping. Start it again with start-live.bat.",
            }
        if action == "answer_questions":
            answers = {
                str(k)[:300]: str(v)[:2000] for k, v in dict(body.get("answers", {})).items()
            }
            if not answers:
                return 400, {"error": "Type at least one answer."}
            return 200, a.answer_questions(answers)
        if action == "forget_answer":
            from .answers import save_learned

            with self.lock:
                save_learned(self.store, {str(body.get("label", "")): ""})
            return 200, {"ok": True}
        if action == "install_filler":
            result = a.install_form_filler()
            return (200 if result["ok"] else 409), result
        if action == "test_fill":
            result = a.test_fill(str(body.get("job_id", "")))
            return (200 if result["ok"] else 409), result
        if action == "demo_run":
            result = a.demo_run()
            return (200 if result["ok"] else 409), result
        if action == "demo_clear":
            return 200, {"ok": True, "removed": a.demo_clear()}
        if action == "browser_route":
            self.store.set_switch("browser_route", bool(body.get("on")))
            self.store.log_event(
                None,
                "browser-route",
                "browser route " + ("on" if body.get("on") else "off"),
                actor="you",
            )
            return 200, {"ok": True}
        if action == "rules":
            with self.lock:
                rules = clean_rules(body.get("rules", {}), self.store.rules())
                self.store.save_rules(rules)
            return 200, {"ok": True, "rules": rules}
        if action == "profile":
            profile = Profile.from_dict(body.get("profile", {}))
            with self.lock:
                self.store.set_document("profile", json.dumps(profile.to_dict()))
                self.store.log_event(None, "profile-saved", "profile updated", actor="you")
            return 200, {"ok": True}
        if action == "base_resume":
            text = str(body.get("text", ""))[:50_000]
            with self.lock:
                self.store.set_document("base_resume", text)
            return 200, {"ok": True}
        if action == "answers":
            bank = {
                k: str(v)[:1000] for k, v in dict(body.get("bank", {})).items() if k in ANSWER_KEYS
            }
            merged = {**answer_bank_defaults(), **bank}
            with self.lock:
                self.store.set_document("answer_bank", json.dumps(merged))
                self.store.log_event(None, "answers-saved", "answer bank updated", actor="you")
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
            with self.lock:
                self.store.set_setting("resume_path", str(path))
            return 200, {"ok": True, "name": path.name.split("-", 1)[-1]}
        if action == "submit":
            ids = [str(x) for x in body.get("job_ids", [])][:50]
            return 200, {"results": a.submit(ids)}
        if action == "retry":
            return 200, {"results": a.submit([str(body.get("job_id", ""))])}
        if action == "skip":
            with self.lock:
                row = self.store.get_application(str(body.get("job_id", "")))
                if row is None or row["status"] not in SUBMIT_STATES:
                    return 409, {"error": "Only prepared or blocked applications can be skipped."}
                self.store.skip(row["id"], "skipped by you")
            return 200, {"ok": True}
        if action == "edit_cover":
            with self.lock:
                ok = self.store.update_draft(
                    str(body.get("job_id", "")), str(body.get("cover", ""))[:8000]
                )
            return (
                (200, {"ok": True})
                if ok
                else (409, {"error": "Only prepared or blocked applications can be edited."})
            )
        if action == "import_url":
            return self._import_url(body)
        if action == "import_mail":
            return self._import_mail(body)
        if action == "outcome":
            outcome = str(body.get("outcome", ""))
            if outcome not in OUTCOMES:
                return 400, {"error": "unknown outcome"}
            with self.lock:
                row = self.store.get_application(str(body.get("job_id", "")))
                if row is None:
                    return 404, {"error": "unknown application"}
                self.store.set_outcome(
                    row["id"],
                    outcome,
                    str(body.get("detail", "recorded by you"))[:300],
                    actor="you",
                )
            return 200, {"ok": True}
        return 404, {"error": "unknown action"}

    def _import_url(self, body: dict) -> tuple[int, dict]:
        url = str(body.get("url", "")).strip()
        if not url.startswith("https://"):
            return 400, {"error": "Paste a https:// link to the posting."}
        title = str(body.get("title", "")).strip()
        description = str(body.get("description", "")).strip()
        if not title or not description:
            return 422, {
                "error": "Add the title and the job description. Pages behind logins are not fetched."
            }
        job = job_from_fields(
            url, title, str(body.get("company", "")), str(body.get("location", "")), description
        )
        with self.lock:
            rules = self.store.rules()
            report = run_pipeline(
                self.store,
                self._profile(),
                [job],
                base_resume=self.store.get_document("base_resume", ""),
                rules=rules,
                browser_route=self.store.switch("browser_route"),
            )
        return 200, {"ok": True, "report": report.to_dict()}

    def _import_mail(self, body: dict) -> tuple[int, dict]:
        data = str(body.get("text", ""))
        if not data.strip():
            return 400, {"error": "Paste the message source (.eml text) or upload an .mbox file."}
        messages = (
            parse_mbox_text(data.encode("utf-8"))
            if data.startswith("From ")
            else [parse_message(data)]
        )
        results = []
        with self.lock:
            skills = self._profile().skill_set()
            for msg in messages[:200]:
                results.append(process_message(self.store, msg, skills))
        return 200, {"ok": True, "processed": len(results), "results": results}


class _Handler(BaseHTTPRequestHandler):
    server_version = "JobPipe/0.2"

    def _allowed_host(self) -> bool:
        return (self.headers.get("host") or "").split(":")[0] in ("127.0.0.1", "localhost")

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("content-type", content_type)
        self.send_header("content-length", str(len(body)))
        self.send_header("x-content-type-options", "nosniff")
        self.send_header("cache-control", "no-store")
        self.send_header(
            "content-security-policy",
            "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
            "img-src 'self' data:; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict) -> None:
        self._send(
            status,
            "application/json",
            json.dumps(data, ensure_ascii=False, default=str).encode("utf-8"),
        )

    def _authorized(self) -> bool:
        return self._allowed_host() and secrets.compare_digest(
            self.headers.get("x-dashboard-token", ""), self.server.token
        )  # type: ignore[attr-defined]

    def do_GET(self) -> None:
        if not self._allowed_host():
            self._json(403, {"error": "forbidden host"})
            return
        if self.path.split("?")[0] in ("/", "/index.html"):
            page = PAGE.replace("__TOKEN__", json.dumps(self.server.token))  # type: ignore[attr-defined]
            self._send(200, "text/html; charset=utf-8", page.encode("utf-8"))
            return
        if self.path.startswith("/files/"):
            name = Path(self.path[len("/files/") :].split("?")[0]).name
            token_ok = secrets.compare_digest(
                self.path.split("t=", 1)[-1] if "t=" in self.path else "", self.server.token
            )  # type: ignore[attr-defined]
            target = self.server.controller.automation.screenshots / name  # type: ignore[attr-defined]
            if not token_ok or not target.is_file() or target.suffix != ".png":
                self._json(403, {"error": "not available"})
                return
            self._send(200, "image/png", target.read_bytes())
            return
        if self.path == "/api/state":
            if not self._authorized():
                self._json(403, {"error": "missing or wrong token"})
                return
            self._json(200, self.server.controller.state())  # type: ignore[attr-defined]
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
        status, data = self.server.controller.act(self.path[len("/api/") :], body)  # type: ignore[attr-defined]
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
    controller.server = server  # type: ignore[attr-defined]
    server.token = secrets.token_urlsafe(24)  # type: ignore[attr-defined]
    return server

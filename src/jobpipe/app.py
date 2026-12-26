"""Interactive dashboard with human-in-the-loop controls.

Every change goes through a POST that needs a per-run token and a local Host header. A submit
needs the exact draft you reviewed (its SHA-256). There is no "submit all" route, and automated
submits are capped per day. The server binds to 127.0.0.1.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .store import Store
from .submit import ManualSubmitter, Submitter

MAX_BODY_BYTES = 20_000
MAX_DRAFT_CHARS = 8_000


def draft_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Controller:
    def __init__(
        self,
        store: Store,
        submitter: Submitter | None = None,
        contact: dict | None = None,
        max_auto_per_day: int = 5,
    ) -> None:
        self.store = store
        self.submitter = submitter or ManualSubmitter()
        self.contact = contact or {}
        self.max_auto_per_day = max_auto_per_day
        self._lock = threading.Lock()  # one SQLite connection shared by request threads

    def listing(self) -> dict:
        with self._lock:
            return self._listing()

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
            "applications": rows,
        }

    def act(self, action: str, body: dict) -> tuple[int, dict]:
        with self._lock:
            return self._act(action, body)

    def _act(self, action: str, body: dict) -> tuple[int, dict]:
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
            result = self.submitter.submit(dict(row), row["draft"], self.contact)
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


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Job pipeline: review and submit</title>
<style>
body{font-family:system-ui,sans-serif;max-width:1000px;margin:1.5rem auto;padding:0 1rem;color:#1b1b1b}
h2{margin-top:2rem;border-bottom:1px solid #ddd;padding-bottom:.3rem}
.card{border:1px solid #ddd;border-radius:8px;padding:.9rem 1rem;margin:.7rem 0}
.muted{color:#666;font-size:.9rem} .gaps{color:#9a5b00;font-size:.9rem}
textarea{width:100%;min-height:150px;font:inherit;padding:.5rem;box-sizing:border-box}
button{margin:.3rem .3rem 0 0;padding:.4rem .9rem;font:inherit;cursor:pointer}
button.primary{background:#1d4ed8;color:#fff;border:0;border-radius:6px}
button:disabled{opacity:.45;cursor:not-allowed}
.pill{font-size:.8rem;padding:.1rem .5rem;border-radius:999px;background:#eef;margin-right:.4rem}
.s-applied{background:#dfd}.s-submit_failed,.s-rejected{background:#fdd}.s-approved{background:#ffe9b3}
.err{color:#b00020;margin:.4rem 0}
details summary{cursor:pointer;color:#333}
</style></head><body>
<h1>Job pipeline</h1>
<p class="muted" id="status">Loading...</p>
<p class="muted">Nothing is submitted unless you click Submit on an approved draft. Automated submit is off unless the server was started with the playwright submitter.</p>
<div id="err" class="err"></div>
<h2>Waiting for your review</h2><div id="queued"></div>
<h2>Approved, ready to submit</h2><div id="approved"></div>
<h2>Submitted</h2><div id="applied"></div>
<h2>Other</h2><div id="other"></div>
<script>
const TOKEN = __TOKEN__;
const SECTIONS = {queued: "queued", approved: "approved", applied: "applied"};
const $ = (id) => document.getElementById(id);
function el(tag, cls, text) { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; }
async function api(path, body) {
  const res = await fetch(path, {method: body ? "POST" : "GET",
    headers: {"content-type": "application/json", "x-dashboard-token": TOKEN},
    body: body ? JSON.stringify(body) : undefined});
  const data = await res.json();
  return {ok: res.ok, status: res.status, data};
}
async function act(action, body) {
  $("err").textContent = "";
  const r = await api("/api/" + action, body);
  if (!r.ok) $("err").textContent = (r.data.error || "Request failed") + " (" + r.status + ")";
  await load();
}
function button(label, onClick, opts = {}) {
  const b = el("button", opts.primary ? "primary" : "", label);
  b.disabled = !!opts.disabled;
  if (opts.title) b.title = opts.title;
  b.onclick = onClick;
  return b;
}
function card(app, controls) {
  const c = el("div", "card");
  const top = el("div");
  top.appendChild(el("span", "pill s-" + app.status, app.status));
  top.appendChild(el("strong", "", app.title + " at " + app.company));
  top.appendChild(el("span", "muted", "  score " + app.score));
  c.appendChild(top);
  c.appendChild(el("div", "gaps", app.missing ? "Skill gaps to be ready for: " + app.missing : "No skill gaps found"));
  const link = el("a", "", "Open posting"); link.href = app.url; link.target = "_blank"; link.rel = "noopener noreferrer";
  c.appendChild(el("div", "", "")); c.lastChild.appendChild(link);
  const details = el("details"); details.appendChild(el("summary", "", "Draft note and history"));
  const area = el("textarea"); area.value = app.draft || ""; area.readOnly = app.status === "applied" || app.status === "skipped";
  details.appendChild(area);
  const save = button("Save draft edits", () => act("draft", {job_id: app.id, draft: area.value}), {disabled: area.readOnly});
  details.appendChild(save);
  const hist = el("ul", "muted");
  for (const ev of app.events) hist.appendChild(el("li", "", ev.occurred.slice(0, 16) + "  " + ev.kind + "  " + ev.detail));
  details.appendChild(hist);
  c.appendChild(details);
  for (const b of controls(area)) c.appendChild(b);
  return c;
}
function controlsFor(app) {
  if (app.status === "queued") return (area) => [
    button("Approve this draft", () => act("approve", {job_id: app.id}), {primary: true}),
    button("Skip", () => { if (confirm("Skip " + app.title + " at " + app.company + "?")) act("skip", {job_id: app.id}); })];
  if (app.status === "approved") return (area) => {
    const auto = app.submitter === "playwright";
    const submitBtn = button("Submit application", () => {
      const preview = area.value.slice(0, 400);
      const msg = "Submit to " + app.company + " for " + app.title + "?\\n\\nThis sends the draft below, exactly as shown, through the automated browser.\\n\\n" + preview;
      if (confirm(msg)) act("submit", {job_id: app.id, draft_sha256: app.draft_sha256});
    }, {primary: true, disabled: !auto || app.auto_remaining <= 0,
        title: auto ? "Uses the automated browser; you confirm first" : "Automated submit is off. Use manual mode."});
    return [submitBtn,
      button("I submitted it myself", () => {
        if (confirm("Record that you already submitted this on the company site?")) act("manual", {job_id: app.id});
      }),
      button("Skip", () => { if (confirm("Skip this application?")) act("skip", {job_id: app.id}); })];
  };
  return () => [];
}
function render(data) {
  const apps = data.applications.map((a) => Object.assign(a, {submitter: data.submitter,
    auto_remaining: data.auto_limit - data.auto_today}));
  $("status").textContent = "Submitter: " + data.submitter + " · automated submits today " + data.auto_today + " of " + data.auto_limit;
  const groups = {queued: [], approved: [], applied: [], other: []};
  for (const a of apps) (groups[SECTIONS[a.status]] || groups.other).push(a);
  for (const key of ["queued", "approved", "applied", "other"]) {
    const box = $(key);
    box.replaceChildren();
    if (!groups[key].length) box.appendChild(el("p", "muted", "Nothing here."));
    for (const a of groups[key]) box.appendChild(card(a, controlsFor(a)));
  }
}
async function load() {
  const r = await api("/api/applications");
  if (!r.ok) { $("err").textContent = "Could not load: " + (r.data.error || r.status); return; }
  render(r.data);
}
load();
</script></body></html>
"""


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
        if length < 0 or length > MAX_BODY_BYTES:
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

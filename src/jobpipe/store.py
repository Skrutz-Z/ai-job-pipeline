"""SQLite storage: jobs, applications, attempts, runs, messages, documents, settings, audit log.

Application lifecycle (one row per job in `applications`):

  prepared ──click Submit──► submitting ──► submitted ──► confirmed
     │                          │  ▲
     │                          ▼  │ (retry, idempotent)
     ▼                     needs_attention / failed

Outcomes from email move forward only: acknowledged, replied, assessment, interview, offer,
rejected, no_response. A rejection after an interview is kept.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from .sources import Job

PREPARED = "prepared"
SUBMITTING = "submitting"
SUBMITTED = "submitted"
CONFIRMED = "confirmed"
NEEDS_ATTENTION = "needs_attention"
FAILED = "failed"
SKIPPED = "skipped"
SUBMIT_STATES = (PREPARED, NEEDS_ATTENTION, FAILED)  # states that a Submit click may claim
DONE_STATES = (SUBMITTED, CONFIRMED)

OUTCOMES = (
    "acknowledged",
    "replied",
    "assessment",
    "interview",
    "offer",
    "rejected",
    "no_response",
)
STATUSES = (PREPARED, SUBMITTING, SUBMITTED, CONFIRMED, NEEDS_ATTENTION, FAILED, SKIPPED) + OUTCOMES
RANK = {
    PREPARED: 0,
    NEEDS_ATTENTION: 0,
    FAILED: 0,
    SUBMITTING: 1,
    SKIPPED: -1,
    SUBMITTED: 2,
    CONFIRMED: 3,
    "acknowledged": 3,
    "no_response": 2,
    "replied": 4,
    "assessment": 5,
    "interview": 5,
    "offer": 6,
    "rejected": 6,
}
BUCKETS = ("queue", "check", "below", "rejected", "duplicate")
FOLLOW_UP_DAYS = 7

DEFAULT_RULES = {
    "target_roles": [
        "AI Engineer",
        "Generative AI Engineer",
        "LLM Engineer",
        "Agentic AI Engineer",
        "Applied AI Engineer",
        "Applied AI Architect",
        "AI Solutions Architect",
        "GenAI Solutions Architect",
        "RAG Engineer",
        "AI Platform Engineer",
        "Machine Learning Engineer",
        "NLP Engineer",
        "AI Consultant",
        "Enterprise AI Engineer",
        "AI Governance Engineer",
        "AI Reliability Engineer",
        "LLM Evaluation Engineer",
        "MLOps / LLMOps Engineer",
        "Knowledge Graph Engineer",
        "AI Product Engineer",
    ],
    "locations": ["Remote (US)", "Hybrid or on-site: NJ, NYC, Princeton"],
    "sponsorship_allowed": ["Confirmed", "Likely"],
    "min_score": 75,
    "daily_cap": 10,
    "excluded_companies": [],
    "excluded_keywords": [],
    "boards": {"greenhouse": [], "lever": [], "ashby": [], "workable": [], "smartrecruiters": []},
    "run_time": "08:00",
    "max_posting_age_days": 30,
    "known_sponsors": [],
    "include_unknown_sponsorship": False,
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, company TEXT, title TEXT, location TEXT, url TEXT,
    description TEXT, source TEXT, posted TEXT DEFAULT '', first_seen TEXT,
    dedupe_key TEXT, score INTEGER DEFAULT 0, breakdown TEXT DEFAULT '{}',
    notes TEXT DEFAULT '{}', rejects TEXT DEFAULT '[]', sponsorship TEXT DEFAULT 'Unknown',
    sponsorship_evidence TEXT DEFAULT '', matched TEXT DEFAULT '', missing TEXT DEFAULT '',
    bucket TEXT DEFAULT 'below', demo INTEGER DEFAULT 0, duplicate_of TEXT DEFAULT '',
    run_id INTEGER
);
CREATE INDEX IF NOT EXISTS jobs_dedupe ON jobs(dedupe_key);
CREATE TABLE IF NOT EXISTS applications (
    job_id TEXT PRIMARY KEY REFERENCES jobs(id), status TEXT NOT NULL,
    cover TEXT DEFAULT '', tailored TEXT DEFAULT '', diff TEXT DEFAULT '',
    resume_variant TEXT DEFAULT '', answers TEXT DEFAULT '[]', blocker TEXT DEFAULT '',
    step TEXT DEFAULT '', attempts INTEGER DEFAULT 0, applied_at TEXT, submitted_at TEXT,
    follow_up TEXT, confirmation TEXT DEFAULT '', final_url TEXT DEFAULT '',
    screenshot TEXT DEFAULT '', route TEXT DEFAULT '', updated TEXT, outcome TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT REFERENCES jobs(id), attempt INTEGER,
    state TEXT, step TEXT, reason TEXT DEFAULT '', started TEXT, finished TEXT,
    final_url TEXT DEFAULT '', screenshot TEXT DEFAULT '', confirmation TEXT DEFAULT '',
    resume_variant TEXT DEFAULT '', answers TEXT DEFAULT '[]', idem_key TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, started TEXT, finished TEXT, trigger TEXT,
    status TEXT, summary TEXT DEFAULT '{}', error TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, received TEXT, sender TEXT, subject TEXT,
    body TEXT, job_id TEXT, match_confidence TEXT, classification TEXT, evidence TEXT,
    reason_quote TEXT DEFAULT '', imported TEXT, UNIQUE(sender, subject, received)
);
CREATE TABLE IF NOT EXISTS documents (name TEXT PRIMARY KEY, content TEXT NOT NULL, updated TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT, occurred TEXT, kind TEXT, detail TEXT,
    actor TEXT DEFAULT 'system'
);
"""


def _today() -> str:
    return date.today().isoformat()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def dedupe_key(company: str, title: str, location: str) -> str:
    def norm(text: str) -> str:
        return "".join(ch for ch in text.lower() if ch.isalnum())

    return f"{norm(company)}|{norm(title)}|{norm(location)}"


class Store:
    def __init__(self, path: str | Path) -> None:
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.commit()
        self.conn.close()

    # rules and runtime switches -----------------------------------------------------------

    def rules(self) -> dict:
        saved = json.loads(self.get_document("rules", "{}") or "{}")
        merged = json.loads(json.dumps(DEFAULT_RULES))
        for key, value in saved.items():
            if key in merged:
                merged[key] = value
        return merged

    def save_rules(self, rules: dict) -> None:
        self.set_document("rules", json.dumps(rules))
        self.log_event(None, "rules-changed", "automation rules were changed", actor="you")

    def switch(self, key: str, default: str = "0") -> bool:
        return self.get_setting(key, default) == "1"

    def set_switch(self, key: str, value: bool) -> None:
        self.set_setting(key, "1" if value else "0")

    # jobs ------------------------------------------------------------------------------

    def job_exists(self, job_id: str) -> bool:
        return self.conn.execute("SELECT 1 FROM jobs WHERE id=?", (job_id,)).fetchone() is not None

    def find_duplicate(self, key: str) -> str | None:
        row = self.conn.execute(
            "SELECT id FROM jobs WHERE dedupe_key=? AND bucket!='duplicate' ORDER BY first_seen LIMIT 1",
            (key,),
        ).fetchone()
        return row["id"] if row else None

    def add_job(
        self,
        job: Job,
        assessment: dict,
        bucket: str,
        key: str,
        duplicate_of: str = "",
        run_id: int | None = None,
    ) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO jobs (id, company, title, location, url, description, source, posted,"
            " first_seen, dedupe_key, score, breakdown, notes, rejects, sponsorship, sponsorship_evidence,"
            " matched, missing, bucket, demo, duplicate_of, run_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                job.id,
                job.company,
                job.title,
                job.location,
                job.url,
                job.description,
                job.source,
                job.posted,
                _today(),
                key,
                assessment["total"],
                json.dumps(assessment["breakdown"]),
                json.dumps(assessment["notes"]),
                json.dumps(assessment["rejects"]),
                assessment["sponsorship"],
                assessment["sponsorship_evidence"],
                ", ".join(assessment["matched_skills"]),
                ", ".join(assessment["missing_skills"]),
                bucket,
                int(job.demo),
                duplicate_of,
                run_id,
            ),
        )

    def forget_job(self, job_id: str) -> None:
        """Remove a posting that has no application, so it can be assessed again."""
        self.conn.execute(
            "DELETE FROM jobs WHERE id=? AND id NOT IN (SELECT job_id FROM applications)", (job_id,)
        )

    def list_jobs(self, bucket: str | None = None) -> list[sqlite3.Row]:
        sql = JOB_SELECT
        params: tuple = ()
        if bucket:
            sql += " WHERE j.bucket=?"
            params = (bucket,)
        return self.conn.execute(
            sql + " ORDER BY j.score DESC, j.first_seen DESC", params
        ).fetchall()

    def get_job(self, job_id: str) -> sqlite3.Row | None:
        return self.conn.execute(JOB_SELECT + " WHERE j.id=?", (job_id,)).fetchone()

    # applications ----------------------------------------------------------------------

    def create_application(
        self,
        job_id: str,
        status: str,
        cover: str,
        tailored: str,
        diff: str,
        resume_variant: str,
        answers: list,
        blocker: str,
        route: str,
    ) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO applications (job_id, status, cover, tailored, diff, resume_variant,"
            " answers, blocker, route, updated) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                job_id,
                status,
                cover,
                tailored,
                diff,
                resume_variant,
                json.dumps(answers),
                blocker,
                route,
                _today(),
            ),
        )
        self.log_event(
            job_id,
            "prepared" if status == PREPARED else "needs-attention",
            blocker or "prepared for submission",
        )
        self.conn.commit()

    def applications(self) -> list[sqlite3.Row]:
        return self.conn.execute(APP_SELECT + " ORDER BY a.updated DESC, j.score DESC").fetchall()

    def get_application(self, job_id: str) -> sqlite3.Row | None:
        return self.conn.execute(APP_SELECT + " WHERE j.id=?", (job_id,)).fetchone()

    def by_status(self, *statuses: str) -> list[sqlite3.Row]:
        marks = ",".join("?" * len(statuses))
        return self.conn.execute(
            APP_SELECT + f" WHERE a.status IN ({marks}) ORDER BY j.score DESC", statuses
        ).fetchall()

    def claim_for_submit(self, job_id: str) -> int | None:
        """Atomically move an application to 'submitting'. Returns the attempt number, or None
        when it is already submitting or submitted (a duplicate click), so nothing is sent twice."""
        cur = self.conn.execute(
            "UPDATE applications SET status=?, step='queued', attempts=attempts+1, blocker='', updated=?"
            " WHERE job_id=? AND status IN (?,?,?)",
            (SUBMITTING, _today(), job_id, *SUBMIT_STATES),
        )
        if cur.rowcount != 1:
            self.conn.commit()
            return None
        attempt = self.conn.execute(
            "SELECT attempts FROM applications WHERE job_id=?", (job_id,)
        ).fetchone()["attempts"]
        app = self.get_application(job_id)
        self.conn.execute(
            "INSERT INTO attempts (job_id, attempt, state, step, started, resume_variant, answers, idem_key)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (
                job_id,
                attempt,
                SUBMITTING,
                "queued",
                _now(),
                app["resume_variant"],
                app["answers"],
                f"{job_id}#{attempt}",
            ),
        )
        self.log_event(job_id, "submit-started", f"attempt {attempt} started", actor="you")
        self.conn.commit()
        return attempt

    def set_step(self, job_id: str, step: str) -> None:
        self.conn.execute(
            "UPDATE applications SET step=?, updated=? WHERE job_id=?", (step, _now(), job_id)
        )
        self.conn.execute(
            "UPDATE attempts SET step=? WHERE job_id=? AND attempt=(SELECT attempts FROM applications WHERE job_id=?)",
            (step, job_id, job_id),
        )
        self.conn.commit()

    def finish_submit(
        self,
        job_id: str,
        state: str,
        reason: str = "",
        confirmation: str = "",
        final_url: str = "",
        screenshot: str = "",
    ) -> None:
        if state not in (SUBMITTED, CONFIRMED, NEEDS_ATTENTION, FAILED):
            raise ValueError(f"bad final state {state!r}")
        now = _now()
        today = _today()
        follow = (date.today() + timedelta(days=FOLLOW_UP_DAYS)).isoformat()
        if state in DONE_STATES:
            self.conn.execute(
                "UPDATE applications SET status=?, blocker='', step='done', confirmation=?, final_url=?,"
                " screenshot=?, applied_at=?, submitted_at=?, follow_up=?, updated=? WHERE job_id=?",
                (state, confirmation, final_url, screenshot, today, now, follow, today, job_id),
            )
        else:
            self.conn.execute(
                # The step is kept as-is so the dashboard shows where the application stopped.
                "UPDATE applications SET status=?, blocker=?, final_url=?, screenshot=?, updated=?"
                " WHERE job_id=?",
                (
                    state,
                    reason,
                    final_url,
                    screenshot,
                    today,
                    job_id,
                ),
            )
        self.conn.execute(
            "UPDATE attempts SET state=?, step=?, reason=?, finished=?, final_url=?, screenshot=?,"
            " confirmation=? WHERE job_id=? AND attempt=(SELECT attempts FROM applications WHERE job_id=?)",
            (
                state,
                "done" if state in DONE_STATES else "stopped",
                reason,
                now,
                final_url,
                screenshot,
                confirmation,
                job_id,
                job_id,
            ),
        )
        kind = {
            SUBMITTED: "submitted",
            CONFIRMED: "confirmed",
            NEEDS_ATTENTION: "needs-attention",
            FAILED: "failed",
        }[state]
        self.log_event(job_id, kind, reason or confirmation or "submitted", actor="automation")
        self.conn.commit()

    def reprepare(self, job_id: str, answers: list, blocker: str) -> None:
        """Re-plan a blocked application after you answered its questions."""
        status = NEEDS_ATTENTION if blocker else PREPARED
        self.conn.execute(
            "UPDATE applications SET answers=?, blocker=?, status=?, step='', updated=? "
            "WHERE job_id=? AND status IN (?,?)",
            (json.dumps(answers), blocker, status, _today(), job_id, NEEDS_ATTENTION, FAILED),
        )
        self.log_event(
            job_id, "re-planned", blocker or "all questions answered; ready to submit", actor="you"
        )
        self.conn.commit()

    def skip(self, job_id: str, detail: str, actor: str = "you") -> None:
        self.conn.execute(
            "UPDATE applications SET status=?, updated=? WHERE job_id=? AND status IN (?,?,?)",
            (SKIPPED, _today(), job_id, *SUBMIT_STATES),
        )
        self.log_event(job_id, "skipped", detail, actor=actor)
        self.conn.commit()

    def update_draft(self, job_id: str, cover: str) -> bool:
        cur = self.conn.execute(
            "UPDATE applications SET cover=?, updated=? WHERE job_id=? AND status IN (?,?,?)",
            (cover, _today(), job_id, *SUBMIT_STATES),
        )
        self.log_event(job_id, "edited", "cover note edited before submission", actor="you")
        self.conn.commit()
        return cur.rowcount == 1

    def set_outcome(self, job_id: str, outcome: str, detail: str, actor: str = "email") -> bool:
        """Move forward only. Notes that do not move the status are kept in the log."""
        row = self.conn.execute(
            "SELECT status FROM applications WHERE job_id=?", (job_id,)
        ).fetchone()
        if row is None or outcome not in RANK or RANK[outcome] <= RANK.get(row["status"], 0):
            self.log_event(job_id, f"note:{outcome}", detail, actor=actor)
            self.conn.commit()
            return False
        self.conn.execute(
            "UPDATE applications SET status=?, outcome=?, updated=? WHERE job_id=?",
            (outcome, outcome, _today(), job_id),
        )
        self.log_event(job_id, outcome, detail, actor=actor)
        self.conn.commit()
        return True

    def follow_ups_due(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            APP_SELECT + " WHERE a.status IN (?,?) AND a.follow_up<=? AND a.follow_up!=''",
            (SUBMITTED, CONFIRMED, _today()),
        ).fetchall()

    def count_submitted_today(self) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM applications WHERE submitted_at=? AND status IN (?,?)",
            (_today(), SUBMITTED, CONFIRMED),
        ).fetchone()
        return int(row["n"]) + int(
            self.conn.execute(
                "SELECT COUNT(*) AS n FROM applications WHERE status IN ('submitting') AND submitted_at=?",
                (_today(),),
            ).fetchone()["n"]
        )

    def open_applications(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT j.id, j.company, j.title, a.status FROM applications a JOIN jobs j ON j.id=a.job_id"
            " WHERE a.status IN (?,?,?,?,?,?)",
            (SUBMITTED, CONFIRMED, "acknowledged", "replied", "assessment", "interview"),
        ).fetchall()

    def events_for(self, job_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT occurred, kind, detail, actor FROM events WHERE job_id=? ORDER BY id DESC LIMIT 80",
            (job_id,),
        ).fetchall()

    def attempts_for(self, job_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM attempts WHERE job_id=? ORDER BY attempt DESC", (job_id,)
        ).fetchall()

    def audit(self, limit: int = 200) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT e.occurred, e.kind, e.detail, e.actor, j.company, j.title FROM events e"
            " LEFT JOIN jobs j ON j.id=e.job_id ORDER BY e.id DESC LIMIT ?",
            (limit,),
        ).fetchall()

    def log_event(self, job_id: str | None, kind: str, detail: str, actor: str = "system") -> None:
        self.conn.execute(
            "INSERT INTO events (job_id, occurred, kind, detail, actor) VALUES (?,?,?,?,?)",
            (job_id, _now(), kind, detail, actor),
        )

    # runs ------------------------------------------------------------------------------

    def start_run(self, trigger: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO runs (started, trigger, status) VALUES (?,?,?)",
            (_now(), trigger, "running"),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def finish_run(self, run_id: int, status: str, summary: dict, error: str = "") -> None:
        self.conn.execute(
            "UPDATE runs SET finished=?, status=?, summary=?, error=? WHERE id=?",
            (_now(), status, json.dumps(summary), error, run_id),
        )
        self.conn.commit()

    def runs(self, limit: int = 20) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

    def last_run(self) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()

    # messages --------------------------------------------------------------------------

    def add_message(
        self,
        received: str,
        sender: str,
        subject: str,
        body: str,
        job_id: str | None,
        confidence: str,
        classification: str,
        evidence: str,
        reason_quote: str,
    ) -> bool:
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO messages (received, sender, subject, body, job_id, match_confidence,"
            " classification, evidence, reason_quote, imported) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                received,
                sender,
                subject,
                body[:20000],
                job_id,
                confidence,
                classification,
                evidence,
                reason_quote,
                _now(),
            ),
        )
        self.conn.commit()
        return cur.rowcount == 1

    def messages(self, job_id: str | None = None, limit: int = 100) -> list[sqlite3.Row]:
        if job_id:
            return self.conn.execute(
                "SELECT * FROM messages WHERE job_id=? ORDER BY id DESC", (job_id,)
            ).fetchall()
        return self.conn.execute(
            "SELECT * FROM messages ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()

    # documents and settings ------------------------------------------------------------

    def get_document(self, name: str, default: str = "") -> str:
        row = self.conn.execute("SELECT content FROM documents WHERE name=?", (name,)).fetchone()
        return row["content"] if row else default

    def set_document(self, name: str, content: str) -> None:
        self.conn.execute(
            "INSERT INTO documents (name, content, updated) VALUES (?,?,?) "
            "ON CONFLICT(name) DO UPDATE SET content=excluded.content, updated=excluded.updated",
            (name, content, _now()),
        )
        self.conn.commit()

    def get_setting(self, key: str, default: str = "") -> str:
        row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self.conn.commit()

    # demo ------------------------------------------------------------------------------

    def delete_demo(self) -> int:
        ids = [r["id"] for r in self.conn.execute("SELECT id FROM jobs WHERE demo=1")]
        for job_id in ids:
            self.conn.execute("DELETE FROM attempts WHERE job_id=?", (job_id,))
            self.conn.execute("DELETE FROM events WHERE job_id=?", (job_id,))
            self.conn.execute("DELETE FROM messages WHERE job_id=?", (job_id,))
            self.conn.execute("DELETE FROM applications WHERE job_id=?", (job_id,))
            self.conn.execute("DELETE FROM jobs WHERE id=?", (job_id,))
        self.conn.execute("DELETE FROM runs WHERE trigger='demo'")
        self.conn.commit()
        return len(ids)


JOB_SELECT = (
    "SELECT j.*, a.status AS status, a.cover, a.tailored, a.diff, a.answers, a.resume_variant,"
    " a.blocker, a.step, a.attempts, a.applied_at, a.submitted_at, a.follow_up, a.confirmation,"
    " a.final_url, a.screenshot, a.route, a.outcome FROM jobs j LEFT JOIN applications a ON a.job_id=j.id"
)
APP_SELECT = (
    "SELECT j.id, j.company, j.title, j.location, j.url, j.score, j.breakdown, j.notes, j.source,"
    " j.demo, j.sponsorship, j.sponsorship_evidence, j.matched, j.missing, j.description,"
    " a.status, a.cover, a.tailored, a.diff, a.answers, a.resume_variant, a.blocker, a.step,"
    " a.attempts, a.applied_at, a.submitted_at, a.follow_up, a.confirmation, a.final_url,"
    " a.screenshot, a.route, a.outcome, a.updated FROM applications a JOIN jobs j ON j.id=a.job_id"
)

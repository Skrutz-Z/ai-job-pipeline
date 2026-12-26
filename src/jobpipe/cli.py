"""Command line.

jobpipe run --config config.json             fetch, score, queue today's drafts
jobpipe queue                                 show drafts waiting for approval
jobpipe approve <job-id> [<job-id> ...]       approve drafts (you still submit them)
jobpipe applied <job-id>                      record that you submitted an application
jobpipe inbox <mbox-file>                     update statuses from replies
jobpipe report --out dashboard.html           build the dashboard
jobpipe why <job-id>                          rejection notes and skill gaps for one job
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .dashboard import build_dashboard
from .inbox import process_mbox
from .pipeline import run_daily
from .profile import Profile
from .sources import fetch_company_boards, load_local_jobs
from .store import Store


def _load_config(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jobpipe")
    parser.add_argument("--db", default="jobpipe.db", help="SQLite file (default jobpipe.db)")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="fetch jobs and queue drafts")
    run.add_argument("--config", required=True)
    run.add_argument("--from-file", help="use a local JSON job file instead of the job boards")

    sub.add_parser("queue", help="list drafts waiting for approval")
    approve = sub.add_parser("approve", help="approve queued drafts")
    approve.add_argument("job_ids", nargs="+")
    applied = sub.add_parser("applied", help="record a submitted application")
    applied.add_argument("job_id")
    inbox = sub.add_parser("inbox", help="update statuses from an mbox export")
    inbox.add_argument("mbox")
    report = sub.add_parser("report", help="write the HTML dashboard")
    report.add_argument("--out", default="dashboard.html")
    why = sub.add_parser("why", help="rejection notes and skill gaps")
    why.add_argument("job_id")
    serve = sub.add_parser("serve", help="open the review-and-submit dashboard on localhost")
    serve.add_argument("--config", default="config.json")
    serve.add_argument("--port", type=int, default=8766)
    serve.add_argument("--submitter", choices=["manual", "playwright"], default="manual")

    args = parser.parse_args(argv)
    store = Store(args.db)
    try:
        if args.command == "run":
            config = _load_config(args.config)
            profile = Profile.load(config["profile"])
            if args.from_file:
                jobs, errors = load_local_jobs(args.from_file), []
            else:
                jobs, errors = fetch_company_boards(
                    config.get("greenhouse", []), config.get("lever", [])
                )
            result = run_daily(
                store,
                profile,
                jobs,
                config.get("min_score", 10),
                config.get("max_queue_per_day", 10),
                errors,
            )
            print(
                f"fetched {result.fetched}, new {result.new}, queued {result.queued}, "
                f"excluded {result.excluded}, below threshold {result.below_threshold}"
            )
            for error in result.errors:
                print(f"board error: {error}", file=sys.stderr)
        elif args.command == "queue":
            for row in store.queued():
                print(f"{row['id']}  score {row['score']}  {row['title']} at {row['company']}")
                print(f"    {row['url']}")
        elif args.command == "approve":
            for job_id in args.job_ids:
                store.set_status(job_id, "approved", "approved by you")
                print(f"approved {job_id}")
        elif args.command == "applied":
            store.set_status(args.job_id, "applied", "you submitted this application")
            print(f"recorded applied: {args.job_id}")
        elif args.command == "inbox":
            summary = process_mbox(store, args.mbox)
            print(json.dumps(summary))
        elif args.command == "report":
            Path(args.out).write_text(build_dashboard(store), encoding="utf-8")
            print(f"wrote {args.out}")
        elif args.command == "serve":
            from .app import Controller, make_app_server
            from .submit import ManualSubmitter, PlaywrightSubmitter

            config = _load_config(args.config) if Path(args.config).exists() else {}
            contact = (
                Profile.load(config["profile"]).contact
                if config.get("profile") and Path(config["profile"]).exists()
                else {}
            )
            submitter = (
                PlaywrightSubmitter() if args.submitter == "playwright" else ManualSubmitter()
            )
            controller = Controller(
                store, submitter, contact, config.get("max_auto_submit_per_day", 5)
            )
            server = make_app_server(controller, port=args.port)
            print(
                f"Review dashboard: http://127.0.0.1:{args.port}/  (submitter: {submitter.name}, Ctrl+C to stop)"
            )
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                server.server_close()
        elif args.command == "why":
            job = store.get_job(args.job_id)
            if job is None:
                print("unknown job id", file=sys.stderr)
                return 1
            print(f"{job['title']} at {job['company']} · status {job['status']}")
            print(f"skill gaps: {job['missing'] or 'none found'}")
            for event in store.events_for(args.job_id):
                print(f"  {event['occurred'][:16]} {event['kind']}: {event['detail']}")
    finally:
        store.close()
    return 0

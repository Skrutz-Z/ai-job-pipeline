"""Command line entry points. `jobpipe serve` starts the dashboard, the submission worker and the
daily scheduler together, in one process bound to localhost."""

from __future__ import annotations

import argparse
import os
import sys

from .app import Controller, make_app_server
from .demo import seed_demo
from .service import Automation
from .sources import fetch_boards
from .store import Store


def build(
    db: str,
    resume_dir: str = "resumes",
    screenshots: str = "screenshots",
    demo_delay: float = 0.6,
    headless: bool = True,
    start_threads: bool = True,
) -> tuple[Store, Automation, Controller]:
    store = Store(db)
    automation = Automation(
        store,
        fetch=fetch_boards,
        resume_dir=resume_dir,
        screenshots=screenshots,
        demo_delay=demo_delay,
        headless=headless,
        start_threads=start_threads,
    )
    return store, automation, Controller(store, automation, resume_dir=resume_dir)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jobpipe", description=__doc__)
    parser.add_argument(
        "--db", default=os.environ.get("JOBPIPE_DB", "jobpipe.db"), help="SQLite database file"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve", help="start dashboard, submission worker and daily scheduler")
    serve.add_argument("--port", type=int, default=int(os.environ.get("JOBPIPE_PORT", "8766")))
    serve.add_argument("--demo", action="store_true", help="load the labelled demo data first")
    serve.add_argument(
        "--visible-browser", action="store_true", help="show the browser route window"
    )
    serve.add_argument(
        "--demo-delay",
        type=float,
        default=float(os.environ.get("JOBPIPE_DEMO_DELAY", "1.2")),
        help="seconds per simulated demo step",
    )
    sub.add_parser("run", help="run one discovery and preparation pass now")
    sub.add_parser("demo", help="load the labelled demo data (fictional postings)")
    args = parser.parse_args(argv)

    if args.cmd == "serve":
        store, automation, controller = build(
            args.db, headless=not args.visible_browser, demo_delay=args.demo_delay
        )
        if args.demo:
            automation.demo_run()
        server = make_app_server(controller, port=args.port)
        url = f"http://127.0.0.1:{args.port}/"
        print(f"JobPipe dashboard: {url}", flush=True)
        print("Worker and scheduler are running in this process. Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
            store.close()
        return 0
    if args.cmd == "run":
        store, automation, _ = build(args.db, start_threads=False)
        automation._do_run("cli")  # noqa: SLF001 - synchronous one-off run
        last = store.last_run()
        print(dict(last) if last else "no run recorded")
        store.close()
        return 0
    if args.cmd == "demo":
        store, _, _ = build(args.db, start_threads=False)
        print(seed_demo(store, rules=store.rules()))
        store.close()
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())

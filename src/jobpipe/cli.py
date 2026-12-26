"""Command line entry points. `jobpipe serve` starts the dashboard, the submission worker and the
daily scheduler together, in one process bound to localhost."""

from __future__ import annotations

import argparse
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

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


def _port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def stop_previous(token_file: Path, port: int, wait_s: float = 15.0) -> bool:
    """Ask a JobPipe server already running on this port to stop, using the token it wrote.
    Only a server that this machine started can be stopped this way. Returns True if one stopped."""
    if not _port_open(port):
        return False
    try:
        token = token_file.read_text(encoding="utf-8").strip()
    except OSError:
        token = ""
    if token:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/shutdown",
            data=b"{}",
            method="POST",
            headers={"x-dashboard-token": token, "content-type": "application/json"},
        )
        try:
            urllib.request.urlopen(req, timeout=5).read()
        except (urllib.error.URLError, OSError):
            pass
    deadline = time.time() + wait_s
    while time.time() < deadline and _port_open(port):
        time.sleep(0.5)
    if _port_open(port):
        raise SystemExit(
            f"Port {port} is in use by another program. Stop it, then start JobPipe again."
        )
    return True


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
        token_file = Path(args.db).with_suffix(".token")
        stop_previous(token_file, args.port)
        store, automation, controller = build(
            args.db, headless=not args.visible_browser, demo_delay=args.demo_delay
        )
        if args.demo:
            automation.demo_run()
        server = make_app_server(controller, port=args.port)
        token_file.write_text(server.token, encoding="utf-8")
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
            try:
                if token_file.read_text(encoding="utf-8") == server.token:
                    token_file.write_text("", encoding="utf-8")
            except OSError:
                pass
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

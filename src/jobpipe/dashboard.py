"""Static HTML dashboard: funnel, per-application status, timeline, and rejection notes."""

from __future__ import annotations

import html
from datetime import date, timedelta

from .store import Store

NO_RESPONSE_DAYS = 14
FUNNEL = ["applied", "acknowledged", "replied", "interview", "offer"]


def _e(value) -> str:
    return html.escape(str(value if value is not None else ""))


def build_dashboard(store: Store) -> str:
    apps = [dict(row) for row in store.applications()]
    today = date.today()
    for app in apps:
        applied = app.get("applied_on")
        if (
            app["status"] == "applied"
            and applied
            and (today - date.fromisoformat(applied) >= timedelta(days=NO_RESPONSE_DAYS))
        ):
            app["status"] = "no_response"

    counts = {}
    for app in apps:
        counts[app["status"]] = counts.get(app["status"], 0) + 1
    # A stage counts every application that reached it or any later stage. Rejected counts
    # only as applied, because the email does not tell us which stage it came after.
    later = {
        "applied": {
            "applied",
            "acknowledged",
            "replied",
            "interview",
            "offer",
            "rejected",
            "no_response",
        },
        "acknowledged": {"acknowledged", "replied", "interview", "offer"},
        "replied": {"replied", "interview", "offer"},
        "interview": {"interview", "offer"},
        "offer": {"offer"},
    }
    reached = {stage: sum(1 for a in apps if a["status"] in later[stage]) for stage in FUNNEL}

    summary = "".join(
        f"<div class='kpi'><b>{_e(v)}</b><span>{_e(k)}</span></div>"
        for k, v in sorted(counts.items())
    )
    funnel = "".join(f"<li>{_e(stage)}: {_e(reached[stage])}</li>" for stage in FUNNEL)

    rows = []
    for app in apps:
        events = store.events_for(app["id"])
        timeline = (
            "".join(
                f"<li><span class='muted'>{_e(ev['occurred'][:16])}</span> <b>{_e(ev['kind'])}</b> {_e(ev['detail'])}</li>"
                for ev in events
            )
            or "<li class='muted'>No events yet.</li>"
        )
        rows.append(
            f"<details class='app'><summary><span class='st st-{_e(app['status'])}'>{_e(app['status'])}</span> "
            f"<b>{_e(app['title'])}</b> at {_e(app['company'])} <span class='muted'>score {_e(app['score'])}</span></summary>"
            f"<p><a href='{_e(app['url'])}'>Posting</a> · applied {_e(app.get('applied_on') or '-')} · "
            f"gaps: {_e(app.get('missing') or 'none')}</p>"
            f"<h4>Timeline</h4><ul>{timeline}</ul>"
            f"<h4>Draft note</h4><pre>{_e(app.get('draft'))}</pre></details>"
        )

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Job pipeline dashboard</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#1b1b1b}}
.kpis{{display:flex;gap:.6rem;flex-wrap:wrap}} .kpi{{border:1px solid #ddd;border-radius:8px;padding:.6rem 1rem;min-width:110px}}
.kpi b{{font-size:1.5rem;display:block}} .muted{{color:#666;font-size:.9rem}}
.app{{border:1px solid #ddd;border-radius:8px;padding:.7rem 1rem;margin:.6rem 0}}
.st{{font-size:.8rem;padding:.15rem .5rem;border-radius:999px;background:#eef;margin-right:.4rem}}
.st-rejected{{background:#fdd}} .st-interview,.st-offer{{background:#dfd}} .st-no_response{{background:#eee}}
pre{{background:#f6f6f6;padding:.6rem;white-space:pre-wrap}}
</style></head><body>
<h1>Job pipeline</h1>
<p class="muted">Generated {_e(today.isoformat())}. Counts reflect what your approved applications have reached so far.</p>
<div class="kpis">{summary or "<span class='muted'>No applications yet.</span>"}</div>
<h2>Funnel</h2><ul>{funnel}</ul>
<h2>Applications</h2>{"".join(rows) or "<p class='muted'>Nothing applied yet.</p>"}
</body></html>"""

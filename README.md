# jobpipe: a daily AI job search pipeline

`jobpipe` finds AI engineering, ML and agentic-AI postings every day, scores them against your
profile, drafts a cover note from your real projects, and waits for your approval. You submit
approved applications yourself. After that, it reads replies from an exported mailbox and
shows where each application stands on a dashboard.

> **Why it does not submit applications by itself.** Applications go out under your name.
> Forms ask about work authorization, salary and experience, and an automated answer that is
> wrong is hard to take back. Many job sites also prohibit automated submission. This tool
> does the repetitive work and leaves the final click to you.

## Review and submit from the dashboard

Start the dashboard and keep it open:

```bash
jobpipe --db demo.db serve --port 8766          # manual submit mode (default)
# open http://127.0.0.1:8766/
```

Every application moves through the same human steps, all done in the dashboard:

1. **Review.** Each queued draft is shown with the posting link, skill gaps and history. Edit the
   draft if you like. Any edit sends it back for approval.
2. **Approve.** Nothing can be submitted before you approve the exact draft.
3. **Submit.** Choose one of two routes, one application at a time:
   - **I submitted it myself:** you submit on the company site, then click this to record it.
   - **Submit application (automated):** only in `--submitter playwright` mode. You see the
     draft and a confirmation prompt, then a browser fills the Greenhouse or Lever form from
     `contact` in `profile.json` and submits it. If any required field is empty or unknown, it
     stops and saves a screenshot. Nothing is submitted in that case.

The server enforces these rules whatever the page does:

- Only requests from `127.0.0.1` or `localhost`, with a per-run token, are accepted.
- An automated submit needs the SHA-256 of the exact draft you reviewed. A changed draft is refused.
- There is no "submit all". Automated submits are capped per day (`max_auto_submit_per_day`,
  default 5).
- A failed automated submit is marked `submit_failed` and is never retried automatically.

The Playwright mode is untested against live sites. The field selectors in `submit.py` (`FIELD_MAP`)
are my best reading of the standard Greenhouse and Lever forms, and they need checking on the first
real application. Install it with `pip install playwright && playwright install chromium`.
Many job sites ban automated submission, so use the manual route for those.

## High-level architecture

```
  job boards (Greenhouse, Lever)          profile.json (your real projects and skills)
          │                                          │
          ▼                                          ▼
  ┌──────────────┐   score, exclude,   ┌──────────────────────────┐
  │ 1. Fetch     │ ──────────────────▶ │ 2. Score and queue       │
  └──────────────┘   de-duplicate      │   draft note from facts  │
                                       └────────────┬─────────────┘
                                                    ▼
                                       ┌──────────────────────────┐
                                       │ 3. Dashboard (localhost) │  you approve, edit and submit
                                       └────────────┬─────────────┘
                                                    ▼  manual, or one click with the browser
                                       ┌──────────────────────────┐
  mailbox export (mbox) ─────────────▶ │ 4. Inbox classifier      │  replies, interviews, rejections
                                       └────────────┬─────────────┘  + the sentence that matched
                                                    ▼
                                       ┌──────────────────────────┐
                                       │ 5. SQLite store          │  jobs · applications · events
                                       └────────────┬─────────────┘
                                                    ▼
                                       dashboard.html (funnel, timeline, gaps, rejection notes)
```

Module detail: `src/jobpipe/` with `sources.py`, `scoring.py`, `profile.py`, `pipeline.py`,
`inbox.py`, `store.py`, `dashboard.py` and `cli.py`.

## How it works

1. **Fetch.** Public job-board APIs for the companies you list: Greenhouse and Lever. A local
   JSON file can stand in for testing.
2. **Score.** Each posting gets a score from terms like "AI engineer", "RAG", "agentic" and
   "LLM". Title matches count more than description matches. Postings with words like
   "intern", "director" or "sales" are excluded. Skills in the posting that are missing from your
   profile are listed as gaps.
3. **Draft.** The cover note uses only the title, headline and projects in `profile.json`, picking
   the projects whose tags appear in the posting. It never claims a skill you have not listed.
4. **Approve.** `jobpipe queue` shows the day's drafts. `jobpipe approve <id>` marks the ones you
   want. Nothing is sent.
5. **Track.** `jobpipe applied <id>` records a submission. `jobpipe inbox <mbox>` reads a mailbox
   export and moves applications forward, never backward. Each change is logged with the sentence
   that triggered it.
6. **Explain.** For a rejection, `jobpipe why <id>` lists the likely reasons, each with its
   sentence. Most rejection emails give no real reason, so these are hints, not facts. The
   skill gaps show what the posting wanted that your profile does not include.
7. **Report.** `jobpipe report` writes `dashboard.html`: counts by status, a funnel, a timeline
   for each application, and no-response flags after 14 days.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"

cp examples/profile.example.json profile.json        # edit with your real facts
cp examples/config.example.json config.json          # add the board slugs you care about

jobpipe run --config config.json                     # daily: fetch, score, queue drafts
jobpipe serve                                        # review, approve and submit in the browser
jobpipe queue                                        # review today's drafts
jobpipe approve <job-id>                             # approve the ones you like
# ...submit on the company site, then:
jobpipe applied <job-id>

jobpipe inbox ~/Downloads/inbox.mbox                 # after exporting your mail (Takeout gives mbox)
jobpipe report --out dashboard.html && open dashboard.html
jobpipe why <job-id>                                 # rejection hints and skill gaps
```

Try it with no network access:

```bash
jobpipe --db demo.db run --config examples/config.example.json --from-file examples/fixture_jobs.json
```

### Run it every day

Add a daily entry for `jobpipe run`, for example with cron:

```
30 8 * * *  cd /path/to/ai-job-pipeline && .venv/bin/jobpipe run --config config.json >> run.log 2>&1
```

The run only queues drafts. It never submits, so a missed day costs nothing.

## Limits

- **Board coverage.** Only the Greenhouse and Lever boards you list in `config.json`. Many
  companies use other systems, and LinkedIn and Indeed are not supported.
- **Reply detection.** Keyword rules. They can miss unusual wording, and a reply that arrives
  from a different domain than the company's may not match. Check the dashboard.
- **Rejection reasons.** Hints from keywords, not explanations from the company.
- **Matching.** Keyword based. It finds the terms you wrote in your profile, not similar ideas.
- **Mail access.** Only an mbox file you export yourself. The tool holds no mail credentials.
- **Testing.** The job-board code is tested on fixture payloads. It has not been run against live
  Greenhouse or Lever in this environment.

## Development

```bash
ruff check src tests && ruff format --check src tests
pytest -q
```

## License

MIT. See [LICENSE](LICENSE).

# ai-job-pipeline (JobPipe)

A local command center that finds AI and LLM engineering roles every day, filters and scores them against rules you set once, prepares truthful application packets, and submits them from the dashboard when you click **Submit**. One blocked application never stops the others.

![Overview](docs/screenshots/desktop-overview.png)

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
jobpipe serve --demo          # opens on http://127.0.0.1:8766/ (on Windows, double-click start.bat)
```

`--demo` loads a clearly labelled demo run (fictional companies, DEMO badges). Demo submissions are simulated and send nothing. Remove the demo in **Settings → Clear demo data**.

One process runs everything: the dashboard, the API, the submission worker and the daily scheduler. It binds to 127.0.0.1 only.

## How it works

1. **Rules, once.** In **Automation**, set your target roles, locations, minimum score (default 75), daily cap (default 10), allowed sponsorship (Confirmed or Likely), excluded companies and keywords, company boards and run time. In **Resume & Profile**, set your resume, profile and answer bank.
2. **Daily run.** When automation is on, the scheduler runs discovery at your run time (or use **Run now**). Sources are the public Greenhouse, Lever, Ashby, Workable and SmartRecruiters board APIs, plus single-posting import by link. Board fetches retry with backoff, and a failed board is reported without stopping the run.
3. **Filter and score.** Duplicates (same company, title and location) are dropped. Hard rejects are shown with reasons: internship, contract, part-time, clearance, US-citizen-only, no sponsorship, leadership role, wrong title, outside the US, on-site outside NJ or NYC, or older than 30 days. Everything else gets a score from 0 to 100 (skills 30, title 25, seniority 15, location 10, sponsorship 10, recency 10). Sponsorship is classified as Confirmed, Likely, Unknown or No, with the sentence that supports it. Unknown is listed but never prepared.
4. **Prepare.** Each qualifying posting gets a tailored resume variant (reordered only, with a diff against your base resume), a short cover note built from your profile, and the answers that will be submitted. Work authorization is always: *"I am authorized to work in the US, and I will require H-1B sponsorship now or in the future."*
5. **Ready to submit.** Click **Submit**, **Submit selected** or **Submit all ready**. That click is the approval. The worker completes each application on the company site, one at a time, with live progress: Queued → Opening application → Filling form → Uploading resume → Submitting → Submitted / confirmed. Confirmation text, time, final URL, screenshot, resume variant and answers are stored.
6. **Exceptions.** A login or CAPTCHA page, an unknown required question, a missing resume, a platform with no automated route, or a submit click with no confirmation pauses only that application. It appears in **Exceptions** with the exact blocker and its packet. Nothing is bypassed.
7. **Outcomes.** Imported emails (.eml or .mbox) are matched to an application by company, sender domain and title, classified (acknowledged, reply, assessment, interview, offer, rejection), and move the status forward only. A rejection shows the employer's stated reason when they gave one. Otherwise it shows inferences, each labelled as an inference with a confidence level and the evidence it rests on.

**Guardrails:** pause, emergency stop, daily cap, duplicate blocking (an atomic claim means a second click cannot send twice), and no invented facts. The audit log records every action, and run history records every pass.

## Automated submission routes

| Postings | Route |
|---|---|
| DEMO postings | Simulated, nothing sent |
| Greenhouse, Lever | Browser route (Playwright), when turned on in Automation. Install with `pip install playwright && playwright install chromium` |
| LinkedIn, Indeed, everything else | Not automated. Prepared as an exception with the packet |

The browser route was written for the standard Greenhouse and Lever form layouts and has not been run against live job sites. Watch the first real submission (`jobpipe serve --visible-browser`).

## Tests

```bash
pytest -q        # 27 tests: rules, scoring, sponsorship, dedupe, tailoring, upload validation,
                 # submit states, duplicate blocking, pause and stop, retries, email matching, server auth
ruff check src tests
```

## Data and privacy

Your profile, resume, answers and database stay on your machine. `*.db`, `resumes/`, `screenshots/`, `.env`, `profile.json` and `*.mbox` are gitignored. Settings are in `.env.example`.

## Screenshots

See `docs/screenshots/` for the desktop and mobile views, including live submission progress and the exceptions queue (demo data).

## License

MIT

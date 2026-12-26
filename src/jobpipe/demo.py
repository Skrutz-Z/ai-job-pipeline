"""Labelled demo data: a demo discovery run, and demo outcomes, so every view has live content.

Every company and posting here is fictional. Demo rows carry demo=1, show a DEMO badge, and can be
removed in one click. Demo submissions are simulated and send nothing.
"""

from __future__ import annotations

from datetime import date, timedelta

from .outcomes import parse_message, process_message
from .pipeline import run_pipeline
from .profile import Profile
from .sources import Job
from .store import CONFIRMED, Store

DEMO_PROFILE = Profile(
    name="Demo Candidate",
    headline="Demo profile: AI engineer with RAG, agents and Python",
    skills=[
        "python",
        "fastapi",
        "rag",
        "graph rag",
        "neo4j",
        "azure",
        "pytorch",
        "evaluation",
        "agents",
        "sql",
        "rest api",
        "flask",
    ],
    projects=[],
    locations=["Princeton, NJ"],
    contact={"email": "demo@example.com", "phone": "+1 555 0100", "name": "Demo Candidate"},
)
DEMO_RESUME = """Demo Candidate
Skills: Java, Python, RAG, Neo4j, Azure, Excel

- Built a RAG question-answering service in Python with FastAPI
- Modeled entities in Neo4j for graph retrieval experiments
- Ran an evaluation harness for agent tool-use accuracy
- Maintained Java batch jobs for reporting
"""

# (key, company, title, location, days_ago_posted, description)
_SPEC = [
    (
        "sponsor-1",
        "Example Labs",
        "Senior LLM Engineer",
        "Remote - US",
        2,
        "Build RAG pipelines and agents in Python with FastAPI on Azure. Run evaluation suites for "
        "answer quality. We sponsor H-1B visas for qualified candidates.",
    ),
    (
        "sponsor-2",
        "Sample Robotics",
        "Generative AI Engineer",
        "Princeton, NJ (Hybrid)",
        4,
        "Ship generative AI features with PyTorch and Python. Work with Neo4j graph retrieval. "
        "Visa sponsorship is available for the right candidate.",
    ),
    (
        "sponsor-3",
        "Northwind Data",
        "Applied AI Engineer",
        "Remote - US",
        6,
        "Design agentic workflows and RAG services with REST API and SQL. Open to visa sponsorship "
        "for strong candidates.",
    ),
    (
        "sponsor-4",
        "Demo Health",
        "AI Engineer",
        "Jersey City, NJ (Hybrid)",
        9,
        "Graph RAG over clinical knowledge with Neo4j, Python and Azure. Evaluation and agents "
        "experience a plus. We will sponsor visas for this role.",
    ),
    (
        "unknown-1",
        "Acme Models",
        "ML Engineer, LLM Platform",
        "New York, NY (Hybrid)",
        3,
        "Build LLM serving and retrieval infrastructure in Python. Experience with PyTorch and SQL. "
        "Evaluation pipelines for model releases.",
    ),
    (
        "unknown-2",
        "Adventure Works Lab",
        "Applied AI Engineer",
        "Remote - US",
        11,
        "Prototype LLM features with Python and FastAPI. Work with product teams on agents.",
    ),
    (
        "reject-citizen",
        "Contoso Retrieval",
        "AI Engineer",
        "Remote - US",
        1,
        "RAG and agent systems in Python. Must be a US citizen or green card holder.",
    ),
    (
        "reject-intern",
        "Litware Agents",
        "LLM Engineer Intern",
        "Remote - US",
        2,
        "Summer internship building LLM prototypes in Python.",
    ),
    (
        "reject-onsite",
        "Tailspin Graph",
        "AI Engineer",
        "San Francisco, CA (On-site)",
        5,
        "Graph RAG with Neo4j and Python. Full-time, in office five days a week. We will sponsor visas.",
    ),
    (
        "reject-uk",
        "Fabrikam AI",
        "Machine Learning Engineer",
        "London, UK",
        4,
        "LLM evaluation and retrieval in Python and PyTorch. We will sponsor visas.",
    ),
    (
        "reject-nosponsor",
        "Proseware Insights",
        "Software Engineer",
        "Remote - US",
        3,
        "Python services and REST API work with some LLM features. We do not offer visa sponsorship.",
    ),
    (
        "reject-title",
        "Wingtip Analytics",
        "Data Analyst",
        "Remote - US",
        2,
        "SQL dashboards and reporting. Some Python.",
    ),
    (
        "below-old",
        "Woodgrove Systems",
        "LLM Engineer",
        "Remote - US",
        60,
        "RAG and agents in Python with Azure. Sponsorship available.",
    ),
]

DEMO_EMAILS = {
    "sponsor-3": (
        "From: talent@northwind-data.example\nSubject: Interview invitation: Applied AI Engineer\n"
        "Date: {date}\nContent-Type: text/plain\n\nHi, thanks for applying to Northwind Data. We would "
        "like to invite you to a 30-minute interview next week. Please reply with two times that work.\n"
    ),
    "sponsor-1": (
        "From: recruiting@example-labs.example\nSubject: Your application to Example Labs\n"
        "Date: {date}\nContent-Type: text/plain\n\nHi, thank you for your interest in the Senior LLM "
        "Engineer role. Unfortunately we will not be moving forward with your application. We decided "
        "to move forward with candidates whose production RAG evaluation experience was deeper.\n"
    ),
}


def demo_jobs(today: date | None = None) -> list[Job]:
    today = today or date.today()
    return [
        Job(
            id=f"demo:{key}",
            company=company,
            title=title,
            location=location,
            url=f"https://example.com/demo/{key}",
            description=description,
            source="demo",
            posted=(today - timedelta(days=days)).isoformat(),
            demo=True,
        )
        for key, company, title, location, days, description in _SPEC
    ]


def seed_demo(
    store: Store, rules: dict | None = None, today: date | None = None, run_id=None
) -> dict:
    """Run discovery on the demo postings, then record a little history: two confirmed
    applications with outcome emails. Prepared demo applications stay ready for you to submit."""
    today = today or date.today()
    if store.job_exists("demo:sponsor-1"):
        return {"already_seeded": True}
    report = run_pipeline(
        store,
        DEMO_PROFILE,
        demo_jobs(today),
        base_resume=DEMO_RESUME,
        rules=rules or store.rules(),
        browser_route=False,
        today=today,
        run_id=run_id,
    )
    for key, days_ago in (("sponsor-1", 3), ("sponsor-3", 6)):
        job_id = f"demo:{key}"
        if not store.get_application(job_id):
            continue
        store.claim_for_submit(job_id)
        store.finish_submit(
            job_id,
            CONFIRMED,
            confirmation=f"DEMO-{key.upper()} (simulated, nothing sent)",
            final_url=f"https://example.com/demo/confirmation/{key}",
        )
        store.conn.execute(
            "UPDATE applications SET submitted_at=?, applied_at=?, follow_up=? WHERE job_id=?",
            (
                (today - timedelta(days=days_ago)).isoformat(),
                (today - timedelta(days=days_ago)).isoformat(),
                (today - timedelta(days=days_ago - 7)).isoformat(),
                job_id,
            ),
        )
        store.conn.commit()
    for raw in DEMO_EMAILS.values():
        process_message(
            store,
            parse_message(raw.format(date=today.strftime("%a, %d %b %Y 09:00:00 +0000"))),
            DEMO_PROFILE.skill_set(),
        )
    store.set_document("demo_seeded", today.isoformat())
    return report.to_dict()

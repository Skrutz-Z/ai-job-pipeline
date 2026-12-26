import pytest

from jobpipe.cli import build


@pytest.fixture
def services(tmp_path):
    store, automation, controller = build(
        str(tmp_path / "t.db"),
        resume_dir=str(tmp_path / "resumes"),
        screenshots=str(tmp_path / "shots"),
        demo_delay=0,
        start_threads=False,
    )
    automation.sleep = lambda s: None
    yield store, automation, controller
    store.close()


def drain(automation):
    while not automation.work.empty():
        job_id = automation.work.get()
        automation._submit_one(job_id)
        automation.work.task_done()

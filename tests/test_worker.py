from datetime import datetime, timedelta

from src.demandia.worker import NIGHTLY_JOB_ID, build_scheduler, next_fire_time


def test_scheduler_has_one_nightly_job_at_requested_time(runner):
    sched = build_scheduler(runner, hour=3, minute=30)
    jobs = sched.get_jobs()
    assert len(jobs) == 1 and jobs[0].id == NIGHTLY_JOB_ID and jobs[0].max_instances == 1
    assert "hour='3'" in str(jobs[0].trigger) and "minute='30'" in str(jobs[0].trigger)


def test_next_fire_time_is_within_a_day():
    nxt = next_fire_time(2, 0)
    now = datetime.now(nxt.tzinfo)
    assert now < nxt <= now + timedelta(days=1, minutes=1) and (nxt.hour, nxt.minute) == (2, 0)

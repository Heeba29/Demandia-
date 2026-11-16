import os
import threading
import time

import pytest

from tests.conftest import populate
from src.demandia import tenancy
from src.demandia.db import load_forecasts
from src.demandia.jobs import fail_stale_jobs, job_history
from src.demandia.queueing import InlineQueue, LocalLocker, RedisLocker, RedisQueue
from src.demandia.tasks import TaskRunner
from src.demandia.worker import enqueue_nightly, run_worker


@pytest.fixture
def redis_client():
    url = os.environ.get("TEST_REDIS_URL")
    if url:
        import redis
        c = redis.Redis.from_url(url, decode_responses=True)
        c.flushdb()
        return c
    import fakeredis
    return fakeredis.FakeRedis(decode_responses=True)


@pytest.fixture
def redis_runner(engine, settings, redis_client):
    return TaskRunner(engine, settings, queue=RedisQueue(redis_client, "test:jobs"), locker=RedisLocker(redis_client))


def org_with_data(engine, email="o@acme.com"):
    org = tenancy.register(engine, email, "motdepasse1", "Alice", "Acme")["org_id"]
    populate(engine, org, n_products=20)
    return org


def test_redis_queue_is_fifo(redis_client):
    q = RedisQueue(redis_client, "test:fifo")
    q.enqueue({"run_id": 1}); q.enqueue({"run_id": 2})
    assert q.size() == 2 and q.pop(1)["run_id"] == 1 and q.pop(1)["run_id"] == 2 and q.pop(1) is None


def test_submit_queues_a_job_that_the_worker_runs_later(engine, redis_runner):
    org = org_with_data(engine)
    run_id = redis_runner.submit(org, "recalc")
    assert redis_runner.queue.size() == 1
    assert job_history(engine, org).iloc[0]["status"] == "en attente"          # l'API n'a rien calculé
    assert load_forecasts(engine, org).empty
    redis_runner.handle(redis_runner.queue.pop(1))                             # ce que fait le worker
    row = job_history(engine, org).iloc[0]
    assert row["id"] == run_id and row["status"] == "réussi" and row["started_at"] is not None
    assert not load_forecasts(engine, org).empty


def test_worker_loop_processes_queue_and_stops(tmp_path, settings, redis_client):
    # le worker tourne dans un autre thread : base SQLite fichier (comme en vrai), pas en mémoire
    from src.demandia.db import init_db, make_engine
    engine = make_engine(f"sqlite:///{tmp_path}/worker.db")
    init_db(engine)
    runner = TaskRunner(engine, settings, queue=RedisQueue(redis_client, "test:loop"), locker=RedisLocker(redis_client))
    org = org_with_data(engine)
    runner.submit(org, "recalc")
    stop = threading.Event()
    t = threading.Thread(target=run_worker, args=(runner, stop, 1), daemon=True)
    t.start()
    for _ in range(150):
        if job_history(engine, org).iloc[0]["status"] == "réussi":
            break
        time.sleep(0.1)
    stop.set(); t.join(5)
    assert job_history(engine, org).iloc[0]["status"] == "réussi" and not t.is_alive()


def test_worker_refuses_to_run_without_redis(engine, runner):
    with pytest.raises(RuntimeError, match="Redis"):
        run_worker(runner)


def test_failing_job_is_journaled_and_does_not_stop_the_worker(engine, redis_runner):
    org = tenancy.register(engine, "o@acme.com", "motdepasse1", "A", "A")["org_id"]     # aucune vente importée
    redis_runner.submit(org, "recalc")
    redis_runner.handle(redis_runner.queue.pop(1))
    row = job_history(engine, org).iloc[0]
    assert row["status"] == "échec" and "importez" in row["message"]


def test_import_job_chains_a_recalculation(engine, redis_runner, tmp_path):
    import numpy as np, pandas as pd
    org = tenancy.register(engine, "o@acme.com", "motdepasse1", "A", "A")["org_id"]
    rng = np.random.default_rng(0); n = 400
    f = tmp_path / "ventes.csv"
    pd.DataFrame({"Invoice": [str(1000 + i // 3) for i in range(n)], "StockCode": rng.choice(["A1", "B2"], n),
                  "Quantity": rng.integers(1, 9, n), "Price": 2.5, "Customer ID": rng.integers(1, 50, n),
                  "InvoiceDate": pd.Timestamp("2010-01-04") + pd.to_timedelta(rng.integers(0, 35 * 24 * 60, n), unit="m")
                  }).to_csv(f, index=False)
    redis_runner.submit(org, "import", {"path": str(f), "mode": "replace"})
    redis_runner.handle(redis_runner.queue.pop(1))
    assert redis_runner.queue.size() == 1                                      # le recalcul est en file
    redis_runner.handle(redis_runner.queue.pop(1))
    assert list(job_history(engine, org)["status"]) == ["réussi", "réussi"]


def test_org_lock_serialises_tasks_of_the_same_org(redis_client):
    for locker in (LocalLocker(), RedisLocker(redis_client, timeout=10)):
        events = []

        def task(tag):
            with locker.lock(1):
                events.append(f"{tag}-début"); time.sleep(0.15); events.append(f"{tag}-fin")
        ts = [threading.Thread(target=task, args=(i,)) for i in "ab"]
        [t.start() for t in ts]; [t.join() for t in ts]
        assert events[0][0] == events[1][0] and events[2][0] == events[3][0]       # jamais entremêlées


def test_stale_jobs_are_failed_on_startup(engine):
    from datetime import timedelta
    from sqlalchemy import update
    from sqlalchemy.orm import Session
    from src.demandia.jobs import JobRun, create_job
    from src.demandia.security import utcnow
    old, fresh = create_job(engine, 1, "recalcul_nocturne"), create_job(engine, 1, "recalcul_nocturne")
    with Session(engine) as s:
        s.execute(update(JobRun).where(JobRun.id == old).values(created_at=utcnow() - timedelta(hours=5), status="en cours"))
        s.commit()
    assert fail_stale_jobs(engine, 180) == 1
    st = job_history(engine, 1).set_index("id")["status"]
    assert st[old] == "échec" and st[fresh] == "en attente"


def test_inline_queue_runs_in_background_threads():
    done = threading.Event()
    q = InlineQueue(lambda job: done.set(), sync=False)
    q.enqueue({"run_id": 1})
    assert done.wait(3) and q.kind == "inline"


def test_nightly_enqueues_one_job_per_org_with_data(engine, redis_runner):
    a = org_with_data(engine, "a@a.com")
    tenancy.register(engine, "b@b.com", "motdepasse1", "B", "Sans données")
    ids = enqueue_nightly(redis_runner)
    assert len(ids) == 1 and redis_runner.queue.size() == 1
    assert redis_runner.queue.pop(1)["org_id"] == a

"""Processus de fond : worker (consomme la file Redis) et planificateur (recalcul de chaque nuit)."""
import logging
import threading
from datetime import datetime

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from .db import has_rows, weekly_t
from .jobs import fail_stale_jobs
from .queueing import RedisQueue
from .tasks import TaskRunner
from .tenancy import list_org_ids

logger = logging.getLogger("demandia.worker")
NIGHTLY_JOB_ID = "recalcul_nocturne"


def run_worker(runner: TaskRunner, stop: threading.Event | None = None, poll_seconds: int = 2) -> None:
    """Boucle du worker : prend les tâches dans Redis et les exécute, une à la fois."""
    if not isinstance(runner.queue, RedisQueue):
        raise RuntimeError("Le worker a besoin de Redis : définissez REDIS_URL. "
                           "Sans Redis, l'API exécute elle-même les tâches.")
    stop = stop or threading.Event()
    n = fail_stale_jobs(runner.engine)
    if n:
        logger.warning("%d tâche(s) interrompue(s) marquée(s) en échec", n)
    logger.info("Worker démarré, en attente de tâches…")
    while not stop.is_set():
        job = runner.queue.pop(timeout=poll_seconds)
        if job:
            runner.handle(job)


def enqueue_nightly(runner: TaskRunner) -> list[int]:
    """Un recalcul par organisation qui a des ventes importées."""
    ids = [runner.submit(org, "recalc") for org in list_org_ids(runner.engine)
           if has_rows(runner.engine, weekly_t, org)]
    logger.info("Recalcul de nuit : %d organisation(s)", len(ids))
    return ids


def next_fire_time(hour: int = 2, minute: int = 0, now: datetime | None = None) -> datetime:
    trigger = CronTrigger(hour=hour, minute=minute)
    now = now or datetime.now(trigger.timezone)
    return trigger.get_next_fire_time(None, now)


def build_scheduler(runner: TaskRunner, hour: int = 2, minute: int = 0) -> BlockingScheduler:
    scheduler = BlockingScheduler()
    scheduler.add_job(enqueue_nightly, CronTrigger(hour=hour, minute=minute), args=[runner], id=NIGHTLY_JOB_ID,
                      max_instances=1, coalesce=True, misfire_grace_time=3600, replace_existing=True)
    return scheduler

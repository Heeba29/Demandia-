"""File de tâches : Redis en production, exécution dans le processus en développement."""
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

from .config import Settings

logger = logging.getLogger("demandia.queue")
JOBS_KEY = "demandia:jobs"


class InlineQueue:
    """Sans Redis : la tâche s'exécute en arrière-plan dans le processus (ou tout de suite si sync=True)."""
    kind = "inline"

    def __init__(self, handler=None, sync: bool = False, workers: int = 2):
        self.handler, self.sync = handler, sync
        self._pool = None if sync else ThreadPoolExecutor(max_workers=workers, thread_name_prefix="demandia-job")

    def enqueue(self, job: dict) -> None:
        if self.sync:
            self.handler(job)
        else:
            self._pool.submit(self._run, job)

    def _run(self, job: dict) -> None:
        try:
            self.handler(job)
        except Exception:                                      # handle() journalise déjà ses erreurs
            logger.exception("Tâche %s en échec", job.get("run_id"))


class RedisQueue:
    kind = "redis"

    def __init__(self, client, key: str = JOBS_KEY):
        self.client, self.key = client, key

    def enqueue(self, job: dict) -> None:
        self.client.lpush(self.key, json.dumps(job))

    def pop(self, timeout: int = 5) -> dict | None:
        item = self.client.brpop(self.key, timeout=timeout)
        return json.loads(item[1]) if item else None

    def size(self) -> int:
        return int(self.client.llen(self.key))


class LocalLocker:
    """Une tâche à la fois par organisation (import et recalcul ne se chevauchent pas)."""
    def __init__(self):
        self._locks, self._guard = {}, threading.Lock()

    @contextmanager
    def lock(self, org_id: int):
        with self._guard:
            lk = self._locks.setdefault(org_id, threading.RLock())
        with lk:
            yield


class RedisLocker:
    def __init__(self, client, timeout: int = 3600):
        self.client, self.timeout = client, timeout

    @contextmanager
    def lock(self, org_id: int):
        with self.client.lock(f"demandia:lock:org:{org_id}", timeout=self.timeout, blocking_timeout=self.timeout):
            yield


def redis_client(settings: Settings):
    import redis
    return redis.Redis.from_url(settings.redis_url, decode_responses=True)


def build_queue(settings: Settings, handler=None, sync: bool = False):
    return RedisQueue(redis_client(settings)) if settings.redis_url else InlineQueue(handler, sync=sync)


def build_locker(settings: Settings):
    return RedisLocker(redis_client(settings)) if settings.redis_url else LocalLocker()

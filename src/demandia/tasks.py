"""Exécution des tâches : import d'un fichier et recalcul complet, avec journal par organisation."""
import logging

from sqlalchemy import Engine

from .config import Settings, get_settings
from .db import has_rows, weekly_t
from .errors import DomainError
from .imports import import_sales_file
from .ingestion.loader import ImportFormatError
from .jobs import create_job, mark_done, mark_failed, mark_running
from .pipeline import run_pipeline
from .queueing import build_locker, build_queue
from .reports import save_report

logger = logging.getLogger("demandia.tasks")
JOB_NAMES = {"import": "import_ventes", "recalc": "recalcul_nocturne"}


class TaskRunner:
    def __init__(self, engine: Engine, settings: Settings | None = None, queue=None, locker=None,
                 sync: bool = False):
        self.engine = engine
        self.settings = settings or get_settings()
        self.locker = locker or build_locker(self.settings)
        self.queue = queue or build_queue(self.settings, self.handle, sync=sync)

    def submit(self, org_id: int, type_: str, payload: dict | None = None) -> int:
        run_id = create_job(self.engine, org_id, JOB_NAMES[type_])
        self.queue.enqueue({"run_id": run_id, "type": type_, "org_id": org_id, "payload": payload or {}})
        return run_id

    def handle(self, job: dict) -> None:
        run_id, type_, org_id = job["run_id"], job["type"], job["org_id"]
        payload = job.get("payload", {})
        mark_running(self.engine, run_id)
        follow_up = []
        try:
            with self.locker.lock(org_id):
                if type_ == "import":
                    result = import_sales_file(self.engine, payload["path"], org_id=org_id,
                                               mode=payload.get("mode", "replace"))
                    save_report(self.engine, "last_import", result, org_id)
                    follow_up.append("recalc")
                elif type_ == "recalc":
                    if not has_rows(self.engine, weekly_t, org_id):
                        raise RuntimeError("Aucun historique de ventes importé : importez d'abord un fichier.")
                    result = run_pipeline(self.engine, org_id=org_id)
                else:
                    raise ValueError(f"Type de tâche inconnu : {type_}")
            mark_done(self.engine, run_id, str(result))
        except (ImportFormatError, DomainError) as exc:        # message destiné à l'utilisateur
            mark_failed(self.engine, run_id, str(exc))
        except Exception as exc:
            logger.exception("Tâche %s (%s) en échec", run_id, type_)
            mark_failed(self.engine, run_id, f"{type(exc).__name__}: {exc}")
        for nxt in follow_up:                                  # lancé après libération du verrou
            self.submit(org_id, nxt)

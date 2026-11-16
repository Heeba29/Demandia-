"""Journal des tâches (import, recalcul) par organisation."""
import logging
from datetime import datetime, timedelta

import pandas as pd
from sqlalchemy import Engine, String, Text, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base
from .security import utcnow

logger = logging.getLogger("demandia.jobs")
QUEUED, RUNNING, DONE, FAILED = "en attente", "en cours", "réussi", "échec"


class JobRun(Base):
    __tablename__ = "job_runs"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    org_id: Mapped[int] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    message: Mapped[str | None] = mapped_column(Text)


def create_job(engine: Engine, org_id: int, name: str) -> int:
    with Session(engine) as s:
        job = JobRun(org_id=org_id, name=name, status=QUEUED, created_at=utcnow())
        s.add(job)
        s.commit()
        return job.id


def _set(engine: Engine, run_id: int, **values) -> None:
    with Session(engine) as s:
        s.execute(update(JobRun).where(JobRun.id == run_id).values(**values))
        s.commit()


def mark_running(engine: Engine, run_id: int) -> None:
    _set(engine, run_id, status=RUNNING, started_at=utcnow())


def mark_done(engine: Engine, run_id: int, message: str) -> None:
    _set(engine, run_id, status=DONE, finished_at=utcnow(), message=message[:2000])


def mark_failed(engine: Engine, run_id: int, message: str) -> None:
    _set(engine, run_id, status=FAILED, finished_at=utcnow(), message=message[:2000])


def job_history(engine: Engine, org_id: int, limit: int = 10) -> pd.DataFrame:
    stmt = (select(JobRun.id, JobRun.name, JobRun.status, JobRun.created_at, JobRun.started_at,
                   JobRun.finished_at, JobRun.message)
            .where(JobRun.org_id == org_id).order_by(JobRun.id.desc()).limit(limit))
    with engine.connect() as conn:
        return pd.read_sql(stmt, conn)


def fail_stale_jobs(engine: Engine, older_than_minutes: int = 180) -> int:
    """Au démarrage du worker : les tâches restées « en cours » après un arrêt brutal passent en échec."""
    limit = utcnow() - timedelta(minutes=older_than_minutes)
    with Session(engine) as s:
        res = s.execute(update(JobRun).where(JobRun.status.in_([QUEUED, RUNNING]), JobRun.created_at < limit)
                        .values(status=FAILED, finished_at=utcnow(),
                                message="Tâche interrompue (arrêt du serveur). Relancez-la."))
        s.commit()
        return res.rowcount or 0

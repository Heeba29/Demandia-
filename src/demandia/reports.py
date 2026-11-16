"""Petits rapports JSON conservés en base par organisation (ex. dernier rapport de qualité d'import)."""
import json
from datetime import datetime

from sqlalchemy import Engine, delete, insert, select

from .db import DEFAULT_ORG, reports_t


def save_report(engine: Engine, key: str, data: dict, org_id: int = DEFAULT_ORG) -> None:
    payload = json.dumps(data, default=str, ensure_ascii=False)
    with engine.begin() as conn:
        conn.execute(delete(reports_t).where(reports_t.c.org_id == org_id, reports_t.c.key == key))
        conn.execute(insert(reports_t).values(org_id=org_id, key=key, json=payload,
                                              saved_at=datetime.now().isoformat(timespec="seconds")))


def load_report(engine: Engine, key: str, org_id: int = DEFAULT_ORG) -> dict | None:
    with engine.connect() as conn:
        row = conn.execute(select(reports_t.c.json, reports_t.c.saved_at).where(
            reports_t.c.org_id == org_id, reports_t.c.key == key)).first()
    return None if row is None else {"saved_at": row[1], "data": json.loads(row[0])}

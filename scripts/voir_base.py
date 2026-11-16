"""Affiche le nombre de lignes de chaque table (utile pour contrôler une base)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import inspect, text

from src.demandia.config import get_settings
from src.demandia.db import make_engine

engine = make_engine(get_settings().database_url)
print(f"Base : {engine.dialect.name}")
with engine.connect() as conn:
    for t in sorted(inspect(engine).get_table_names()):
        n = conn.execute(text(f'SELECT COUNT(*) FROM "{t}"')).scalar()
        print(f"  {t:20} {n:>10} lignes")
    print("\nOrganisations :")
    for row in conn.execute(text("SELECT id, name, plan FROM organizations ORDER BY id")):
        print(f"  #{row[0]} {row[1]} (plan {row[2]})")

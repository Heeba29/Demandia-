"""Base de données multi-organisations (SQLite en développement, PostgreSQL en production).

Chaque table de données porte une colonne `org_id` : une organisation ne voit que ses lignes.
Les fonctions save_*/load_* prennent `org_id` (valeur par défaut DEFAULT_ORG pour les scripts
mono-organisation et les tests unitaires ; l'API et le worker le passent toujours explicitement).
"""
import io
from pathlib import Path

import pandas as pd
from sqlalchemy import (Boolean, Column, DateTime, Engine, Float, Index, Integer, String, Table, Text,
                        create_engine, delete, event, func, select, text)
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import StaticPool

from .config import get_settings

DEFAULT_ORG = 1
COPY_CHUNK = 200_000


class Base(DeclarativeBase):
    pass


def _data_table(name: str, *columns, pk_org: bool = False) -> Table:
    """Table de données d'une organisation. pk_org=True : org_id fait partie de la clé primaire."""
    return Table(name, Base.metadata, Column("org_id", Integer, nullable=False, primary_key=pk_org), *columns)


products_t = _data_table(
    "products", Column("sku", String, primary_key=True), Column("description", String),
    Column("lead_time_weeks", Float, nullable=False, default=2.0),
    Column("service_level", Float, nullable=False, default=0.95), pk_org=True)

sales_t = _data_table(
    "sales", Column("invoice", String), Column("sku", String), Column("description", String),
    Column("quantity", Float), Column("date", DateTime), Column("price", Float),
    Column("customer_id", Float), Column("country", String), Index("ix_sales_org", "org_id"))

weekly_t = _data_table(
    "weekly_sales", Column("sku", String), Column("week", DateTime), Column("quantity", Integer),
    Index("ix_weekly_org_sku", "org_id", "sku"))

forecasts_t = _data_table(
    "forecasts", Column("sku", String), Column("week", DateTime), Column("forecast", Float),
    Column("lower", Float), Column("upper", Float), Column("model", String), Column("sigma", Float),
    Index("ix_forecasts_org_sku", "org_id", "sku"))

stock_t = _data_table(
    "stock", Column("sku", String, primary_key=True), Column("on_hand", Float), Column("on_order", Float),
    pk_org=True)

orders_t = _data_table(
    "order_proposals", Column("sku", String), Column("description", String),
    Column("lead_time_weeks", Float), Column("service_level", Float), Column("sigma", Float),
    Column("mean_demand", Float), Column("on_hand", Float), Column("on_order", Float), Column("z", Float),
    Column("safety_stock", Integer), Column("reorder_point", Integer), Column("position", Float),
    Column("status", String), Column("order_qty", Integer), Column("lead_exceeds_horizon", Boolean),
    Column("formula_safety_stock", String), Column("formula_reorder_point", String),
    Index("ix_orders_org", "org_id"))

segments_t = _data_table(
    "customer_segments", Column("customer_id", Integer), Column("recency", Integer),
    Column("frequency", Integer), Column("monetary", Float), Column("last_purchase", String),
    Column("r_score", Integer), Column("f_score", Integer), Column("m_score", Integer),
    Column("rfm_score", String), Column("segment", String), Column("action", String),
    Index("ix_segments_org", "org_id"))

predict_t = _data_table(
    "predictability", Column("sku", String), Column("weeks", Integer), Column("adi", Float),
    Column("cv2", Float), Column("category", String), Column("wape", Float), Column("mase", Float),
    Column("label", String), Index("ix_predict_org", "org_id"))

reports_t = _data_table(
    "reports", Column("key", String, primary_key=True), Column("json", Text), Column("saved_at", String),
    pk_org=True)


def _is_postgres(conn) -> bool:
    return conn.dialect.name == "postgresql"


def make_engine(url: str | None = None) -> Engine:
    url = url or get_settings().database_url
    for prefix in ("postgres://", "postgresql://"):          # pilote explicite : psycopg2 (COPY rapide)
        if url.startswith(prefix):
            url = "postgresql+psycopg2://" + url[len(prefix):]
    parsed = make_url(url)
    if parsed.get_backend_name() == "sqlite":
        in_memory = parsed.database in (None, "", ":memory:")
        kwargs = {"connect_args": {"check_same_thread": False}}
        if in_memory:
            kwargs["poolclass"] = StaticPool                 # une seule connexion partagée par tous les threads
        else:
            Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(url, **kwargs)

        @event.listens_for(engine, "connect")
        def _pragmas(dbapi_conn, _):                          # API et worker peuvent écrire en même temps
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA busy_timeout=30000")
            if not in_memory:
                cur.execute("PRAGMA journal_mode=WAL")
            cur.close()
        return engine
    return create_engine(url, pool_pre_ping=True)


get_engine = make_engine


def init_db(engine: Engine) -> None:
    """Crée les tables manquantes. Sous PostgreSQL, un verrou évite les collisions quand l'API, le worker
    et le planificateur démarrent en même temps."""
    from . import jobs, tenancy  # noqa: F401  (enregistrent leurs tables)
    with engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(827364)"))
        Base.metadata.create_all(conn)


def reset_db(engine: Engine) -> None:
    from . import jobs, tenancy  # noqa: F401
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


# ---------------------------------------------------------------- lecture / écriture par organisation
def _append(conn, table: Table, org_id: int, df: pd.DataFrame) -> None:
    if df.empty:
        return
    cols = [c.name for c in table.columns if c.name != "org_id" and c.name in df.columns]
    data = df[cols]
    if _is_postgres(conn):                                    # COPY : ~20x plus rapide que INSERT
        prep = conn.dialect.identifier_preparer
        names = ", ".join(prep.quote(c) for c in ["org_id", *cols])
        sql = f"COPY {prep.quote(table.name)} ({names}) FROM STDIN WITH (FORMAT csv)"
        cur = conn.connection.cursor()
        for start in range(0, len(data), COPY_CHUNK):
            part = data.iloc[start:start + COPY_CHUNK].copy()
            part.insert(0, "org_id", org_id)
            buf = io.StringIO()
            part.to_csv(buf, index=False, header=False, na_rep="")
            buf.seek(0)
            cur.copy_expert(sql, buf)
    else:
        out = data.copy()
        out.insert(0, "org_id", org_id)
        out.to_sql(table.name, conn, if_exists="append", index=False, chunksize=50_000)


def replace_rows(engine: Engine, table: Table, df: pd.DataFrame, org_id: int = DEFAULT_ORG) -> int:
    """Remplace les lignes de l'organisation, de façon atomique (tout ou rien)."""
    with engine.begin() as conn:
        conn.execute(delete(table).where(table.c.org_id == org_id))
        _append(conn, table, org_id, df)
    return len(df)


def read_rows(engine: Engine, table: Table, org_id: int = DEFAULT_ORG, *where, order_by=None,
              limit: int | None = None) -> pd.DataFrame:
    stmt = select(*[c for c in table.columns if c.name != "org_id"]).where(table.c.org_id == org_id, *where)
    if order_by is not None:
        stmt = stmt.order_by(*order_by)
    if limit is not None:
        stmt = stmt.limit(limit)
    with engine.connect() as conn:
        return pd.read_sql(stmt, conn)


def count_rows(engine: Engine, table: Table, org_id: int = DEFAULT_ORG) -> int:
    with engine.connect() as conn:
        return conn.execute(select(func.count()).select_from(table).where(table.c.org_id == org_id)).scalar_one()


def has_rows(engine: Engine, table: Table, org_id: int = DEFAULT_ORG) -> bool:
    with engine.connect() as conn:
        return conn.execute(select(table.c.org_id).where(table.c.org_id == org_id).limit(1)).first() is not None


def _pair(table):
    def save(engine, df, org_id=DEFAULT_ORG):
        return replace_rows(engine, table, df, org_id)

    def load(engine, org_id=DEFAULT_ORG):
        return read_rows(engine, table, org_id)
    return save, load


save_sales, load_sales = _pair(sales_t)
save_weekly, load_weekly = _pair(weekly_t)
save_forecasts, load_forecasts = _pair(forecasts_t)
save_stock, load_stock = _pair(stock_t)
save_orders, load_orders = _pair(orders_t)
save_segments, load_segments = _pair(segments_t)
save_predictability, load_predictability = _pair(predict_t)

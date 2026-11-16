import pandas as pd
from scipy.stats import norm
from sqlalchemy import Engine, insert, select, update

from ..db import DEFAULT_ORG, products_t, read_rows


def z_value(service_level: float) -> float:
    """Coefficient z du niveau de service (0.95 -> 1.645)."""
    if not 0.5 <= service_level < 1:
        raise ValueError("Le niveau de service doit être entre 0.50 et 0.999.")
    return float(norm.ppf(service_level))


def build_catalog(engine: Engine, sales: pd.DataFrame, lead_time_weeks: float = 2.0,
                  service_level: float = 0.95, org_id: int = DEFAULT_ORG) -> int:
    """Ajoute au catalogue les produits nouveaux. Ne touche pas aux réglages existants."""
    last_desc = (sales.sort_values("date").groupby("sku")["description"].last()
                 if "description" in sales else pd.Series(dtype=str))
    skus = [str(s) for s in sales["sku"].astype(str).unique()]
    with engine.begin() as conn:
        existing = set(conn.execute(select(products_t.c.sku).where(products_t.c.org_id == org_id)).scalars())
        new = [{"org_id": org_id, "sku": k,
                "description": None if pd.isna(last_desc.get(k)) else str(last_desc.get(k)),
                "lead_time_weeks": lead_time_weeks, "service_level": service_level}
               for k in skus if k not in existing]
        for i in range(0, len(new), 5000):
            conn.execute(insert(products_t), new[i:i + 5000])
    return len(new)


def update_product(engine: Engine, sku: str, lead_time_weeks: float | None = None,
                   service_level: float | None = None, org_id: int = DEFAULT_ORG) -> None:
    if lead_time_weeks is not None and lead_time_weeks <= 0:
        raise ValueError("Le délai fournisseur doit être positif.")
    if service_level is not None:
        z_value(service_level)  # valide la valeur
    values = {}
    if lead_time_weeks is not None:
        values["lead_time_weeks"] = lead_time_weeks
    if service_level is not None:
        values["service_level"] = service_level
    with engine.begin() as conn:
        found = conn.execute(select(products_t.c.sku).where(products_t.c.org_id == org_id,
                                                           products_t.c.sku == sku)).first()
        if not found:
            raise KeyError(f"Produit inconnu : {sku}")
        if values:
            conn.execute(update(products_t).where(products_t.c.org_id == org_id, products_t.c.sku == sku)
                         .values(**values))


def list_products(engine: Engine, org_id: int = DEFAULT_ORG) -> pd.DataFrame:
    return read_rows(engine, products_t, org_id, order_by=[products_t.c.sku])

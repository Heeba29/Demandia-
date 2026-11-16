"""Import du stock réel : sku | stock en rayon | déjà commandé."""
from pathlib import Path

import pandas as pd
from sqlalchemy import Engine, delete, select

from .db import DEFAULT_ORG, _append, load_stock, products_t, stock_t
from .errors import Invalid, NotFound
from .ingestion.loader import ImportFormatError, _norm, _read_csv, _read_excel, _to_number

ALIASES = {
    "sku": ["sku", "stockcode", "codeproduit", "codearticle", "reference", "ref", "code"],
    "on_hand": ["onhand", "stock", "enstock", "stockdisponible", "stockenrayon", "quantiteenstock",
                "qtestock", "stockactuel", "quantite"],
    "on_order": ["onorder", "commande", "encommande", "dejacommande", "enreapprovisionnement", "stockencommande"],
}
_LOOKUP = {_norm(a): k for k, names in ALIASES.items() for a in names}


def read_stock_file(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    ext = path.suffix.lower()
    if ext in (".xlsx", ".xls"):
        raw = _read_excel(path)
    elif ext == ".csv":
        raw = _read_csv(path)
    else:
        raise ImportFormatError("Format non supporté : utilisez CSV ou Excel (.xlsx).")
    rename, taken = {}, set()
    for col in raw.columns:
        k = _LOOKUP.get(_norm(col))
        if k and k not in taken:
            rename[col] = k
            taken.add(k)
    df = raw.rename(columns=rename)
    missing = [c for c in ("sku", "on_hand") if c not in df.columns]
    if missing:
        raise ImportFormatError(
            "Ce fichier ne ressemble pas à un fichier de stock. Colonnes attendues : Code produit (sku) et "
            f"Stock (on_hand), facultative : Déjà commandé (on_order). Colonnes trouvées : "
            f"{', '.join(map(str, raw.columns[:12])) or 'aucune'}.")
    out = pd.DataFrame({"sku": df["sku"].astype("string").str.strip(), "on_hand": _to_number(df["on_hand"]),
                        "on_order": _to_number(df["on_order"]) if "on_order" in df.columns else 0.0})
    out["on_order"] = out["on_order"].fillna(0.0)
    bad = out[out["sku"].isna() | out["on_hand"].isna()]
    if len(bad):
        raise Invalid(f"{len(bad)} ligne(s) sans code produit ou sans stock lisible (ex. ligne {bad.index[0] + 2}).")
    if (out["on_hand"] < 0).any() or (out["on_order"] < 0).any():
        raise Invalid("Les quantités en stock et commandées ne peuvent pas être négatives.")
    return out.drop_duplicates("sku", keep="last").reset_index(drop=True)


def apply_stock(engine: Engine, df: pd.DataFrame, org_id: int = DEFAULT_ORG, mode: str = "update") -> dict:
    """Enregistre le stock. mode « update » : les produits listés sont mis à jour, les autres conservés ;
    mode « replace » : le stock précédent est remplacé. Les codes absents du catalogue sont ignorés."""
    with engine.begin() as conn:
        known = set(conn.execute(select(products_t.c.sku).where(products_t.c.org_id == org_id)).scalars())
        ok = df[df["sku"].isin(known)]
        unknown = df[~df["sku"].isin(known)]
        if mode == "replace":
            conn.execute(delete(stock_t).where(stock_t.c.org_id == org_id))
        else:
            conn.execute(delete(stock_t).where(stock_t.c.org_id == org_id, stock_t.c.sku.in_(list(ok["sku"]))))
        _append(conn, stock_t, org_id, ok[["sku", "on_hand", "on_order"]])
    return {"lignes": len(df), "produits_mis_a_jour": len(ok), "codes_inconnus": len(unknown),
            "exemples_inconnus": list(unknown["sku"].head(5))}


def import_stock_file(engine: Engine, path, org_id: int = DEFAULT_ORG, mode: str = "update") -> dict:
    return apply_stock(engine, read_stock_file(path), org_id, mode)


def set_stock_item(engine: Engine, sku: str, on_hand: float, on_order: float, org_id: int = DEFAULT_ORG) -> dict:
    if on_hand < 0 or on_order < 0:
        raise Invalid("Les quantités ne peuvent pas être négatives.")
    df = pd.DataFrame({"sku": [sku], "on_hand": [float(on_hand)], "on_order": [float(on_order)]})
    res = apply_stock(engine, df, org_id, "update")
    if not res["produits_mis_a_jour"]:
        raise NotFound(f"Produit inconnu : {sku}")
    return {"sku": sku, "on_hand": on_hand, "on_order": on_order}


__all__ = ["read_stock_file", "apply_stock", "import_stock_file", "set_stock_item", "load_stock"]

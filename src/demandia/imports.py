"""Import d'un historique de ventes : qualité, nettoyage, ventes, catalogue, semaines."""
import pandas as pd
from sqlalchemy import Engine

from .catalog.service import build_catalog
from .db import DEFAULT_ORG, load_sales, save_sales, save_weekly
from .forecasting.aggregate import weekly_sales
from .ingestion.loader import ImportFormatError, clean_sales, quality_report, read_sales


def import_sales_file(engine: Engine, path, lead_time_weeks: float = 2.0, service_level: float = 0.95,
                      org_id: int = DEFAULT_ORG, mode: str = "replace") -> dict:
    """mode « replace » : le fichier remplace l'historique ; « append » : il s'ajoute (doublons retirés)."""
    df = read_sales(path)
    report = quality_report(df)
    clean = clean_sales(df)
    if clean.empty:
        raise ImportFormatError("Aucune vente exploitable dans ce fichier après nettoyage.")
    if mode == "append":
        existing = load_sales(engine, org_id)
        if not existing.empty:
            clean = pd.concat([existing, clean], ignore_index=True).drop_duplicates().reset_index(drop=True)

    weekly = weekly_sales(clean)
    if weekly.empty:
        raise ImportFormatError("Historique trop court : il faut au moins une semaine complète (lundi-dimanche).")

    save_sales(engine, clean, org_id)
    new_products = build_catalog(engine, clean, lead_time_weeks, service_level, org_id)
    save_weekly(engine, weekly, org_id)
    return {"qualite": report, "lignes_conservees": len(clean), "produits_nouveaux": new_products,
            "semaines": int(weekly["week"].nunique()), "mode": mode}

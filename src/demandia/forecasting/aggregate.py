import numpy as np
import pandas as pd


def weekly_sales(sales: pd.DataFrame, drop_partial_weeks: bool = True) -> pd.DataFrame:
    """Ventes par produit et par semaine (semaine = du lundi au dimanche).

    - Les semaines sans vente reçoivent 0, à partir de la première vente du produit.
    - La première et la dernière semaine du fichier sont retirées si elles sont incomplètes.
    Retourne un tableau : sku | week (date du lundi) | quantity.
    """
    df = sales[["sku", "date", "quantity"]].copy()
    df["sku"] = df["sku"].astype(str)
    day = df["date"].dt.normalize()
    df["week"] = day - pd.to_timedelta(day.dt.day_of_week, unit="D")

    first_day, last_day = day.min(), day.max()
    first_week, last_week = df["week"].min(), df["week"].max()
    if drop_partial_weeks:
        if first_day > first_week:
            first_week += pd.Timedelta(days=7)
        if last_day < last_week + pd.Timedelta(days=6):
            last_week -= pd.Timedelta(days=7)
    if first_week > last_week:
        return pd.DataFrame(columns=["sku", "week", "quantity"])

    df = df[(df["week"] >= first_week) & (df["week"] <= last_week)]
    all_weeks = pd.date_range(first_week, last_week, freq="7D")

    table = (df.groupby(["sku", "week"])["quantity"].sum()
               .unstack("week", fill_value=0)
               .reindex(columns=all_weeks, fill_value=0)
               .copy())

    started = (table.gt(0).cumsum(axis=1) > 0).to_numpy()   # True à partir de la 1re vente
    rows, cols = np.nonzero(started)
    long = pd.DataFrame({
        "sku": table.index.to_numpy()[rows],
        "week": all_weeks[cols],
        "quantity": table.to_numpy()[rows, cols].astype(int),
    })
    return long.sort_values(["sku", "week"]).reset_index(drop=True)


def product_stats(weekly: pd.DataFrame) -> pd.DataFrame:
    """Résumé par produit : historique, moyenne, variabilité, part de semaines à zéro."""
    g = weekly.groupby("sku")["quantity"]
    stats = pd.DataFrame({
        "weeks": g.size(),
        "total": g.sum(),
        "mean": g.mean(),
        "std": g.std(),
        "zero_share": g.apply(lambda s: (s == 0).mean()),
    })
    stats["demand_type"] = stats["zero_share"].apply(
        lambda z: "intermittente" if z > 0.5 else "régulière")
    return stats.reset_index()

import math

import numpy as np
import pandas as pd

from ..catalog.service import z_value


def safety_stock(z: float, sigma: float, lead_time_weeks: float) -> float:
    """Stock de sécurité = z × σ × √L"""
    return z * sigma * math.sqrt(lead_time_weeks)


def reorder_point(mean_demand: float, lead_time_weeks: float, safety: float) -> float:
    """Point de commande = d̄ × L + stock de sécurité"""
    return mean_demand * lead_time_weeks + safety


STATUS_ORDER = ["Urgent", "À commander", "Stock inconnu", "OK"]


def propose_orders(forecasts: pd.DataFrame, products: pd.DataFrame,
                   stock: pd.DataFrame, cover_weeks: float = 4.0) -> pd.DataFrame:
    """Propose, pour chaque produit, stock de sécurité, point de commande et quantité.

    forecasts : sku, week, forecast, sigma (sortie de forecast_all)
    products  : sku, description, lead_time_weeks, service_level (catalogue)
    stock     : sku, on_hand, on_order
    cover_weeks : nombre de semaines de demande à couvrir en plus du point de commande
    """
    fc = forecasts.sort_values(["sku", "week"]).copy()
    fc["k"] = fc.groupby("sku").cumcount() + 1
    horizon = fc.groupby("sku")["k"].max().rename("horizon_weeks")
    sigma = fc.groupby("sku")["sigma"].first()

    # d̄ = demande hebdomadaire prévue moyenne sur la durée du délai fournisseur
    used = fc.merge(products[["sku", "lead_time_weeks"]], on="sku")
    used = used[used["k"] <= np.ceil(used["lead_time_weeks"])]
    mean_d = used.groupby("sku")["forecast"].mean().rename("mean_demand")

    df = (products.set_index("sku")[["description", "lead_time_weeks", "service_level"]]
          .join(horizon, how="inner").join(sigma).join(mean_d)
          .join(stock.set_index("sku")[["on_hand", "on_order"]]))

    L = df["lead_time_weeks"]
    df["z"] = df["service_level"].apply(z_value)
    df["safety_stock"] = df["z"] * df["sigma"] * np.sqrt(L)
    df["reorder_point"] = df["mean_demand"] * L + df["safety_stock"]
    df["position"] = df["on_hand"] + df["on_order"].fillna(0)

    unknown = df["on_hand"].isna()
    status = np.select(
        [unknown, df["position"] < df["mean_demand"] * L, df["position"] <= df["reorder_point"]],
        ["Stock inconnu", "Urgent", "À commander"], default="OK")
    df["status"] = status

    need = np.isin(status, ["Urgent", "À commander"])
    target = df["reorder_point"] + df["mean_demand"] * cover_weeks
    df["order_qty"] = np.where(need, np.ceil(np.maximum(target - df["position"], 0)), 0).astype(int)
    df["lead_exceeds_horizon"] = np.ceil(L) > df["horizon_weeks"]

    df["formula_safety_stock"] = [
        f"{z:.3f} × {s:.1f} × √{l:g} = {ss:.0f}"
        for z, s, l, ss in zip(df["z"], df["sigma"], L, df["safety_stock"])]
    df["formula_reorder_point"] = [
        f"{d:.1f} × {l:g} + {ss:.0f} = {rp:.0f}"
        for d, l, ss, rp in zip(df["mean_demand"], L, df["safety_stock"], df["reorder_point"])]

    df["safety_stock"] = np.ceil(df["safety_stock"]).astype(int)
    df["reorder_point"] = np.ceil(df["reorder_point"]).astype(int)
    df["status"] = pd.Categorical(df["status"], categories=STATUS_ORDER, ordered=True)
    df = df.drop(columns=["horizon_weeks"]).reset_index()
    return df.sort_values(["status", "order_qty"], ascending=[True, False]).reset_index(drop=True)


def make_demo_stock(products: pd.DataFrame, forecasts: pd.DataFrame, seed: int = 0) -> pd.DataFrame:
    """Stock FICTIF pour la démonstration (entre 0 et 4 semaines de demande)."""
    first = forecasts.sort_values("week").groupby("sku")["forecast"].first()
    sku = products["sku"].astype(str)
    rng = np.random.default_rng(seed)
    weeks_cover = rng.uniform(0, 4, len(sku))
    on_hand = np.round(sku.map(first).fillna(0).to_numpy() * weeks_cover).astype(int)
    return pd.DataFrame({"sku": sku, "on_hand": on_hand, "on_order": 0})

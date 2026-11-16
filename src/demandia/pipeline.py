import pandas as pd
from sqlalchemy import Engine

from .catalog.service import list_products
from .db import (DEFAULT_ORG, load_forecasts, load_sales, load_stock, load_weekly, save_forecasts, save_orders,
                 save_predictability, save_segments)
from .forecasting.engine import forecast_all
from .forecasting.predictability import compute_predictability
from .plans import Plan, get_org_plan, select_products
from .replenishment.policy import propose_orders
from .segmentation.rfm import compute_rfm, score_rfm, segment_customers

MIN_CUSTOMERS = 20


def _stock(engine: Engine, org_id: int) -> pd.DataFrame:
    stock = load_stock(engine, org_id)
    return stock.astype({"sku": str, "on_hand": float, "on_order": float})


def _orders(engine: Engine, org_id: int, forecasts: pd.DataFrame, skus, cover_weeks: float) -> int:
    products = list_products(engine, org_id)
    products = products[products["sku"].isin(skus)]
    return save_orders(engine, propose_orders(forecasts, products, _stock(engine, org_id), cover_weeks), org_id)


def run_pipeline(engine: Engine, plan: Plan | None = None, preferred_skus=None, cover_weeks: float = 4.0,
                 org_id: int = DEFAULT_ORG) -> dict:
    """Prévisions, prévisibilité, commandes et segments d'une organisation, dans les limites de son plan."""
    plan = plan or get_org_plan(engine, org_id)

    weekly_all = load_weekly(engine, org_id)
    skus = select_products(weekly_all, plan, preferred_skus)
    weekly = weekly_all[weekly_all["sku"].isin(skus)]

    forecasts = forecast_all(weekly, horizon=plan.max_horizon_weeks)
    save_forecasts(engine, forecasts, org_id)
    save_predictability(engine, compute_predictability(weekly), org_id)
    report = {
        "plan": plan.name,
        "produits_analyses": len(skus),
        "produits_ignores": int(weekly_all["sku"].nunique()) - len(skus),
        "horizon_semaines": plan.max_horizon_weeks,
    }

    if plan.order_proposals:
        report["commandes"] = _orders(engine, org_id, forecasts, skus, cover_weeks)
    else:
        report["commandes"] = f"non inclus dans le plan {plan.name}"

    if plan.segmentation:
        rfm = score_rfm(compute_rfm(load_sales(engine, org_id)))
        if len(rfm) < MIN_CUSTOMERS:
            report["segments"] = f"pas assez de clients identifiés ({len(rfm)} < {MIN_CUSTOMERS})"
        else:
            seg = segment_customers(rfm, k=4)
            seg = seg.assign(segment=seg["segment"].astype(str), last_purchase=seg["last_purchase"].astype(str))
            report["segments"] = save_segments(engine, seg, org_id)
    else:
        report["segments"] = f"non inclus dans le plan {plan.name}"
    return report


def refresh_orders(engine: Engine, org_id: int = DEFAULT_ORG, plan: Plan | None = None,
                   cover_weeks: float = 4.0) -> int | None:
    """Recalcule seulement les propositions de commande (stock ou réglage produit modifié).
    Retourne None si le plan n'inclut pas les commandes ou s'il n'y a pas encore de prévision."""
    plan = plan or get_org_plan(engine, org_id)
    forecasts = load_forecasts(engine, org_id)
    if not plan.order_proposals or forecasts.empty:
        return None
    return _orders(engine, org_id, forecasts, forecasts["sku"].unique(), cover_weeks)

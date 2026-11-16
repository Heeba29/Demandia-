from dataclasses import dataclass

import pandas as pd
from sqlalchemy import Engine

from .errors import Invalid
from . import tenancy


@dataclass(frozen=True)
class Plan:
    name: str
    max_products: int
    max_horizon_weeks: int
    segmentation: bool
    order_proposals: bool
    export: bool


FREE = Plan("Gratuit", max_products=100, max_horizon_weeks=4,
            segmentation=False, order_proposals=False, export=False)
PRO = Plan("Pro", max_products=10_000, max_horizon_weeks=12,
           segmentation=True, order_proposals=True, export=True)
PLANS = {"gratuit": FREE, "pro": PRO}

FEATURE_LABELS = {
    "segmentation": "La segmentation clients n'est pas incluse",
    "order_proposals": "Les propositions de commande ne sont pas incluses",
    "export": "L'export n'est pas inclus",
}


class PlanLimitError(Exception):
    """Fonctionnalité ou limite non disponible dans le plan de l'organisation."""


def get_plan(name: str) -> Plan:
    key = name.strip().lower()
    if key not in PLANS:
        raise ValueError(f"Plan inconnu : {name!r}. Plans disponibles : gratuit, pro.")
    return PLANS[key]


def require(plan: Plan, feature: str) -> None:
    """Lève PlanLimitError si le plan n'inclut pas la fonctionnalité."""
    if not getattr(plan, feature):
        raise PlanLimitError(
            f"{FEATURE_LABELS[feature]} dans le plan {plan.name}. "
            "Passez au plan Pro pour y accéder.")


def cap_horizon(plan: Plan, requested_weeks: int) -> int:
    """Horizon de prévision autorisé (plafonné par le plan)."""
    return min(requested_weeks, plan.max_horizon_weeks)


def select_products(weekly: pd.DataFrame, plan: Plan, preferred_skus=None) -> list[str]:
    """Produits pris en compte : la liste choisie, sinon les plus vendus, dans la limite du plan."""
    totals = weekly.groupby("sku")["quantity"].sum().sort_values(ascending=False)
    if preferred_skus:
        chosen = [s for s in dict.fromkeys(map(str, preferred_skus)) if s in totals.index]
    else:
        chosen = [str(s) for s in totals.index]
    return chosen[:plan.max_products]


def get_org_plan(engine: Engine, org_id: int) -> Plan:
    return get_plan(tenancy.get_org(engine, org_id)["plan"])


def set_org_plan(engine: Engine, org_id: int, name: str) -> Plan:
    try:
        plan = get_plan(name)
    except ValueError as exc:
        raise Invalid(str(exc))
    tenancy.set_org_plan_name(engine, org_id, name.strip().lower())
    return plan

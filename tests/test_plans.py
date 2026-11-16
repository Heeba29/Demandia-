import pytest

from tests.conftest import populate
from src.demandia import tenancy
from src.demandia.db import load_forecasts, load_orders, load_predictability, load_segments
from src.demandia.errors import Invalid
from src.demandia.pipeline import refresh_orders, run_pipeline
from src.demandia.plans import (FREE, PRO, PlanLimitError, cap_horizon, get_org_plan, get_plan, require,
                                select_products, set_org_plan)


def new_org(engine, email="o@acme.com", n_products=150):
    r = tenancy.register(engine, email, "motdepasse1", "Alice", "Acme")
    populate(engine, r["org_id"], n_products=n_products)
    return r["org_id"]


def test_plan_definitions():
    assert (FREE.max_products, FREE.max_horizon_weeks) == (100, 4)
    assert (PRO.max_products, PRO.max_horizon_weeks) == (10_000, 12)
    assert PRO.segmentation and PRO.order_proposals and PRO.export
    assert not (FREE.segmentation or FREE.order_proposals or FREE.export)


def test_require_blocks_free_and_allows_pro():
    for feature in ("segmentation", "order_proposals", "export"):
        with pytest.raises(PlanLimitError, match="Pro"):
            require(FREE, feature)
        require(PRO, feature)


def test_org_plan_roundtrip_and_validation(engine):
    org = new_org(engine)
    assert get_org_plan(engine, org) is FREE                                   # nouvelle organisation : Gratuit
    assert set_org_plan(engine, org, " Pro ") is PRO and get_org_plan(engine, org) is PRO
    with pytest.raises(Invalid):
        set_org_plan(engine, org, "vip")
    with pytest.raises(ValueError):
        get_plan("platine")


def test_cap_horizon_and_product_selection(engine):
    assert cap_horizon(FREE, 12) == 4 and cap_horizon(PRO, 12) == 12 and cap_horizon(PRO, 6) == 6
    from src.demandia.db import load_weekly
    weekly = load_weekly(engine, new_org(engine))
    assert set(select_products(weekly, FREE)) == {f"P{i:03d}" for i in range(50, 150)}   # les 100 plus vendus
    assert select_products(weekly, FREE, ["P001", "P002", "ZZZ"]) == ["P001", "P002"]
    assert len(select_products(weekly, FREE, [f"P{i:03d}" for i in range(150)])) == 100


def test_pipeline_free_applies_limits(engine):
    org = new_org(engine)
    rep = run_pipeline(engine, org_id=org)                                     # plan lu dans l'organisation
    assert rep["produits_analyses"] == 100 and rep["produits_ignores"] == 50
    fc = load_forecasts(engine, org)
    assert fc["sku"].nunique() == 100 and (fc.groupby("sku").size() == 4).all()
    assert "non inclus" in rep["commandes"] and "non inclus" in rep["segments"]
    assert load_orders(engine, org).empty and load_segments(engine, org).empty
    assert len(load_predictability(engine, org)) == 100                        # prévisibilité : tous les plans


def test_pipeline_pro_runs_everything(engine):
    org = new_org(engine)
    set_org_plan(engine, org, "pro")
    rep = run_pipeline(engine, org_id=org)
    assert rep["produits_analyses"] == 150 and rep["commandes"] == 150 and rep["segments"] > 100
    assert (load_forecasts(engine, org).groupby("sku").size() == 12).all()
    assert (load_orders(engine, org)["status"] == "Stock inconnu").all()       # aucun stock importé


def test_refresh_orders_only_when_pro_and_forecasts_exist(engine):
    org = new_org(engine)
    assert refresh_orders(engine, org) is None                                 # pas de prévision
    run_pipeline(engine, org_id=org)
    assert refresh_orders(engine, org) is None                                 # plan Gratuit
    set_org_plan(engine, org, "pro")
    run_pipeline(engine, org_id=org)
    assert refresh_orders(engine, org) == 150

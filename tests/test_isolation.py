"""Une organisation ne voit jamais les données d'une autre, même avec les mêmes codes produit."""
import pandas as pd

from tests.conftest import populate
from src.demandia import tenancy
from src.demandia.catalog.service import list_products, update_product
from src.demandia.db import load_forecasts, load_sales, load_stock, load_weekly, save_sales, save_stock
from src.demandia.pipeline import run_pipeline
from src.demandia.plans import PRO
from src.demandia.reports import load_report, save_report


def two_orgs(engine):
    a = tenancy.register(engine, "a@a.com", "motdepasse1", "A", "Alpha")["org_id"]
    b = tenancy.register(engine, "b@b.com", "motdepasse1", "B", "Beta")["org_id"]
    populate(engine, a, n_products=120)
    populate(engine, b, n_products=30)                      # mêmes codes P000… que l'organisation A
    return a, b


def test_same_sku_in_two_orgs_has_independent_settings(engine):
    a, b = two_orgs(engine)
    update_product(engine, "P010", lead_time_weeks=9, service_level=0.99, org_id=a)
    pa = list_products(engine, a).set_index("sku")
    pb = list_products(engine, b).set_index("sku")
    assert pa.loc["P010", "lead_time_weeks"] == 9 and pb.loc["P010", "lead_time_weeks"] == 2
    assert len(pa) == 120 and len(pb) == 30


def test_pipeline_of_one_org_leaves_the_other_untouched(engine):
    a, b = two_orgs(engine)
    run_pipeline(engine, PRO, org_id=a)
    assert load_forecasts(engine, a)["sku"].nunique() == 120
    assert load_forecasts(engine, b).empty                               # B n'a encore rien calculé
    run_pipeline(engine, PRO, org_id=b)
    assert load_forecasts(engine, a)["sku"].nunique() == 120 and load_forecasts(engine, b)["sku"].nunique() == 30


def test_replacing_data_only_affects_its_own_org(engine):
    a, b = two_orgs(engine)
    n_b = len(load_sales(engine, b))
    save_sales(engine, load_sales(engine, a).head(5), a)
    assert len(load_sales(engine, a)) == 5 and len(load_sales(engine, b)) == n_b
    assert load_weekly(engine, b)["sku"].nunique() == 30


def test_stock_and_reports_are_per_org(engine):
    a, b = two_orgs(engine)
    save_stock(engine, pd.DataFrame({"sku": ["P001"], "on_hand": [5.0], "on_order": [0.0]}), a)
    assert len(load_stock(engine, a)) == 1 and load_stock(engine, b).empty
    save_report(engine, "last_import", {"x": 1}, a)
    assert load_report(engine, "last_import", a)["data"] == {"x": 1} and load_report(engine, "last_import", b) is None

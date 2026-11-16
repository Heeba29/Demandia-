import math

import numpy as np
import pandas as pd
import pytest

from src.demandia.catalog.service import z_value
from src.demandia.replenishment.policy import safety_stock, reorder_point, propose_orders


def test_safety_stock_formula():
    assert safety_stock(1.645, 100, 4) == pytest.approx(329.0)      # 1,645 × 100 × √4


def test_reorder_point_formula():
    assert reorder_point(50, 2, 30) == 130


def make_inputs(lead=2.0, horizon=4):
    weeks = pd.date_range("2011-12-05", periods=horizon, freq="7D")
    fc = pd.concat([pd.DataFrame({"sku": s, "week": weeks, "forecast": 100.0, "sigma": 20.0})
                    for s in ["A", "B", "C", "D"]], ignore_index=True)
    prod = pd.DataFrame({"sku": ["A", "B", "C", "D"], "description": list("abcd"),
                         "lead_time_weeks": lead, "service_level": 0.95})
    stock = pd.DataFrame({"sku": ["A", "B", "C"], "on_hand": [100, 300, 230], "on_order": [0, 0, 0]})
    return fc, prod, stock


def test_statuses_and_quantities():
    fc, prod, stock = make_inputs()
    r = propose_orders(fc, prod, stock, cover_weeks=4).set_index("sku")
    ss = z_value(0.95) * 20 * math.sqrt(2)
    rop = 100 * 2 + ss
    assert r.loc["A", "status"] == "Urgent"             # 100 < 200
    assert r.loc["C", "status"] == "À commander"        # 200 <= 230 <= rop (≈246,5)
    assert r.loc["B", "status"] == "OK"                 # 300 > rop
    assert r.loc["D", "status"] == "Stock inconnu"
    assert r.loc["A", "safety_stock"] == math.ceil(ss)
    assert r.loc["A", "reorder_point"] == math.ceil(rop)
    assert r.loc["A", "order_qty"] == math.ceil(rop + 400 - 100)
    assert r.loc["C", "order_qty"] == math.ceil(rop + 400 - 230)
    assert r.loc["B", "order_qty"] == 0 and r.loc["D", "order_qty"] == 0


def test_on_order_counts_in_position():
    fc, prod, stock = make_inputs()
    stock.loc[stock.sku == "A", "on_order"] = 500        # 100 + 500 = 600 > rop
    r = propose_orders(fc, prod, stock).set_index("sku")
    assert r.loc["A", "status"] == "OK"


def test_formula_text_shows_numbers():
    fc, prod, stock = make_inputs()
    r = propose_orders(fc, prod, stock).set_index("sku")
    assert r.loc["A", "formula_safety_stock"].startswith("1.645 × 20.0 × √2")
    assert "100.0 × 2" in r.loc["A", "formula_reorder_point"]


def test_lead_time_longer_than_horizon_is_flagged():
    fc, prod, stock = make_inputs(lead=6.0, horizon=4)
    r = propose_orders(fc, prod, stock).set_index("sku")
    assert r["lead_exceeds_horizon"].all()
    assert r.loc["A", "mean_demand"] == 100.0


def test_fractional_lead_time_uses_ceiling_weeks():
    fc, prod, stock = make_inputs(lead=2.5)
    r = propose_orders(fc, prod, stock).set_index("sku")
    assert r.loc["A", "reorder_point"] == math.ceil(100 * 2.5 + z_value(0.95) * 20 * math.sqrt(2.5))

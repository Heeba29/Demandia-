import numpy as np
import pandas as pd

from src.demandia.forecasting.predictability import (classify, compute_predictability, demand_profile,
                                                     product_predictability)


def test_syntetos_boylan_quadrants():
    assert classify(1.0, 0.1) == "smooth" and classify(1.0, 0.9) == "erratic"
    assert classify(3.0, 0.1) == "intermittent" and classify(3.0, 0.9) == "lumpy"


def test_demand_profile():
    adi, cv2 = demand_profile(np.array([5, 0, 0, 5, 0, 0, 5, 0, 0, 5]))
    assert adi == 2.5 and cv2 == 0.0                                           # une vente toutes les 2,5 semaines
    assert demand_profile(np.zeros(10))[0] == float("inf")


def test_steady_product_is_predictable():
    rng = np.random.default_rng(0)
    r = product_predictability(100 + rng.normal(0, 5, 60))
    assert r["category"] == "smooth" and r["label"] == "Prévisible" and r["wape"] < 0.2


def test_erratic_lumpy_product_is_hard_to_predict():
    rng = np.random.default_rng(1)
    y = np.where(rng.random(60) < 0.15, rng.integers(1, 200, 60), 0)
    r = product_predictability(y.astype(float))
    assert r["category"] in ("lumpy", "intermittent") and r["label"] == "Peu prévisible"


def test_short_history_is_flagged_not_guessed():
    r = product_predictability(np.arange(10.0))
    assert r["label"] == "Historique insuffisant" and r["wape"] is None


def test_compute_predictability_one_row_per_product():
    weeks = pd.date_range("2011-01-03", periods=40, freq="7D")
    w = pd.concat([pd.DataFrame({"sku": s, "week": weeks, "quantity": q}) for s, q in
                   (("A", np.full(40, 20)), ("B", np.zeros(40) + (np.arange(40) % 7 == 0) * 50))])
    out = compute_predictability(w).set_index("sku")
    assert list(out.index) == ["A", "B"] and out.loc["A", "label"] == "Prévisible"

import numpy as np
import pandas as pd
import pytest

from src.demandia.forecasting.models import clip_outliers, moving_average, ses, croston_sba
from src.demandia.forecasting.engine import forecast_series, forecast_all, backtest


def test_clip_outliers_caps_spike_only():
    y = np.array([1000, 900, 1100, 950, 1050, 5328, 1000.0])
    c = clip_outliers(y)
    assert c.max() < 5328
    assert c[0] == 1000 and c[1] == 900


def test_moving_average_forecast():
    f, fitted = moving_average(np.arange(1.0, 11.0), window=4)
    assert f == pytest.approx(8.5)       # moyenne de 7,8,9,10
    assert np.isnan(fitted[0])


def test_ses_constant_series():
    f, _ = ses(np.full(30, 10.0))
    assert f == pytest.approx(10.0)


def test_croston_regular_demand():
    f, _ = croston_sba(np.full(40, 6.0), alpha=0.1)
    assert f == pytest.approx(0.95 * 6.0)   # (1 - alpha/2) * taille / intervalle(=1)


def test_constant_series_has_no_uncertainty():
    r = forecast_series(np.full(40, 10.0), horizon=4)
    assert r["forecast"][0] == pytest.approx(10.0, abs=0.6)
    assert len(r["forecast"]) == 4


def test_interval_contains_forecast_and_is_non_negative():
    rng = np.random.default_rng(1)
    r = forecast_series(rng.normal(100, 20, 80), horizon=6)
    assert (r["lower"] >= 0).all()
    assert (r["lower"] <= r["forecast"]).all() and (r["forecast"] <= r["upper"]).all()
    assert r["upper"][0] > r["lower"][0]
    assert 80 < r["forecast"][0] < 120


def test_intermittent_series_forecast_is_between_zero_and_sale_size():
    y = np.zeros(52)
    y[::4] = 5
    r = forecast_series(y, horizon=4)
    assert 0 < r["forecast"][0] < 3


def test_short_series_uses_simple_mean():
    r = forecast_series([4, 6, 5], horizon=3)
    assert r["model"] == "moyenne simple"
    assert r["forecast"][0] == pytest.approx(5.0)


def make_weekly(n_weeks=60, skus=("A", "B")):
    weeks = pd.date_range("2010-01-04", periods=n_weeks, freq="7D")
    rng = np.random.default_rng(0)
    return pd.concat([pd.DataFrame({"sku": s, "week": weeks,
                                    "quantity": rng.poisson(20, n_weeks)}) for s in skus],
                     ignore_index=True)


def test_forecast_all_shape_and_dates():
    w = make_weekly()
    fc = forecast_all(w, horizon=12)
    assert len(fc) == 24
    a = fc[fc.sku == "A"]
    assert a["week"].min() == w["week"].max() + pd.Timedelta(days=7)
    assert a["week"].is_monotonic_increasing
    assert (fc["lower"] >= 0).all()


def test_backtest_returns_sane_numbers():
    res = backtest(make_weekly(n_weeks=80), test_weeks=8)
    assert res["produits_testes"] == 2
    assert 0 <= res["couverture_intervalle_pct"] <= 100
    assert res["erreur_modele_pct"] > 0

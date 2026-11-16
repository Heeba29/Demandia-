import numpy as np
import pandas as pd
from scipy.stats import norm

from .models import clip_outliers, moving_average, ses, croston_sba

MODELS = {
    "moyenne mobile": moving_average,
    "lissage exponentiel": ses,
    "croston-sba": croston_sba,
}
MIN_HISTORY = 8     # en dessous : simple moyenne
EVAL_WEEKS = 26     # fenêtre pour comparer les modèles


def forecast_series(y, horizon: int, level: float = 0.8, eval_weeks: int = EVAL_WEEKS) -> dict:
    """Prévoit une série hebdomadaire : modèle choisi, prévision, intervalle, sigma."""
    y = clip_outliers(np.asarray(y, dtype=float))
    n = len(y)

    if n < MIN_HISTORY:
        f = float(y.mean()) if n else 0.0
        sigma = float(y.std(ddof=1)) if n > 1 else f
        model = "moyenne simple"
    else:
        start = max(1, n - eval_weeks)
        best = None
        for name, fn in MODELS.items():
            f_, fitted = fn(y)
            err = y[start:] - fitted[start:]
            err = err[~np.isnan(err)]
            rmse = float(np.sqrt(np.mean(err ** 2))) if len(err) else np.inf
            if best is None or rmse < best[0]:
                best = (rmse, name, f_)
        sigma, model, f = best

    f = max(float(f), 0.0)
    z = norm.ppf(0.5 + level / 2)
    fc = np.full(horizon, f)
    return {"model": model, "sigma": float(sigma), "forecast": fc,
            "lower": np.maximum(fc - z * sigma, 0.0), "upper": fc + z * sigma}


def forecast_all(weekly: pd.DataFrame, horizon: int, level: float = 0.8) -> pd.DataFrame:
    """Prévision de tous les produits. Retourne sku | week | forecast | lower | upper | model | sigma."""
    future = pd.date_range(weekly["week"].max() + pd.Timedelta(days=7),
                           periods=horizon, freq="7D")
    parts = []
    for sku, y in weekly.sort_values(["sku", "week"]).groupby("sku")["quantity"]:
        r = forecast_series(y.to_numpy(), horizon, level)
        parts.append(pd.DataFrame({
            "sku": sku, "week": future,
            "forecast": r["forecast"], "lower": r["lower"], "upper": r["upper"],
            "model": r["model"], "sigma": r["sigma"]}))
    return pd.concat(parts, ignore_index=True)


def backtest(weekly: pd.DataFrame, test_weeks: int = 8, level: float = 0.8,
             min_weeks: int = 30) -> dict:
    """Test honnête : on cache les dernières semaines, on prévoit, on compare à la réalité."""
    err_model = err_base = actual = 0.0
    inside = total = wins = n_products = 0
    for _, y in weekly.sort_values(["sku", "week"]).groupby("sku")["quantity"]:
        y = y.to_numpy(dtype=float)
        if len(y) < min_weeks:
            continue
        train, test = y[:-test_weeks], y[-test_weeks:]
        r = forecast_series(train, test_weeks, level)
        base = moving_average(clip_outliers(train))[0]
        e_m = np.abs(test - r["forecast"]).sum()
        e_b = np.abs(test - base).sum()
        err_model += e_m
        err_base += e_b
        actual += test.sum()
        inside += int(((test >= r["lower"]) & (test <= r["upper"])).sum())
        total += len(test)
        wins += int(e_m < e_b)
        n_products += 1
    return {
        "produits_testes": n_products,
        "erreur_modele_pct": round(float(100 * err_model / actual), 1) if actual else None,
        "erreur_reference_pct": round(float(100 * err_base / actual), 1) if actual else None,
        "produits_ou_modele_bat_reference": wins,
        "couverture_intervalle_pct": round(float(100 * inside / total), 1) if total else None,
        "niveau_intervalle_vise_pct": round(100 * level),
    }

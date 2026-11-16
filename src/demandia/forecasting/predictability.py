"""Quels produits sont prévisibles, et lesquels ne le sont pas ?

Deux regards complémentaires, calculés pour chaque produit :
 1. la nature de la demande (classification de Syntetos-Boylan) :
      ADI = nombre moyen de semaines entre deux ventes ; CV² = variabilité de la taille des ventes
      lisse (ADI < 1,32 et CV² < 0,49) · erratique · intermittente · par à-coups (ADI ≥ 1,32 et CV² ≥ 0,49)
 2. la qualité réelle de la prévision, mesurée hors échantillon : on cache les dernières semaines,
      on prévoit, puis on compare à ce qui s'est vraiment vendu (WAPE = erreur absolue / ventes).
"""
import numpy as np
import pandas as pd

from .engine import forecast_series
from .models import clip_outliers

ADI_CUTOFF, CV2_CUTOFF = 1.32, 0.49
MIN_WEEKS = 26
TEST_WEEKS = 8
GOOD_WAPE, FAIR_WAPE = 0.35, 0.75

CATEGORIES = {"smooth": "Lisse", "erratic": "Erratique", "intermittent": "Intermittente", "lumpy": "Par à-coups"}
LABELS = ("Prévisible", "Moyennement prévisible", "Peu prévisible", "Historique insuffisant")


def classify(adi: float, cv2: float) -> str:
    if adi < ADI_CUTOFF:
        return "smooth" if cv2 < CV2_CUTOFF else "erratic"
    return "intermittent" if cv2 < CV2_CUTOFF else "lumpy"


def demand_profile(y: np.ndarray) -> tuple[float, float]:
    """(ADI, CV²) d'une série hebdomadaire."""
    y = np.asarray(y, dtype=float)
    nz = y[y > 0]
    if len(nz) == 0:
        return float("inf"), 0.0
    adi = len(y) / len(nz)
    cv2 = float((nz.std() / nz.mean()) ** 2) if len(nz) > 1 else 0.0
    return float(adi), cv2


def label_from_wape(wape: float) -> str:
    return "Prévisible" if wape <= GOOD_WAPE else "Moyennement prévisible" if wape <= FAIR_WAPE else "Peu prévisible"


def product_predictability(y: np.ndarray) -> dict:
    y = np.asarray(y, dtype=float)
    adi, cv2 = demand_profile(y)
    row = {"weeks": len(y), "adi": round(adi, 3) if np.isfinite(adi) else 999.0, "cv2": round(cv2, 3),
           "category": classify(adi, cv2), "wape": None, "mase": None, "label": "Historique insuffisant"}
    if len(y) < MIN_WEEKS:
        return row
    train, test = y[:-TEST_WEEKS], y[-TEST_WEEKS:]
    fc = forecast_series(train, TEST_WEEKS)["forecast"]
    err = np.abs(test - fc).sum()
    total = test.sum()
    wape = float(err / total) if total > 0 else (0.0 if fc.sum() < 1 else 9.99)
    naive = np.abs(np.diff(clip_outliers(train))).mean()
    row["wape"] = round(min(wape, 9.99), 3)
    row["mase"] = round(float(np.abs(test - fc).mean() / naive), 3) if naive > 0 else None
    row["label"] = label_from_wape(wape)
    return row


def compute_predictability(weekly: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for sku, y in weekly.sort_values(["sku", "week"]).groupby("sku")["quantity"]:
        rows.append({"sku": sku, **product_predictability(y.to_numpy())})
    cols = ["sku", "weeks", "adi", "cv2", "category", "wape", "mase", "label"]
    return pd.DataFrame(rows, columns=cols)

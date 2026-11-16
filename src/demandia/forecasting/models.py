"""Modèles de prévision simples. Chacun renvoie (prévision, prévisions_à_un_pas).

`prévisions_à_un_pas[t]` est ce que le modèle aurait prédit pour la semaine t
en connaissant seulement les semaines avant t. Elles servent à mesurer l'erreur.
"""
import numpy as np


def clip_outliers(y: np.ndarray) -> np.ndarray:
    """Plafonne les pics exceptionnels (ex. grosse commande de gros)."""
    y = np.asarray(y, dtype=float)
    pos = y[y > 0]
    if len(pos) < 4:
        return y
    q1, q3 = np.percentile(pos, [25, 75])
    cap = max(q3 + 3 * (q3 - q1), 2 * q3)
    return np.minimum(y, cap)


def moving_average(y: np.ndarray, window: int = 8):
    n = len(y)
    fitted = np.full(n, np.nan)
    c = np.concatenate([[0.0], np.cumsum(y)])
    for t in range(1, n):
        a = max(0, t - window)
        fitted[t] = (c[t] - c[a]) / (t - a)
    return float(y[-window:].mean()), fitted


ALPHAS = (0.05, 0.1, 0.2, 0.3, 0.5, 0.7)


def ses(y: np.ndarray):
    """Lissage exponentiel simple ; le coefficient alpha est choisi parmi ALPHAS."""
    n = len(y)
    level0 = y[:min(4, n)].mean()
    best = None
    for a in ALPHAS:
        level, sse = level0, 0.0
        fitted = np.full(n, np.nan)
        for t in range(1, n):
            fitted[t] = level
            e = y[t] - level
            sse += e * e
            level += a * e
        if best is None or sse < best[0]:
            best = (sse, level, fitted)
    return float(best[1]), best[2]


def croston_sba(y: np.ndarray, alpha: float = 0.1):
    """Croston avec correction SBA : prévoit taille des ventes et délai entre ventes."""
    n = len(y)
    fitted = np.full(n, np.nan)
    idx = np.flatnonzero(y > 0)
    if len(idx) == 0:
        return 0.0, np.zeros(n)
    z = float(y[idx[0]])            # taille moyenne d'une vente
    p = max(1.0, n / len(idx))      # nombre moyen de semaines entre deux ventes
    last = idx[0]
    k = 1 - alpha / 2
    for t in range(idx[0] + 1, n):
        fitted[t] = k * z / p
        if y[t] > 0:
            z += alpha * (y[t] - z)
            p += alpha * ((t - last) - p)
            last = t
    return float(k * z / p), fitted

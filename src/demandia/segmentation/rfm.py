from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

NAMES_K4 = ["Champions", "Fidèles", "À relancer", "Inactifs"]   # du meilleur au moins bon
ACTIONS_K4 = {
    "Champions": "Récompenser : accès anticipé aux nouveautés, programme VIP",
    "Fidèles": "Fidéliser : ventes croisées, offres de volume",
    "À relancer": "Relancer : offre personnalisée sur leurs produits habituels",
    "Inactifs": "Réactiver à faible coût (e-mail) ou ne pas investir",
}


def compute_rfm(sales: pd.DataFrame, reference_date: pd.Timestamp | None = None) -> pd.DataFrame:
    """Récence (jours), fréquence (factures) et montant total par client identifié."""
    df = sales.dropna(subset=["customer_id"]).copy()
    df["customer_id"] = df["customer_id"].astype(int)
    df["amount"] = df["quantity"] * df["price"]
    if reference_date is None:
        reference_date = df["date"].max().normalize() + pd.Timedelta(days=1)

    g = df.groupby("customer_id")
    rfm = pd.DataFrame({
        "last_purchase": g["date"].max(),
        "frequency": g["invoice"].nunique(),
        "monetary": g["amount"].sum().round(2),
    })
    rfm["recency"] = (reference_date - rfm["last_purchase"].dt.normalize()).dt.days
    rfm["last_purchase"] = rfm["last_purchase"].dt.date
    return rfm[["recency", "frequency", "monetary", "last_purchase"]].reset_index()


def score_rfm(rfm: pd.DataFrame) -> pd.DataFrame:
    """Notes de 1 à 5 (5 = meilleur) par quintile, ex. '545'."""
    out = rfm.copy()
    out["r_score"] = pd.qcut(out["recency"].rank(method="first"), 5, labels=[5, 4, 3, 2, 1]).astype(int)
    out["f_score"] = pd.qcut(out["frequency"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    out["m_score"] = pd.qcut(out["monetary"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    out["rfm_score"] = (out["r_score"].astype(str) + out["f_score"].astype(str)
                        + out["m_score"].astype(str))
    return out


def _features(rfm: pd.DataFrame) -> np.ndarray:
    x = np.column_stack([np.log1p(rfm["recency"]), np.log1p(rfm["frequency"]),
                         np.log1p(rfm["monetary"].clip(lower=0))])
    return StandardScaler().fit_transform(x)


def segment_customers(rfm: pd.DataFrame, k: int = 4, random_state: int = 42) -> pd.DataFrame:
    """K-Means sur (récence, fréquence, montant) en échelle logarithmique."""
    x = _features(rfm)
    km = KMeans(n_clusters=k, n_init=10, random_state=random_state).fit(x)
    centers = km.cluster_centers_
    quality = -centers[:, 0] + centers[:, 1] + centers[:, 2]      # récent, fréquent, dépensier
    rank = {c: i for i, c in enumerate(np.argsort(-quality))}       # 0 = meilleur segment

    out = rfm.copy()
    if k == 4:
        names = {c: NAMES_K4[i] for c, i in rank.items()}
    else:
        names = {c: f"Segment {i + 1}" for c, i in rank.items()}
    out["segment"] = [names[c] for c in km.labels_]
    out["action"] = out["segment"].map(ACTIONS_K4).fillna("")
    order = [names[c] for c in sorted(rank, key=rank.get)]
    out["segment"] = pd.Categorical(out["segment"], categories=order, ordered=True)
    return out.sort_values(["segment", "monetary"], ascending=[True, False]).reset_index(drop=True)


def segment_profile(segments: pd.DataFrame) -> pd.DataFrame:
    g = segments.groupby("segment", observed=True)
    prof = pd.DataFrame({
        "clients": g.size(),
        "recence_moy_jours": g["recency"].mean().round(0),
        "frequence_moy": g["frequency"].mean().round(1),
        "montant_moy": g["monetary"].mean().round(0),
        "montant_total": g["monetary"].sum().round(0),
    })
    prof["part_du_ca_pct"] = (100 * prof["montant_total"] / prof["montant_total"].sum()).round(1)
    return prof.reset_index()


def silhouette_by_k(rfm: pd.DataFrame, ks=range(2, 7), random_state: int = 42) -> dict:
    """Qualité de la séparation pour chaque nombre de segments (plus haut = mieux séparé)."""
    x = _features(rfm)
    res = {}
    for k in ks:
        labels = KMeans(n_clusters=k, n_init=10, random_state=random_state).fit_predict(x)
        res[k] = round(float(silhouette_score(x, labels)), 3)
    return res


def export_segments(segments: pd.DataFrame, folder: str | Path) -> list[Path]:
    """Un CSV par segment + un CSV global (ouvrable dans Excel)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, part in segments.groupby("segment", observed=True):
        safe = str(name).lower().replace(" ", "_").replace("à", "a").replace("è", "e").replace("é", "e")
        p = folder / f"segment_{safe}.csv"
        part.to_csv(p, index=False, encoding="utf-8-sig")
        paths.append(p)
    allp = folder / "tous_les_clients.csv"
    segments.to_csv(allp, index=False, encoding="utf-8-sig")
    paths.append(allp)
    return paths

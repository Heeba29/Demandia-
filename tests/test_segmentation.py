import numpy as np
import pandas as pd
import pytest

from src.demandia.segmentation.rfm import (
    compute_rfm, score_rfm, segment_customers, segment_profile, export_segments)


def test_compute_rfm_values_and_missing_customers():
    s = pd.DataFrame({
        "invoice": ["I1", "I1", "I2", "I3", "I4"],
        "customer_id": [1.0, 1.0, 1.0, 2.0, np.nan],
        "quantity": [2, 1, 1, 5, 9],
        "price": [3.0, 4.0, 10.0, 1.0, 1.0],
        "date": pd.to_datetime(["2010-01-01 10:00", "2010-01-01 10:00", "2010-01-10 09:00",
                                "2010-01-05 12:00", "2010-01-10 15:00"]),
    })
    r = compute_rfm(s).set_index("customer_id")
    assert len(r) == 2                      # le client inconnu est ignoré
    assert r.loc[1, "recency"] == 1         # référence = 11/01 ; dernier achat le 10/01
    assert r.loc[1, "frequency"] == 2       # factures I1 et I2
    assert r.loc[1, "monetary"] == 20.0     # 2×3 + 1×4 + 1×10
    assert r.loc[2, "recency"] == 6
    assert r.loc[2, "frequency"] == 1


def make_rfm(seed=0, n=100):
    rng = np.random.default_rng(seed)
    blobs = [  # recency, frequency, monetary
        (5, 30, 8000), (40, 8, 1500), (150, 3, 400), (400, 1, 60)]
    rows = []
    for b, (r, f, m) in enumerate(blobs):
        for i in range(n):
            rows.append({"customer_id": b * 1000 + i, "blob": b,
                         "recency": max(1, int(r * rng.lognormal(0, 0.25))),
                         "frequency": max(1, int(f * rng.lognormal(0, 0.25))),
                         "monetary": round(m * rng.lognormal(0, 0.25), 2),
                         "last_purchase": "2011-01-01"})
    return pd.DataFrame(rows)


def test_score_rfm_ranges_and_direction():
    sc = score_rfm(make_rfm())
    assert sc[["r_score", "f_score", "m_score"]].min().min() == 1
    assert sc[["r_score", "f_score", "m_score"]].max().max() == 5
    best = sc.loc[sc["recency"].idxmin(), "r_score"]
    worst = sc.loc[sc["recency"].idxmax(), "r_score"]
    assert best == 5 and worst == 1         # récent = bonne note
    assert sc["rfm_score"].str.len().eq(3).all()


def test_segments_recover_obvious_groups():
    seg = segment_customers(make_rfm(), k=4)
    assert list(seg["segment"].cat.categories) == ["Champions", "Fidèles", "À relancer", "Inactifs"]
    champions = seg[seg["blob"] == 0]["segment"]
    inactive = seg[seg["blob"] == 3]["segment"]
    assert (champions == "Champions").mean() > 0.95
    assert (inactive == "Inactifs").mean() > 0.95
    assert seg["action"].str.len().gt(0).all()


def test_profile_shares_sum_to_100():
    prof = segment_profile(segment_customers(make_rfm(), k=4))
    assert prof["part_du_ca_pct"].sum() == pytest.approx(100.0, abs=0.5)
    assert prof["clients"].sum() == 400


def test_export_creates_one_file_per_segment_plus_global(tmp_path):
    seg = segment_customers(make_rfm(), k=4)
    paths = export_segments(seg, tmp_path)
    assert len(paths) == 5
    champs = pd.read_csv(tmp_path / "segment_champions.csv")
    assert set(champs["segment"]) == {"Champions"}
    assert "customer_id" in champs.columns
    assert len(pd.read_csv(tmp_path / "tous_les_clients.csv")) == 400


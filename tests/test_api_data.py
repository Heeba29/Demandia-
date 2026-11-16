import io

import numpy as np
import pandas as pd
import pytest

from tests.conftest import populate, signup


@pytest.fixture
def free(client, engine):
    headers, org = signup(client)
    populate(engine, org)
    assert client.post("/recompute", headers=headers).status_code == 202
    return headers


@pytest.fixture
def pro(client, engine):
    headers, org = signup(client, "pro@acme.com", "Pro Corp")
    populate(engine, org)
    client.put("/org/plan", headers=headers, json={"plan": "pro"})
    client.post("/recompute", headers=headers)
    return headers


def test_free_plan_blocks_pro_features(client, free):
    for url in ("/orders", "/orders/P149", "/segments/profile", "/segments", "/export/orders", "/export/segments"):
        r = client.get(url, headers=free)
        assert r.status_code == 403 and "Pro" in r.json()["detail"], url


def test_free_forecast_is_capped_and_limited_to_top_products(client, free):
    d = client.get("/forecast/P149", headers=free, params={"weeks": 12}).json()
    assert d["horizon_weeks"] == 4 and len(d["forecast"]) == 4 and len(d["history"]) == 26
    assert d["forecast"][0]["lower"] <= d["forecast"][0]["forecast"] <= d["forecast"][0]["upper"]
    assert d["predictability"]["label"] == "Prévisible"
    assert client.get("/forecast/P000", headers=free).status_code == 403            # hors des 100 produits
    assert client.get("/forecast/NOPE", headers=free).status_code == 404
    assert client.get("/products", headers=free, params={"analysed_only": True, "limit": 500}).json()["total"] == 100


def test_products_search_and_update(client, free):
    r = client.get("/products", headers=free, params={"search": "p14", "limit": 5}).json()
    assert r["total"] == 10 and len(r["items"]) == 5
    ok = client.patch("/products/P149", headers=free, json={"lead_time_weeks": 5, "service_level": 0.99})
    assert ok.status_code == 200 and ok.json()["lead_time_weeks"] == 5
    assert client.patch("/products/P149", headers=free, json={"lead_time_weeks": 0}).status_code == 422
    assert client.patch("/products/P149", headers=free, json={}).status_code == 422
    assert client.patch("/products/NOPE", headers=free, json={"lead_time_weeks": 1}).status_code == 404


def test_predictability_endpoints(client, free):
    s = client.get("/predictability/summary", headers=free).json()
    assert s["total"] == 100 and sum(s["labels"].values()) == 100 and s["thresholds"]["adi"] == 1.32
    assert len(s["points"]) == 100
    r = client.get("/predictability", headers=free, params={"label": "Prévisible", "limit": 5}).json()
    assert r["total"] == 100 and {i["label"] for i in r["items"]} == {"Prévisible"} and "description" in r["items"][0]
    assert client.get("/predictability", headers=free, params={"search": "P149"}).json()["total"] == 1


def test_pro_orders_stock_import_and_formulas(client, pro):
    o = client.get("/orders", headers=pro, params={"limit": 10}).json()
    assert o["total"] == 150 and o["status_counts"] == {"Stock inconnu": 150} and o["items"][0]["on_hand"] is None

    stock = "Code produit;Stock en rayon;Déjà commandé\n" + "\n".join(f"P{i:03d};{i * 2};0" for i in range(150))
    r = client.post("/stock/import", headers=pro, files={"file": ("stock.csv", stock.encode("cp1252"), "text/csv")})
    assert r.status_code == 200 and r.json()["produits_mis_a_jour"] == 150 and r.json()["commandes_recalculees"] == 150
    o = client.get("/orders", headers=pro).json()
    assert "Stock inconnu" not in o["status_counts"] and o["status_counts"].get("Urgent", 0) > 0
    d = client.get("/orders/P149", headers=pro).json()
    assert "×" in d["formula_safety_stock"] and d["on_hand"] == 298

    r = client.put("/stock/P149", headers=pro, json={"on_hand": 99999, "on_order": 0})
    assert r.status_code == 200 and client.get("/orders/P149", headers=pro).json()["status"] == "OK"
    assert client.put("/stock/NOPE", headers=pro, json={"on_hand": 1}).status_code == 404
    assert client.put("/stock/P149", headers=pro, json={"on_hand": -1}).status_code == 422
    st = client.get("/stock", headers=pro, params={"limit": 3}).json()
    assert st["renseignes"] == 150 and st["produits"] == 150

    client.patch("/products/P149", headers=pro, json={"lead_time_weeks": 10})        # commandes recalculées aussitôt
    assert client.get("/orders/P149", headers=pro).json()["lead_time_weeks"] == 10
    assert client.get("/orders", headers=pro, params={"status": "??"}).status_code == 422


def test_pro_forecast_goes_to_12_weeks(client, pro):
    assert client.get("/forecast/P000", headers=pro, params={"weeks": 12}).json()["horizon_weeks"] == 12


def test_pro_segments_and_exports(client, pro):
    prof = client.get("/segments/profile", headers=pro).json()
    assert [p["segment"] for p in prof] == ["Champions", "Fidèles", "À relancer", "Inactifs"]
    assert sum(p["part_du_ca_pct"] for p in prof) == pytest.approx(100, abs=0.5)
    seg = client.get("/segments", headers=pro, params={"segment": "Champions", "limit": 5}).json()
    assert len(seg["items"]) == 5 and {i["segment"] for i in seg["items"]} == {"Champions"}

    r = client.get("/export/orders", headers=pro)
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    assert len(pd.read_excel(io.BytesIO(r.content))) == 150
    r = client.get("/export/orders", headers=pro, params={"format": "csv"})
    assert len(pd.read_csv(io.BytesIO(r.content), sep=";", encoding="utf-8-sig")) == 150
    r = client.get("/export/segments", headers=pro, params={"segment": "À relancer", "format": "csv"})
    assert 'filename="segment_a_relancer.csv"' in r.headers["content-disposition"]
    assert client.get("/export/segments", headers=pro, params={"segment": "Zzz"}).status_code == 404
    assert client.get("/export/orders", headers=pro, params={"format": "pdf"}).status_code == 422


def test_downgrade_blocks_features_again(client, pro):
    assert client.get("/orders", headers=pro).status_code == 200
    client.put("/org/plan", headers=pro, json={"plan": "gratuit"})
    assert client.get("/orders", headers=pro).status_code == 403
    assert client.get("/export/orders", headers=pro).status_code == 403
    assert client.put("/org/plan", headers=pro, json={"plan": "vip"}).status_code == 422


def sales_csv(n=600, seed=0):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({"Invoice": [str(10000 + i // 3) for i in range(n)], "StockCode": rng.choice(["A1", "B2", "C3"], n),
                       "Description": "Article", "Quantity": rng.integers(1, 10, n),
                       "InvoiceDate": pd.Timestamp("2010-01-04 09:00") + pd.to_timedelta(rng.integers(0, 35 * 24 * 60, n), unit="m"),
                       "Price": rng.uniform(1, 9, n).round(2), "Customer ID": rng.integers(100, 160, n).astype(float),
                       "Country": "UK"})
    df.loc[0, ["Invoice", "Quantity"]] = ["C99999", -3]
    return df


def test_import_flow_quality_report_forecast_and_modes(client):
    h, _ = signup(client)
    assert client.get("/quality", headers=h).status_code == 404
    df = sales_csv()
    r = client.post("/imports", headers=h, files={"file": ("ventes.csv", df.to_csv(index=False).encode(), "text/csv")})
    assert r.status_code == 202 and r.json()["mode"] == "replace"
    q = client.get("/quality", headers=h).json()["data"]
    assert q["qualite"]["factures_annulees"] == 1 and q["produits_nouveaux"] == 3
    jobs = client.get("/jobs", headers=h).json()
    assert [(j["name"], j["status"]) for j in jobs][:2] == [("recalcul_nocturne", "réussi"), ("import_ventes", "réussi")]
    assert client.get("/forecast/A1", headers=h).status_code == 200

    # mode « ajouter » : un second fichier s'ajoute sans doublon
    n1 = q["lignes_conservees"]
    more = sales_csv(300, seed=5)
    more["InvoiceDate"] = more["InvoiceDate"] + pd.Timedelta(days=40)
    client.post("/imports", headers=h, data={"mode": "append"},
                files={"file": ("suite.csv", more.to_csv(index=False).encode(), "text/csv")})
    q2 = client.get("/quality", headers=h).json()["data"]
    assert q2["mode"] == "append" and q2["lignes_conservees"] > n1
    assert client.post("/imports", headers=h, data={"mode": "x"}, files={"file": ("a.csv", b"a", "text/csv")}).status_code == 422


def test_import_errors_are_clear(client):
    h, _ = signup(client)
    csv = "customer_id,recency,frequency,monetary,last_purchase,rfm_score,segment,action\n16860,453,3,1610.62,2010-09-13,134,À relancer,x\n"
    assert client.post("/imports", headers=h, files={"file": ("segment.csv", csv.encode(), "text/csv")}).status_code == 202
    job = client.get("/jobs", headers=h).json()[0]
    assert job["status"] == "échec" and "liste de clients exportée par DemandIA" in job["message"]
    assert client.post("/imports", headers=h, files={"file": ("virus.exe", b"MZ", "application/octet-stream")}).status_code == 400
    r = client.post("/imports", headers=h, files={"file": ("../../evil.csv", b"a,b\n1,2\n", "text/csv")})
    assert r.status_code == 202                                                       # nom nettoyé, pas de sortie du dossier

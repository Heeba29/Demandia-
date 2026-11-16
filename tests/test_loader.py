import pandas as pd
from src.demandia.ingestion.loader import quality_report, clean_sales


def sample():
    return pd.DataFrame({
        "invoice": ["1001", "1002", "C1003", "1004", "1004", "1005"],
        "sku": ["A", "B", "A", "POST", "POST", "C"],
        "quantity": [5, 2, -5, 1, 1, 3],
        "date": pd.to_datetime(["2010-01-04"] * 5 + [None]),
        "price": [2.5, 1.0, 2.5, 18.0, 18.0, 0.0],
        "customer_id": [1.0, 2.0, 1.0, None, None, 3.0],
    })


def test_quality_report_counts():
    r = quality_report(sample())
    assert r["lignes_total"] == 6
    assert r["factures_annulees"] == 1
    assert r["quantites_negatives"] == 1
    assert r["prix_nuls_ou_negatifs"] == 1
    assert r["client_manquant"] == 2
    assert r["codes_non_produits"] == 2
    assert r["dates_invalides"] == 1
    assert r["doublons_exacts"] == 1


def test_clean_sales_keeps_only_valid_rows():
    c = clean_sales(sample())
    assert list(c["invoice"]) == ["1001", "1002"]


# ---------- import tolérant : séparateurs, décimales, dates, noms de colonnes, messages ----------
import pytest
from src.demandia.ingestion.loader import ImportFormatError, read_sales


def write(tmp_path, name, text, encoding="utf-8"):
    p = tmp_path / name
    p.write_bytes(text.encode(encoding))
    return p


def test_read_sales_standard_english_columns(tmp_path):
    p = write(tmp_path, "a.csv", "Invoice,StockCode,Description,Quantity,InvoiceDate,Price,Customer ID,Country\n"
                                  "1001,85123A,MUG,6,2010-12-01 08:26:00,2.55,13085.0,UK\n")
    df = read_sales(p)
    assert df.loc[0, "sku"] == "85123A" and df.loc[0, "quantity"] == 6 and df.loc[0, "price"] == 2.55
    assert df.loc[0, "customer_id"] == 13085 and df.loc[0, "date"].year == 2010


def test_read_sales_french_excel_csv(tmp_path):
    # Séparateur « ; », virgule décimale, dates JJ/MM/AAAA, entêtes français, encodage Windows
    text = ("Facture;Code produit;Désignation;Quantité;Date de facture;Prix unitaire;Client;Pays\n"
            "F1;A1;Mug;3;13/09/2010 10:00;2,50;101;France\n"
            "F2;B2;Lampe;1;05/10/2010 11:30;12,90;102;France\n")
    df = read_sales(write(tmp_path, "fr.csv", text, encoding="cp1252"))
    assert list(df["sku"]) == ["A1", "B2"]
    assert list(df["price"]) == [2.5, 12.9]
    assert df.loc[0, "date"] == pd.Timestamp("2010-09-13 10:00")       # jour d'abord
    assert df.loc[1, "date"] == pd.Timestamp("2010-10-05 11:30")
    assert list(df["customer_id"]) == [101, 102]


def test_read_sales_explains_a_demandia_customer_export(tmp_path):
    p = write(tmp_path, "segment.csv", "customer_id,recency,frequency,monetary,last_purchase,rfm_score,segment,action\n"
                                        "16860,453,3,1610.62,2010-09-13,134,À relancer,Relancer\n")
    with pytest.raises(ImportFormatError, match="liste de clients exportée par DemandIA"):
        read_sales(p)


def test_read_sales_lists_missing_and_found_columns(tmp_path):
    p = write(tmp_path, "x.csv", "Nom,Ville\nA,Paris\n")
    with pytest.raises(ImportFormatError) as e:
        read_sales(p)
    msg = str(e.value)
    assert "Quantité (Quantity)" in msg and "Nom, Ville" in msg


def test_read_sales_rejects_other_extension_and_empty_file(tmp_path):
    with pytest.raises(ImportFormatError):
        read_sales(write(tmp_path, "x.txt", "a"))
    with pytest.raises(ImportFormatError, match="vide"):
        read_sales(write(tmp_path, "vide.csv", ""))


def test_read_sales_recognises_the_excel_exports_of_demandia(tmp_path):
    # Les exports Excel ont des entêtes français (« N° client », « Quantité à commander »…)
    from src.demandia.exports import ORDER_COLUMNS, SEGMENT_COLUMNS, to_xlsx_bytes
    seg = pd.DataFrame({"customer_id": [1], "segment": ["Champions"], "recency": [3], "last_purchase": ["2011-01-01"],
                        "frequency": [4], "monetary": [100.0], "rfm_score": ["555"], "action": ["x"]})
    p = tmp_path / "segment_champions.xlsx"
    p.write_bytes(to_xlsx_bytes(seg, SEGMENT_COLUMNS, "Champions"))
    with pytest.raises(ImportFormatError, match="liste de clients exportée par DemandIA"):
        read_sales(p)

    orders = pd.DataFrame({"sku": ["A1"], "status": ["Urgent"], "order_qty": [5], "reorder_point": [3]})
    q = tmp_path / "propositions_commande.xlsx"
    q.write_bytes(to_xlsx_bytes(orders, ORDER_COLUMNS, "Commandes"))
    with pytest.raises(ImportFormatError, match="propositions de commande exportée par DemandIA"):
        read_sales(q)


def test_read_sales_reads_a_two_sheet_excel_like_online_retail_ii(tmp_path):
    # Online Retail II : 2 feuilles (2009-2010 et 2010-2011), codes produit mêlant nombres et lettres
    p = tmp_path / "online_retail.xlsx"
    cols = ["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country"]
    s1 = pd.DataFrame([["489434", "85048", "BALL", 12, pd.Timestamp("2009-12-01 07:45"), 6.95, 13085.0, "UK"],
                       ["C489435", "85123A", "LIGHT", -2, pd.Timestamp("2009-12-01 09:00"), 2.55, None, "UK"]], columns=cols)
    s2 = pd.DataFrame([["536365", 22197, "MUG", 6, pd.Timestamp("2010-12-01 08:26"), 2.55, 17850.0, "UK"]], columns=cols)
    with pd.ExcelWriter(p) as w:
        s1.to_excel(w, sheet_name="Year 2009-2010", index=False)
        s2.to_excel(w, sheet_name="Year 2010-2011", index=False)
    df = read_sales(p)
    assert len(df) == 3 and list(df["sku"]) == ["85048", "85123A", "22197"]            # pas de « 22197.0 »
    assert df["invoice"].tolist()[1] == "C489435" and df["quantity"].tolist() == [12, -2, 6]
    assert df["date"].min() == pd.Timestamp("2009-12-01 07:45") and df["customer_id"].isna().sum() == 1

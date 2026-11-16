from io import BytesIO

import pandas as pd
from openpyxl import load_workbook

from src.demandia.exports import ORDER_COLUMNS, SEGMENT_COLUMNS, slugify, to_csv_bytes, to_xlsx_bytes


def orders_df():
    return pd.DataFrame({
        "sku": ["A1", "B2"], "description": ["MUG ROUGE", "LAMPE"], "status": ["Urgent", "OK"],
        "order_qty": [120, 0], "reorder_point": [80, 40], "safety_stock": [20, 9], "position": [30.0, None],
        "mean_demand": [30.123, 10.0], "service_level": [0.95, 0.99], "z": [1.6449, 2.3263],
        "formula_safety_stock": ["1.645 × 10.2 × √2 = 24", "x"], "unknown_column": [1, 2]})


def test_xlsx_has_one_clean_column_per_field_with_french_headers():
    wb = load_workbook(BytesIO(to_xlsx_bytes(orders_df(), ORDER_COLUMNS, "Propositions")))
    ws = wb.active
    headers = [c.value for c in ws[1]]
    assert headers[:4] == ["Code produit", "Description", "Statut", "Quantité à commander"]
    assert "unknown_column" not in headers and len(headers) == 11      # colonnes inconnues ignorées
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref
    assert ws["A2"].value == "A1" and ws["D2"].value == 120            # vrais nombres, pas du texte
    assert ws["G3"].value is None                                      # stock inconnu : cellule vide, pas « nan »
    assert ws["D2"].number_format == "#,##0"
    assert ws["C2"].fill.fgColor.rgb.endswith("FECACA")                # « Urgent » en rouge clair
    assert ws.column_dimensions["B"].width == 38


def test_segments_xlsx_converts_dates_and_ids():
    df = pd.DataFrame({"customer_id": [16860, 13900], "segment": ["À relancer", "Champions"],
                       "recency": [453, 12], "last_purchase": ["2010-09-13", "2011-06-09"],
                       "frequency": [3, 20], "monetary": [1610.62, 99000.5], "rfm_score": ["134", "555"],
                       "action": ["Relancer", "Récompenser"]})
    ws = load_workbook(BytesIO(to_xlsx_bytes(df, SEGMENT_COLUMNS, "Segment"))).active
    assert ws["A2"].value == 16860 and ws["A2"].number_format == "0"
    assert ws["D2"].value.year == 2010 and ws["D2"].number_format == "DD/MM/YYYY"
    assert ws["F2"].value == 1610.62


def test_csv_opens_in_separate_columns_in_french_excel():
    raw = to_csv_bytes(orders_df(), ORDER_COLUMNS)
    assert raw.startswith(b"\xef\xbb\xbf")                              # BOM : accents corrects dans Excel
    back = pd.read_csv(BytesIO(raw), sep=";", decimal=",", encoding="utf-8-sig")
    assert back.shape[1] == 11 and back.loc[0, "Demande prévue par semaine"] == 30.1
    assert back.loc[0, "Niveau de service"] == 0.95
    assert "," not in raw.decode("utf-8-sig").splitlines()[0]           # plus de virgule comme séparateur


def test_slugify_for_safe_filenames():
    assert slugify("À relancer") == "a_relancer" and slugify("Fidèles") == "fideles"

"""Exports Excel (.xlsx) et CSV lisibles : colonnes séparées, titres en français, formats."""
import unicodedata
import re
from datetime import date
from io import BytesIO

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSV_MIME = "text/csv; charset=utf-8"

# (colonne, titre, type, largeur)
ORDER_COLUMNS = [
    ("sku", "Code produit", "text", 14), ("description", "Description", "text", 38),
    ("status", "Statut", "text", 15), ("order_qty", "Quantité à commander", "int", 20),
    ("reorder_point", "Point de commande", "int", 18), ("safety_stock", "Stock de sécurité", "int", 17),
    ("position", "Position de stock", "int", 16), ("on_hand", "Stock en rayon", "int", 15),
    ("on_order", "Déjà commandé", "int", 15), ("mean_demand", "Demande prévue par semaine", "dec1", 24),
    ("sigma", "Erreur typique (σ)", "dec1", 18), ("lead_time_weeks", "Délai fournisseur (semaines)", "dec1", 26),
    ("service_level", "Niveau de service", "pct", 16), ("z", "Coefficient z", "dec3", 13),
    ("formula_safety_stock", "Calcul du stock de sécurité", "text", 34),
    ("formula_reorder_point", "Calcul du point de commande", "text", 34),
]
SEGMENT_COLUMNS = [
    ("customer_id", "N° client", "id", 12), ("segment", "Segment", "text", 14),
    ("recency", "Jours depuis le dernier achat", "int", 20), ("last_purchase", "Dernier achat", "date", 14),
    ("frequency", "Nombre de factures", "int", 16), ("monetary", "Montant total", "money", 16),
    ("r_score", "Note récence (1-5)", "int", 15), ("f_score", "Note fréquence (1-5)", "int", 16),
    ("m_score", "Note montant (1-5)", "int", 15), ("rfm_score", "Note RFM", "text", 11),
    ("action", "Action recommandée", "text", 58),
]
FILLS = {  # colonne -> {valeur: couleur}
    "status": {"Urgent": "FECACA", "À commander": "FDE68A", "OK": "BBF7D0", "Stock inconnu": "E2E8F0"},
    "segment": {"Champions": "BBF7D0", "Fidèles": "BFDBFE", "À relancer": "FDE68A", "Inactifs": "E5E7EB"},
}
NUMBER_FORMATS = {"int": "#,##0", "id": "0", "dec1": "#,##0.0", "dec3": "0.000", "pct": "0.0%",
                  "money": "#,##0.00", "date": "DD/MM/YYYY", "text": "@"}
ROUND = {"dec1": 1, "dec3": 3, "money": 2, "pct": 4}


def slugify(text: str) -> str:
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_") or "export"


def _value(v, kind):
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    if kind in ("int", "id"):
        return int(v)
    if kind in ROUND:
        return float(v)
    if kind == "date":
        return pd.to_datetime(v).date() if not isinstance(v, date) else v
    return str(v)


def to_xlsx_bytes(df: pd.DataFrame, columns, sheet_name: str) -> bytes:
    cols = [c for c in columns if c[0] in df.columns]
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name[:31]
    ws.append([c[1] for c in cols])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4F46E5")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 32

    for row in df[[c[0] for c in cols]].itertuples(index=False):
        ws.append([_value(v, c[2]) for v, c in zip(row, cols)])

    for j, (key, _title, kind, width) in enumerate(cols, start=1):
        ws.column_dimensions[get_column_letter(j)].width = width
        fills = FILLS.get(key, {})
        for cell in ws.iter_cols(min_col=j, max_col=j, min_row=2, max_row=ws.max_row).__next__():
            cell.number_format = NUMBER_FORMATS[kind]
            if kind == "text" and key in ("description", "action") or key.startswith("formula"):
                cell.alignment = Alignment(wrap_text=False)
            color = fills.get(cell.value)
            if color:
                cell.fill = PatternFill("solid", fgColor=color)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_csv_bytes(df: pd.DataFrame, columns) -> bytes:
    """CSV pour Excel en français : séparateur « ; », virgule décimale, accents conservés."""
    cols = [c for c in columns if c[0] in df.columns]
    out = df[[c[0] for c in cols]].copy()
    for key, _t, kind, _w in cols:
        if kind in ROUND:
            out[key] = out[key].astype(float).round(ROUND[kind])
    out.columns = [c[1] for c in cols]
    return out.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")

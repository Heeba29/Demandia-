import re
import unicodedata
from pathlib import Path

import pandas as pd

# Noms internes -> noms de colonnes acceptés. La comparaison ignore accents, majuscules,
# espaces et ponctuation : « Customer ID », « customer_id » et « Client » sont reconnus.
ALIASES = {
    "invoice": ["invoice", "invoiceno", "invoicenumber", "facture", "numerofacture", "nfacture",
                "numfacture", "numerocommande", "commande", "orderid", "ordernumber"],
    "sku": ["stockcode", "sku", "productcode", "itemcode", "codeproduit", "codearticle",
            "reference", "ref", "referenceproduit"],
    "description": ["description", "productname", "designation", "libelle", "nomproduit", "produit"],
    "quantity": ["quantity", "qty", "quantite", "qte", "quantites"],
    "date": ["invoicedate", "date", "orderdate", "datefacture", "datedefacture", "datecommande",
             "datedevente", "datedelafacture"],
    "price": ["price", "unitprice", "prix", "prixunitaire", "pu", "prixht", "prixunitaireht"],
    "customer_id": ["customerid", "customer", "clientid", "client", "codeclient", "idclient",
                    "numeroclient", "numclient"],
    "country": ["country", "pays"],
}
REQUIRED = ["invoice", "sku", "quantity", "date", "price"]
EXPECTED_LABELS = {
    "invoice": "Facture (Invoice)", "sku": "Code produit (StockCode)", "quantity": "Quantité (Quantity)",
    "date": "Date (InvoiceDate)", "price": "Prix (Price)",
}
NON_PRODUCT_CODES = {"POST", "D", "M", "DOT", "CRUK", "BANK CHARGES", "ADJUST", "AMAZONFEE"}

# Colonnes typiques des fichiers exportés par DemandIA (pour expliquer l'erreur)
_CUSTOMER_EXPORT = {"rfmscore", "noterfm", "segment", "recency", "joursdepuisledernierachat"}
_ORDER_EXPORT = {"orderqty", "reorderpoint", "quantiteacommander", "pointdecommande"}


class ImportFormatError(ValueError):
    """Fichier illisible ou qui n'est pas un historique de ventes."""


def _norm(name) -> str:
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", s.lower())


_LOOKUP = {_norm(alias): internal for internal, names in ALIASES.items() for alias in names}


def _read_csv(path: Path) -> pd.DataFrame:
    with open(path, "rb") as f:
        head = f.read(20000)
    try:
        head[:-3].decode("utf-8-sig")
        encoding = "utf-8-sig"
    except UnicodeDecodeError:
        encoding = "cp1252"                                   # CSV enregistré par Excel (Windows)
    first_line = head.decode(encoding, errors="replace").lstrip("\ufeff").splitlines()[:1]
    first_line = first_line[0] if first_line else ""
    sep = max([",", ";", "\t", "|"], key=first_line.count)
    if first_line.count(sep) == 0:
        sep = ","
    try:
        return pd.read_csv(path, sep=sep, dtype=str, encoding=encoding)
    except pd.errors.EmptyDataError:
        raise ImportFormatError("Le fichier est vide.")


def _read_excel(path: Path) -> pd.DataFrame:
    try:
        # Online Retail II a 2 feuilles (2009-2010 et 2010-2011) : on les assemble
        sheets = pd.read_excel(path, sheet_name=None, dtype=str)
    except ImportError:
        raise ImportFormatError("Ce format Excel ancien (.xls) n'est pas pris en charge : "
                                "enregistrez le fichier au format .xlsx puis réessayez.")
    except Exception:
        raise ImportFormatError("Impossible de lire ce fichier Excel. Est-il endommagé ou protégé ?")
    return pd.concat(sheets.values(), ignore_index=True)


def _standardize(df: pd.DataFrame) -> pd.DataFrame:
    rename, taken = {}, set()
    for col in df.columns:
        internal = _LOOKUP.get(_norm(col))
        if internal and internal not in taken:
            rename[col] = internal
            taken.add(internal)
    return df.rename(columns=rename)


def _explain_missing(original_columns: list, missing: list[str]) -> str:
    found = {_norm(c) for c in original_columns}
    if ({"customerid", "nclient"} & found) and (found & _CUSTOMER_EXPORT):
        return ("Ce fichier est une liste de clients exportée par DemandIA, pas un historique de ventes. "
                "Importez votre fichier de ventes d'origine (une ligne par article vendu).")
    if found & _ORDER_EXPORT:
        return ("Ce fichier est une liste de propositions de commande exportée par DemandIA, "
                "pas un historique de ventes. Importez votre fichier de ventes d'origine.")
    wanted = ", ".join(EXPECTED_LABELS[c] for c in missing)
    seen = ", ".join(str(c) for c in original_columns[:12]) or "aucune"
    return (f"Ce fichier ne ressemble pas à un historique de ventes. Colonnes manquantes : {wanted}. "
            f"Colonnes trouvées : {seen}.")


def _to_number(s: pd.Series) -> pd.Series:
    cleaned = (s.astype("string").str.strip().str.replace("\u00a0", "", regex=False)
               .str.replace(" ", "", regex=False).str.replace(",", ".", regex=False))
    return pd.to_numeric(cleaned, errors="coerce")


def _parse_dates(s: pd.Series) -> pd.Series:
    """Dates ISO (2010-12-01) ou françaises (13/09/2010 10:00, jour d'abord)."""
    s = s.astype("string").str.strip()
    sample = next((v for v in s.dropna().head(5)), "")
    if ("/" in sample) or ("." in sample[:10]):                 # style JJ/MM/AAAA
        parsed = pd.to_datetime(s, errors="coerce", dayfirst=True)
        if parsed.isna().mean() <= 0.5:
            return parsed
    return pd.to_datetime(s, errors="coerce")


def read_sales(path: str | Path) -> pd.DataFrame:
    """Lit un historique de ventes (CSV ou Excel) et normalise les noms de colonnes."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext in (".xlsx", ".xls"):
        raw = _read_excel(path)
    elif ext == ".csv":
        raw = _read_csv(path)
    else:
        raise ImportFormatError("Format non supporté : utilisez CSV ou Excel (.xlsx).")

    original_columns = list(raw.columns)
    df = _standardize(raw)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ImportFormatError(_explain_missing(original_columns, missing))

    df["invoice"] = df["invoice"].astype("string").str.strip()
    df["sku"] = df["sku"].astype("string").str.strip()
    df["quantity"] = _to_number(df["quantity"])
    df["price"] = _to_number(df["price"])
    df["date"] = _parse_dates(df["date"])
    if "customer_id" in df.columns:
        df["customer_id"] = _to_number(df["customer_id"])
    return df


def quality_report(df: pd.DataFrame) -> dict:
    n = len(df)
    inv = df["invoice"].astype(str)
    has_cust = "customer_id" in df
    report = {
        "lignes_total": n,
        "periode": (str(df["date"].min()), str(df["date"].max())),
        "produits_distincts": int(df["sku"].nunique()),
        "clients_distincts": int(df["customer_id"].nunique()) if has_cust else None,
        "dates_invalides": int(df["date"].isna().sum()),
        "factures_annulees": int(inv.str.startswith("C").sum()),
        "quantites_negatives": int((df["quantity"] < 0).sum()),
        "prix_nuls_ou_negatifs": int((df["price"] <= 0).sum()),
        "client_manquant": int(df["customer_id"].isna().sum()) if has_cust else None,
        "codes_non_produits": int(df["sku"].astype(str).isin(NON_PRODUCT_CODES).sum()),
        "doublons_exacts": int(df.duplicated().sum()),
    }
    problemes = (report["factures_annulees"] + report["prix_nuls_ou_negatifs"]
                 + report["dates_invalides"] + report["doublons_exacts"])
    report["pct_lignes_problematiques"] = round(100 * problemes / n, 2) if n else 0.0
    return report


def clean_sales(df: pd.DataFrame) -> pd.DataFrame:
    """Garde uniquement les ventes exploitables pour la prévision."""
    df = df.dropna(subset=["date"])
    df = df[~df["invoice"].astype(str).str.startswith("C")]
    df = df[(df["quantity"] > 0) & (df["price"] > 0)]
    df = df[~df["sku"].astype(str).isin(NON_PRODUCT_CODES)]
    return df.drop_duplicates().reset_index(drop=True)

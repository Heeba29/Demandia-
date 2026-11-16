import pytest

from tests.conftest import populate
from src.demandia import tenancy
from src.demandia.db import load_stock
from src.demandia.errors import Invalid, NotFound
from src.demandia.ingestion.loader import ImportFormatError
from src.demandia.stock import import_stock_file, read_stock_file, set_stock_item


def org_with_products(engine):
    org = tenancy.register(engine, "o@acme.com", "motdepasse1", "Alice", "Acme")["org_id"]
    populate(engine, org, n_products=5)
    return org


def write(tmp_path, text, name="stock.csv", encoding="utf-8"):
    p = tmp_path / name
    p.write_bytes(text.encode(encoding))
    return p


def test_read_french_semicolon_file(tmp_path):
    p = write(tmp_path, "Code produit;Stock en rayon;Déjà commandé\nP001;12;3\nP002;7,5;0\n", encoding="cp1252")
    df = read_stock_file(p)
    assert list(df["sku"]) == ["P001", "P002"] and list(df["on_hand"]) == [12, 7.5] and list(df["on_order"]) == [3, 0]


def test_on_order_is_optional_and_duplicates_keep_last(tmp_path):
    df = read_stock_file(write(tmp_path, "sku,on_hand\nP001,5\nP001,9\n"))
    assert len(df) == 1 and df.loc[0, "on_hand"] == 9 and df.loc[0, "on_order"] == 0


def test_invalid_files_give_clear_errors(tmp_path):
    with pytest.raises(ImportFormatError, match="fichier de stock"):
        read_stock_file(write(tmp_path, "Nom,Ville\nA,Paris\n"))
    with pytest.raises(Invalid, match="négatives"):
        read_stock_file(write(tmp_path, "sku,on_hand\nP001,-3\n"))
    with pytest.raises(Invalid, match="sans stock lisible"):
        read_stock_file(write(tmp_path, "sku,on_hand\nP001,abc\n"))


def test_update_keeps_other_products_replace_clears_them(engine, tmp_path):
    org = org_with_products(engine)
    import_stock_file(engine, write(tmp_path, "sku,on_hand\nP001,5\nP002,6\n"), org)
    res = import_stock_file(engine, write(tmp_path, "sku,on_hand\nP002,60\nZZZ,1\n"), org, mode="update")
    st = load_stock(engine, org).set_index("sku")
    assert res["produits_mis_a_jour"] == 1 and res["codes_inconnus"] == 1 and res["exemples_inconnus"] == ["ZZZ"]
    assert st.loc["P001", "on_hand"] == 5 and st.loc["P002", "on_hand"] == 60
    import_stock_file(engine, write(tmp_path, "sku,on_hand\nP003,1\n"), org, mode="replace")
    assert list(load_stock(engine, org)["sku"]) == ["P003"]


def test_set_single_item(engine):
    org = org_with_products(engine)
    set_stock_item(engine, "P001", 4, 2, org)
    set_stock_item(engine, "P001", 10, 0, org)                                 # mise à jour, pas de doublon
    assert load_stock(engine, org).set_index("sku").loc["P001", "on_hand"] == 10
    with pytest.raises(NotFound):
        set_stock_item(engine, "ZZZ", 1, 0, org)
    with pytest.raises(Invalid):
        set_stock_item(engine, "P001", -1, 0, org)

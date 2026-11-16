import pandas as pd

from src.demandia.forecasting.aggregate import weekly_sales, product_stats


def make(rows):
    return pd.DataFrame(rows, columns=["sku", "date", "quantity"]).assign(
        date=lambda d: pd.to_datetime(d["date"]))


def test_zero_weeks_filled_from_first_sale():
    s = make([("A", "2010-01-04", 5), ("A", "2010-01-12", 3),
              ("B", "2010-01-25", 2), ("C", "2010-02-07", 1)])
    w = weekly_sales(s)
    a = w[w.sku == "A"].set_index("week")["quantity"]
    assert list(a) == [5, 3, 0, 0, 0]
    b = w[w.sku == "B"]
    assert list(b["quantity"]) == [2, 0]          # pas de zéros avant la 1re vente
    assert len(w) == 8


def test_sums_several_sales_in_same_week():
    s = make([("A", "2010-01-04", 5), ("A", "2010-01-06", 3), ("A", "2010-01-17", 1)])
    w = weekly_sales(s)
    assert list(w["quantity"]) == [8, 1]


def test_partial_first_and_last_weeks_dropped():
    s = make([("A", "2010-01-05", 9), ("A", "2010-01-12", 3), ("A", "2010-02-03", 1)])
    w = weekly_sales(s)
    assert w["week"].min() == pd.Timestamp("2010-01-11")
    assert w["week"].max() == pd.Timestamp("2010-01-25")
    assert list(w["quantity"]) == [3, 0, 0]


def test_product_stats():
    s = make([("A", "2010-01-04", 5), ("A", "2010-01-12", 3),
              ("B", "2010-01-25", 2), ("C", "2010-02-07", 1)])
    st = product_stats(weekly_sales(s)).set_index("sku")
    assert st.loc["A", "weeks"] == 5
    assert st.loc["A", "total"] == 8
    assert st.loc["A", "zero_share"] == 0.6
    assert st.loc["A", "demand_type"] == "intermittente"

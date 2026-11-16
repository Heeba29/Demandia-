import pandas as pd
import pytest
from sqlalchemy import create_engine

from src.demandia.db import init_db
from src.demandia.catalog.service import (
    z_value, build_catalog, update_product, list_products)


def make_engine():
    e = create_engine("sqlite://")
    init_db(e)
    return e


def sales():
    return pd.DataFrame({
        "sku": ["A", "A", "B"],
        "description": ["Mug", "Mug rouge", "Lampe"],
        "date": pd.to_datetime(["2010-01-01", "2010-02-01", "2010-01-05"]),
    })


def test_z_value():
    assert z_value(0.95) == pytest.approx(1.645, abs=0.001)
    assert z_value(0.99) == pytest.approx(2.326, abs=0.001)
    with pytest.raises(ValueError):
        z_value(1.2)


def test_build_catalog_defaults_and_last_description():
    e = make_engine()
    assert build_catalog(e, sales()) == 2
    p = list_products(e).set_index("sku")
    assert p.loc["A", "description"] == "Mug rouge"
    assert p.loc["A", "lead_time_weeks"] == 2.0
    assert p.loc["A", "service_level"] == 0.95


def test_rebuild_keeps_user_settings():
    e = make_engine()
    build_catalog(e, sales())
    update_product(e, "A", lead_time_weeks=4, service_level=0.99)
    assert build_catalog(e, sales()) == 0
    p = list_products(e).set_index("sku")
    assert p.loc["A", "lead_time_weeks"] == 4
    assert p.loc["A", "service_level"] == 0.99


def test_update_validation():
    e = make_engine()
    build_catalog(e, sales())
    with pytest.raises(KeyError):
        update_product(e, "ZZZ", lead_time_weeks=1)
    with pytest.raises(ValueError):
        update_product(e, "A", lead_time_weeks=0)

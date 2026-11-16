import os

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.demandia.api import create_app
from src.demandia.catalog.service import build_catalog
from src.demandia.config import Settings
from src.demandia.db import init_db, make_engine, reset_db, save_sales, save_weekly
from src.demandia.emailer import MemoryEmailSender
from src.demandia.tasks import TaskRunner


@pytest.fixture
def engine():
    """SQLite en mémoire ; avec TEST_DATABASE_URL, une vraie base (ex. PostgreSQL) remise à zéro."""
    url = os.environ.get("TEST_DATABASE_URL")
    e = make_engine(url) if url else make_engine("sqlite://")
    reset_db(e) if url else init_db(e)
    yield e
    e.dispose()


@pytest.fixture
def settings(tmp_path):
    return Settings(env="test", database_url="", redis_url=None, secret_key="test-secret-test-secret-test-secret-32",
                    token_minutes=60, upload_dir=str(tmp_path / "uploads"), app_url="http://localhost:5173",
                    smtp_host=None, smtp_port=587, smtp_user=None, smtp_password=None, smtp_from="t@t")


@pytest.fixture
def mailbox():
    return MemoryEmailSender()


@pytest.fixture
def runner(engine, settings):
    return TaskRunner(engine, settings, sync=True)


@pytest.fixture
def client(engine, settings, runner, mailbox):
    return TestClient(create_app(engine, settings, runner, mailbox))


def signup(client, email="owner@acme.com", org="Acme", name="Alice Martin", password="motdepasse1"):
    """Crée un compte + une organisation ; retourne (en-têtes d'authentification, org_id)."""
    r = client.post("/auth/register", json={"email": email, "password": password, "full_name": name,
                                            "organization_name": org})
    assert r.status_code == 201, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return headers, client.get("/auth/me", headers=headers).json()["org"]["id"]


def populate(engine, org_id, n_products=150, n_customers=200, prefix="P"):
    """Données de démonstration d'une organisation : ventes hebdomadaires, catalogue, ventes clients."""
    rng = np.random.default_rng(org_id)
    weeks = pd.date_range("2011-01-03", periods=60, freq="7D")
    weekly = pd.concat([pd.DataFrame({"sku": f"{prefix}{i:03d}", "week": weeks,
                                      "quantity": (i + 1) * 10 + rng.integers(0, 3, 60)})
                        for i in range(n_products)], ignore_index=True)
    save_weekly(engine, weekly, org_id)
    build_catalog(engine, pd.DataFrame({"sku": weekly["sku"].unique(), "description": "Article",
                                        "date": weeks[0]}), org_id=org_id)
    n = 3000
    save_sales(engine, pd.DataFrame({
        "invoice": rng.integers(1, 1500, n).astype(str), "sku": f"{prefix}000", "description": "x",
        "quantity": rng.integers(1, 10, n).astype(float), "price": rng.uniform(1, 20, n).round(2),
        "date": pd.Timestamp("2011-01-03") + pd.to_timedelta(rng.integers(0, 300, n), unit="D"),
        "customer_id": rng.integers(100, 100 + n_customers, n).astype(float), "country": "UK"}), org_id)

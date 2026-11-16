"""Crée une organisation de démonstration avec ses données.

  python scripts/seed_demo.py --file data/raw/online_retail_II.xlsx --plan pro --demo-stock

Le stock généré par --demo-stock est FICTIF (de 0 à 4 semaines de demande) : à remplacer par un vrai stock.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.demandia import tenancy
from src.demandia.catalog.service import list_products
from src.demandia.config import get_settings
from src.demandia.db import init_db, load_forecasts, make_engine, save_stock
from src.demandia.errors import Conflict
from src.demandia.imports import import_sales_file
from src.demandia.pipeline import refresh_orders, run_pipeline
from src.demandia.plans import set_org_plan
from src.demandia.replenishment.policy import make_demo_stock
from src.demandia.reports import save_report

p = argparse.ArgumentParser()
p.add_argument("--file", required=True)
p.add_argument("--email", default="demo@demandia.local")
p.add_argument("--password", default="demo-demandia-1")
p.add_argument("--org", default="Boutique Démo")
p.add_argument("--plan", default="pro", choices=["gratuit", "pro"])
p.add_argument("--demo-stock", action="store_true")
args = p.parse_args()

engine = make_engine(get_settings().database_url)
init_db(engine)
try:
    r = tenancy.register(engine, args.email, args.password, "Compte démo", args.org)
    print(f"Compte créé : {args.email} / {args.password}")
except Conflict:
    auth = tenancy.authenticate(engine, args.email, args.password)
    r = {"org_id": auth["org_id"]}
    print(f"Compte existant réutilisé : {args.email}")
org = r["org_id"]
set_org_plan(engine, org, args.plan)

print("Import du fichier (plusieurs minutes pour un gros fichier Excel)…")
res = import_sales_file(engine, args.file, org_id=org)
save_report(engine, "last_import", res, org)
print(f"  {res['lignes_conservees']:,} lignes conservées, {res['produits_nouveaux']} produits, {res['semaines']} semaines")
print("Calcul des prévisions…")
print(" ", run_pipeline(engine, org_id=org))
if args.demo_stock:
    products, fc = list_products(engine, org), load_forecasts(engine, org)
    save_stock(engine, make_demo_stock(products, fc), org)
    print("  Commandes recalculées avec le stock de démonstration :", refresh_orders(engine, org))
print("Terminé. Connectez-vous à l'interface avec les identifiants ci-dessus.")

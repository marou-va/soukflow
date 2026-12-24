"""Rebuild the product tables from the latest file of each shop, after a change of the matching rules.

When a rule changes, a product may get a new product_id: its old row would stay beside
the new one. The price history is kept: its key is the shop's own offer number.
"""
import json
import pathlib
from decimal import Decimal

from cassandra.concurrent import execute_concurrent

from connection import open_cluster
from load import latest_files, main

TABLES = ("products_by_category", "products_by_brand", "offers_by_product")
files = latest_files("data")
if not files:
    raise SystemExit("No data file: tables left as they are.")
cluster = open_cluster()
session = cluster.connect("soukflow")
for t in TABLES:
    session.execute(f"TRUNCATE {t}", timeout=60)
cluster.shutdown()
for f in files:
    print(f.name, end=": ", flush=True)
    main(f)

estimates = pathlib.Path("data/fair_prices.json")
if estimates.exists():
    cluster = open_cluster()
    session = cluster.connect("soukflow")
    known = {r.product_id for r in session.execute("SELECT DISTINCT product_id FROM offers_by_product")}
    save = session.prepare("UPDATE offers_by_product SET fair_price=?, fair_low=?, fair_high=? WHERE product_id=?")
    prices = json.loads(estimates.read_text(encoding="utf-8"))["prices"]
    # An estimate without offers would create an empty product.
    todo = [(i, f) for i, f in prices.items() if i in known]
    execute_concurrent(session, [(save, (*(Decimal(str(f[k])) for k in ("fair", "low", "high")), i)) for i, f in todo], concurrency=32, raise_on_first_error=True)
    print(f"{len(todo)} fair prices loaded, {len(prices) - len(todo)} without a product")
    cluster.shutdown()

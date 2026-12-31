"""Bring the product tables in line with the latest file of each shop, without ever emptying the shop.

New rows are written first, then the rows that no file contains are deleted. If it stops half-way, the shop
still has its products and a second run finishes the work. The price history is kept: its key is the shop's own offer number.
"""
import json
import pathlib

from connection import open_cluster, write_all
from load import keys, latest_files, main, read_files
from prices import save
from summary import write

ROOT = pathlib.Path(__file__).parents[1]
KEYS = {"products_by_category": ("category", "bucket", "product_id"), "products_by_brand": ("category", "brand", "product_id"),
        "offers_by_product": ("product_id", "shop", "offer_id"),
        "offers_by_category": ("category", "bucket", "product_id", "shop", "offer_id")}


def clean(session, wanted):
    """Delete what the files no longer contain."""
    todo = []
    for table, columns in KEYS.items():
        delete = session.prepare(f"DELETE FROM {table} WHERE {' AND '.join(c + '=?' for c in columns)}")
        found = {tuple(r) for r in session.execute(f"SELECT {', '.join(columns)} FROM {table}")}
        todo += [(delete, k) for k in found - wanted[table] if None not in k]
    gone = session.prepare("DELETE FROM offers_by_product WHERE product_id=?")  # also removes the static estimate
    ids = {k[0] for k in wanted["offers_by_product"]}
    todo += [(gone, (r.product_id,)) for r in session.execute("SELECT DISTINCT product_id FROM offers_by_product") if r.product_id not in ids]
    write_all(session, todo)
    return len(todo)


def reload():
    files = latest_files(ROOT / "data")
    if not files:
        raise SystemExit("No data file: tables left as they are.")
    wanted = {t: set() for t in KEYS}
    print(", ".join(f.name for f in files), flush=True)
    rows = read_files(files)
    main(rows)
    for r in rows:
        for table, key in keys(r).items():
            wanted[table].add(key)
    cluster = open_cluster()
    session = cluster.connect("soukflow")
    print(f"{clean(session, wanted)} old rows deleted")
    estimates = ROOT / "data" / "fair_prices.json"
    if estimates.exists():
        written, orphans = save(session, json.loads(estimates.read_text(encoding="utf-8"))["prices"])
        print(f"{written} fair prices loaded, {orphans} without a product")
    cluster.shutdown()
    print("%d shelves, %d products in the shop" % write())


if __name__ == "__main__":
    reload()

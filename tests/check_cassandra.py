"""Cassandra must give exactly the same search results as the files. Needs Cassandra running."""
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "search")]
from catalog import from_cassandra, from_files  # noqa: E402
from measure import QUERIES  # noqa: E402
from search import search  # noqa: E402

start = time.time()
base = from_cassandra()
print(f"{len(base)} products read from Cassandra in {time.time() - start:.1f} s (connection included)")
files = from_files()
key = lambda products: {p["id"]: {**p, "offers": [(o["shop"], o["price"], o["in_stock"]) for o in p["offers"]]} for p in products}
ids = lambda q, products: [r["product"]["id"] for r in search(q, products)[2]]
same = sum(ids(q, base) == ids(q, files) for q in QUERIES)
print("same products:", key(base) == key(files), f"| same rankings: {same}/{len(QUERIES)}")
sys.exit(0 if key(base) == key(files) and same == len(QUERIES) else 1)

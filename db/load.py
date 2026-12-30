"""Load a JSONL batch into Cassandra. Running it twice creates no duplicates.

Usage: python db/load.py data/ultrapc_YYYY-MM-DD.jsonl
"""
import datetime as dt
import json
import pathlib
import re
import sys
import zlib
from decimal import Decimal

from cassandra.concurrent import execute_concurrent
from cassandra.query import UNSET_VALUE

from connection import open_cluster

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "matching"))
from match import config_key, features, normalise, phone_key, reference_key  # noqa: E402

BUCKETS = 4
# Shops put spare parts beside the products: a word that starts the name of an accessory.
PARTS = {"bike": r"gachette|kit|pedales", "scooter": r"casque|set|housse", "tent": r"pompe|tapis|housse|double-toit|kit|filet|haubans|sardines|mats",
         "sunglasses": r"etui|boite", "speaker": r"support"}
COMPUTING = {"laptop", "portable_monitor", "mini_pc"}


def is_ean13(code):
    """EAN-13 is the barcode number: identical in every shop, so ideal for matching."""
    if len(code) != 13 or not code.isdigit():
        return False
    d = [int(c) for c in code]
    return (sum(d[0:12:2]) + 3 * sum(d[1:12:2]) + d[12]) % 10 == 0


def product_id(r):
    """Offers of the same product share this id, so Cassandra stores them together."""
    if r["category"] in COMPUTING:
        key = reference_key(r["name"])  # first: every shop writes it, few give the barcode
        if key:
            return key
    if is_ean13(r["sku"]):
        return f"ean:{r['sku']}"
    if r["category"] == "phone":
        return phone_key(r["name"]) or f"{r['shop']}:{r['offer_id']}"
    if r["category"] not in COMPUTING:
        return f"{r['shop']}:{r['offer_id']}"
    return config_key(r["name"]) or f"{r['shop']}:{r['offer_id']}"


def bucket(pid):
    # crc32 always gives the same result; Python's hash() changes at every run.
    return zlib.crc32(pid.encode()) % BUCKETS


def category(r):
    # Shops misfile products: UltraPC lists the Mac Mini, a desktop, under laptops.
    if r["specs"].get("Type de produit") == "Mini PC":
        return "mini_pc"
    name = r["name"].lower()
    if r["category"] == "laptop" and re.search(r"\bsac\b|housse|sacoche|\btable\b|\bsupport\b", name) and not features(name)["cpu_family"]:
        return "accessory"
    first = re.sub(r"^\d+ ", "", normalise(name)).split()[0]
    if re.fullmatch(PARTS.get(r["category"], "-"), first):
        return "accessory"
    if r["category"] == "bike" and first == "trottinette":
        return "scooter"
    if r["category"] == "shoes" and "chaussette" in name:
        return "socks"
    return r["category"]


def latest_files(folder):
    """The last collection of each shop: data/<shop>_<day>.jsonl. A new shop needs no code."""
    last = {}
    for f in sorted(pathlib.Path(folder).glob("*_20??-??-??.jsonl")):
        last[f.stem[:-11]] = f
    return [last[shop] for shop in sorted(last)]


def brand_of(r):
    # Jumia puts "RENEWED" as the brand
    return ((features(r["name"])["brand"] if r["category"] in COMPUTING else None) or r["brand"] or "unknown").upper()


def keys(r):
    """Where this offer is stored: its full key in each product table."""
    pid, c = product_id(r), category(r)
    return {"products_by_category": (c, bucket(pid), pid), "products_by_brand": (c, brand_of(r), pid), "offers_by_product": (pid, r["shop"], r["offer_id"])}


def main(path):
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    cluster = open_cluster()
    s = cluster.connect("soukflow")
    cat = s.prepare("INSERT INTO products_by_category (category,bucket,product_id,name,brand,specs) VALUES (?,?,?,?,?,?)")
    brand = s.prepare("INSERT INTO products_by_brand (category,brand,product_id,name) VALUES (?,?,?,?)")
    offer = s.prepare("INSERT INTO offers_by_product (product_id,shop,offer_id,name,condition,price,in_stock,url,seen_on) VALUES (?,?,?,?,?,?,?,?,?)")
    hist = s.prepare("INSERT INTO price_history_by_offer (shop,offer_id,day,price,in_stock) VALUES (?,?,?,?,?)")
    todo = []
    for r in rows:
        pid, price, day = product_id(r), Decimal(r["price"]), dt.date.fromisoformat(r["day"])
        f, c = features(r["name"]), category(r)
        b = brand_of(r)
        stock = UNSET_VALUE if r["in_stock"] is None else r["in_stock"]  # unknown: write nothing
        todo += [(cat, (c, bucket(pid), pid, r["name"], b, r["specs"])), (brand, (c, b, pid, r["name"])),
                 (offer, (pid, r["shop"], r["offer_id"], r["name"], f["condition"], price, stock, r["url"], day)),
                 (hist, (r["shop"], r["offer_id"], day, price, stock))]
    # Many small writes sent together, not a BATCH: a batch over many partitions overloads one node.
    execute_concurrent(s, todo, concurrency=32, raise_on_first_error=True)
    print(f"{len(rows)} products loaded")
    cluster.shutdown()
    return rows


if __name__ == "__main__":
    main(sys.argv[1])

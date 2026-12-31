"""Load products with their offers, from Cassandra or from the collected files."""
import collections
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "matching"), str(ROOT / "db")]
from match import features, normalise, phone_specs  # noqa: E402

BUCKETS = 4
STATES_NEW = {"ultrapc", "nextlevelpc", "techspace"}
COMPUTING = {"laptop", "portable_monitor", "mini_pc"}
CATEGORIES = ("laptop", "phone", "tablet", "headphones", "watch", "speaker", "powerbank", "tv", "games", "portable_monitor", "mini_pc",
              "jacket", "sweater", "pants", "hat", "gloves", "socks", "fashion", "shoes", "backpack", "sunglasses",
              "bike", "scooter", "fitness", "tent", "sleeping", "ball", "bottle", "sport", "home", "beauty", "baby",
              "tshirt", "shorts", "swimwear", "underwear", "racket", "skate", "camping", "nutrition",
              "desktop", "monitor", "peripheral", "component", "disk", "toy", "graphics", "processor", "motherboard", "memory", "psu", "case", "cooling",
              "keyboard", "mouse", "mousepad", "camera",
              "face", "sun", "body", "hair", "dental", "supplement", "medical", "makeup", "appliance",
              "sofa", "chair", "table", "storage", "bed", "bedding", "light", "kitchen")

ACTIVITIES = {  # activity -> words in the product name
    "running": r"running|jogflow|kiprun|course a pied|ekiden", "randonnée": r"randonn|trek|montagne", "vélo": r"velo|vtt|cyclis",
    "ski": r"\bski|neige|snow", "football": r"foot|gardien", "équitation": r"equitation", "marche": r"\bmarche\b",
    "tennis": r"tennis", "fitness": r"fitness|musculation|cross.?training"}

ACTIVE = {"jacket", "sweater", "pants", "hat", "gloves", "socks", "fashion", "shoes", "backpack", "sunglasses", "tshirt", "shorts", "swimwear", "underwear",
          "racket", "ball", "bottle", "sport", "skate", "watch", "headphones", "camping", "nutrition"}  # shelves where the activity helps to choose
NOTHING = dict.fromkeys(features(""))  # the technical facts of a product that is not a computer


def product(pid, category, offers, brand="", specs=None, fair=None):
    """offers: dicts with shop, name, price, in_stock, url. The cheapest one leads."""
    offers = sorted(offers, key=lambda o: (o["in_stock"] is False, o["price"], o["shop"], o["url"]))  # shop, url: fixed order at equal price
    best = offers[0]
    specs = specs or {}
    if category in COMPUTING:
        f = features(best["name"])
    else:
        size = phone_specs(best["name"]) if category in ("phone", "tablet") else {}
        f = {**NOTHING, **size, "brand": None if brand.lower() in ("", "renewed", "generic", "unknown") else brand.lower(), "audience": (specs.get("audience") or "").split(",") if specs.get("audience") else [],
             "activity": [a for a, words in ACTIVITIES.items() if re.search(words, normalise(best["name"]))] if category in ACTIVE else [],
             "rating": float(specs["rating"]) if specs.get("rating") else None, "reviews": int(specs.get("reviews") or 0)}
    if f.get("audience") and re.search(r"\badultes?\b", normalise(best["name"])) and "enfant" not in normalise(best["name"]):
        f["audience"] = [a for a in f["audience"] if a != "enfant"] or ["homme", "femme"]  # the shop also shows adult hats to children
    if f["condition"] and specs.get("condition"):
        f["condition"] = specs["condition"]
    elif f["condition"] == "new" and best["shop"] not in STATES_NEW and not re.search(r"\bneuf\b", normalise(best["name"])):
        f["condition"] = None  # these shops state "new" on their pages; elsewhere silence proves nothing
    return {"id": pid, "category": category, "name": best["name"], "price": best["price"], "shop": best["shop"],
            "in_stock": best["in_stock"], "url": best["url"], "offers": offers, "fair": fair, **f}


def from_cassandra(categories=CATEGORIES):
    """One reading of Cassandra, for the scripts. The application keeps its connection and reads at each request."""
    from live import Live
    live = Live()
    try:
        return live.shelf(*categories)
    finally:
        live.close()


def from_files():
    """The collected files, before loading. Only to check that Cassandra lost nothing, never to answer a search."""
    from load import latest_files, read_files
    groups = collections.defaultdict(list)
    for r in read_files(latest_files(ROOT / "data")):
        groups[r["product_id"], r["category"]].append({**r, "price": float(r["price"])})
    estimates = ROOT / "data" / "fair_prices.json"  # written by ml/fair_price.py
    fair = json.loads(estimates.read_text(encoding="utf-8"))["prices"] if estimates.exists() else {}
    for offers in groups.values():
        offers.sort(key=lambda r: (r["shop"], r["offer_id"]))  # the order of the rows in Cassandra
    return [product(pid, c, offers, offers[0]["brand"], offers[0]["specs"], fair.get(pid))
            for (pid, c), offers in groups.items() if c in CATEGORIES]

"""Collect facts from Moroccan shops built with WooCommerce (pharmacies, computers): name, brand, barcode, price, stock and link. No image, no description.

These shops run WooCommerce, which publishes the catalogue as JSON at /wp-json/wc/store/v1/products.
Rules read on 2026-12-30: robots.txt allows this address in every shop below, and Paradone asks for 10 seconds between requests.
- Cotepara, Paradone: nothing against collection in their terms of sale.
- Paramise, ParaPromo, PC Store: publish no terms of use; nothing against collection found.
Excluded by their terms: Tangerois, Flormar, Bebemaman, Gaming Store.

Usage: python collector/woocommerce.py [cotepara] [paradone] [paramise] [parapromo] [pcstore] [2026-12-30 --offline]
"""
import datetime as dt
import gzip
import html
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

from classify import computing, pharmacy, plain

UA = "student-price-research-bot/0.1"
DELAY = {"cotepara": 3, "paradone": 10, "paramise": 3, "parapromo": 3, "pcstore": 3}
SIZE = {"cotepara": 20, "paradone": 100, "paramise": 100, "parapromo": 100, "pcstore": 100}  # products per request; Cotepara refuses large pages
ROOT = pathlib.Path(__file__).parents[1] / "data"


def ask(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    for pause in (20, 60, None):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
                return json.loads(gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body)
        except urllib.error.HTTPError:
            raise  # refused or overloaded: stop here, a second run asks only for the missing pages
        except OSError:
            if pause is None:
                raise
            time.sleep(pause)


def facts(p):
    """Keep only what the project uses."""
    price = p["prices"]
    return {"id": p["id"], "name": html.unescape(p["name"]), "sku": p.get("sku") or "", "url": p["permalink"], "in_stock": p["is_in_stock"],
            "price": price["price"], "unit": price["currency_minor_unit"], "currency": price["currency_code"],
            "tags": [html.unescape(t["name"]) for t in p.get("tags", [])],
            "shelves": [html.unescape(c["name"]) for c in p.get("categories", [])], "brand": html.unescape((p.get("brands") or [{"name": ""}])[0]["name"])}


def pages(shop, day, offline):
    folder = ROOT / "raw" / shop
    folder.mkdir(parents=True, exist_ok=True)
    for number in range(1, 1000):
        saved = folder / f"{day}_{number}.json"
        if not saved.exists():
            if offline:
                return
            found = ask(f"https://{shop}.ma/wp-json/wc/store/v1/products?per_page={SIZE[shop]}&page={number}")
            saved.write_text(json.dumps([facts(p) for p in found], ensure_ascii=False), encoding="utf-8")
            print(f"{shop} page {number}: {len(found)}", flush=True)
            time.sleep(DELAY[shop])
        page = json.loads(saved.read_text(encoding="utf-8"))
        yield from page
        if len(page) < SIZE[shop]:
            return


def condition(p):
    """New or refurbished, when the shop says it in its shelves or its labels."""
    said = plain(" | ".join([p["name"], *p["shelves"], *p.get("tags", [])]))
    return "used" if re.search(r"recondition|occasion|comme neuf", said) else "new" if re.search(r"\bneufs?\b", said) else None


def row(shop, p, day):
    price = int(p["price"] or 0) / 10 ** p["unit"]
    if price <= 0 or p["currency"] != "MAD" or not p["name"].strip():
        return None
    shelf = (computing if shop == "pcstore" else pharmacy)(p["name"], p["shelves"])
    if not shelf:
        return None
    name, state = p["name"].strip(), condition(p) if shop == "pcstore" else None
    if state == "used" and "recondition" not in plain(name):
        name += " (reconditionné)"  # the shop says it beside the name; never compare it with a new one
    return {"shop": shop, "offer_id": str(p["id"]), "sku": "" if shop == "pcstore" else p["sku"].strip(), "category": shelf, "name": name,
            "brand": p["brand"], "price": f"{price:.2f}", "currency": "MAD", "in_stock": p["in_stock"], "url": p["url"], "day": day, "specs": {"condition": state} if state else {}}


def main():
    day = next((a for a in sys.argv[1:] if a[:2] == "20"), dt.date.today().isoformat())
    for shop in [a for a in sys.argv[1:] if a in DELAY] or list(DELAY):
        rows = {r["offer_id"]: r for p in pages(shop, day, "--offline" in sys.argv) if (r := row(shop, p, day))}
        out = ROOT / f"{shop}_{day}.jsonl"
        out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows.values()), encoding="utf-8")
        print(f"{out.name}: {len(rows)} products")


if __name__ == "__main__":
    main()

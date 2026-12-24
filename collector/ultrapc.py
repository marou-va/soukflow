"""Collect a SMALL batch of facts (name, price, specs) from UltraPC.

No images or descriptions are stored. One request every 2 seconds.
Usage: python collector/ultrapc.py
"""
import datetime as dt
import html
import json
import pathlib
import re
import time
import urllib.request

UA = "student-price-research-bot/0.1"
DELAY = 2
# our category -> (listing page, number of products)
LISTINGS = {
    "laptop": ("https://www.ultrapc.ma/19-pc-portables", 14),
    "portable_monitor": ("https://www.ultrapc.ma/273-moniteurs-portables", 4),
}


def fetch(url):
    time.sleep(DELAY)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8", "replace")


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def product_links(page):
    """Links of the products in the list itself, not those in the menus."""
    start = page.find('id="js-product-list"')
    if start < 0:
        raise ValueError("product list not found: the page layout has changed")
    cards = re.findall(r"<article.*?</article>", page[start:], re.S)
    links = []
    for card in cards:
        m = re.search(r'href="(https://www\.ultrapc\.ma/[^"/]+/\d+-[^"#?]+\.html)', card)
        if m and m.group(1) not in links:
            links.append(m.group(1))
    return links


def parse_product(page, url, category):
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        try:
            ld = json.loads(block, strict=False)
        except json.JSONDecodeError:
            continue
        if isinstance(ld, dict) and ld.get("@type") == "Product":
            break
    else:
        raise ValueError("no product data")
    offer = ld["offers"]
    pairs = re.findall(r"<dt[^>]*>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>", page, re.S)
    specs = {clean(k): clean(v) for k, v in pairs}
    brand = ld.get("brand") or {}
    brand = brand.get("name") if isinstance(brand, dict) else brand
    return {
        "shop": "ultrapc",
        "offer_id": re.search(r"/(\d+)-[^/]+$", url).group(1),
        "sku": str(ld.get("sku") or ""),
        "category": category,
        "name": clean(ld["name"]),
        "brand": clean(brand or specs.get("Marque") or "unknown"),
        "price": str(offer["price"]),
        "currency": offer["priceCurrency"],
        "in_stock": offer.get("availability", "").endswith("InStock"),
        "specs": specs,
        "url": url,
        "day": dt.date.today().isoformat(),
    }


def main():
    rows, errors = [], []
    for category, (listing, limit) in LISTINGS.items():
        for url in product_links(fetch(listing))[:limit]:
            try:
                rows.append(parse_product(fetch(url), url, category))
            except Exception as e:  # keep going, but report every failure
                errors.append((url, repr(e)))
    out = pathlib.Path("data") / f"ultrapc_{dt.date.today()}.jsonl"
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"{len(rows)} products saved to {out}, {len(errors)} errors")
    for e in errors:
        print("ERROR", *e)


if __name__ == "__main__":
    main()

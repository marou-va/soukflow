"""Collect small batches of facts from listing pages (Decathlon, Next Level PC).

Only name, brand, price, stock, rating and link: no image, no description.
One request every 2 seconds. Terms read on 2026-12-24:
- Decathlon: nothing against collection in its terms of use.
- Next Level PC: forbids "massive" automated extraction, so 2 pages only.
Excluded by their terms: Setup Game, Tera, Mediazone, Micromagma, Iris.

Usage: python collector/listings.py [decathlon] [nextlevelpc] [--offline]
"""
import datetime as dt
import html
import json
import pathlib
import re
import sys
import time
import urllib.request

UA, DELAY = "student-price-research-bot/0.1", 2
D, N = "https://www.decathlon.ma/", "https://nextlevelpc.ma/"
PAGES = {  # shop -> (page, category, audience)
    "decathlon": [(D + "4917-gants-hommes", "gloves", "homme"), (D + "6710-gants-femmes", "gloves", "femme"),
                  (D + "5214-gants-et-moufles-enfants", "gloves", "enfant"),
                  (D + "4914-vestes-hommes", "jacket", "homme"), (D + "6511-doudounes-randonnee-femmes", "jacket", "femme"),
                  (D + "5023-vestes-doudounes-enfants", "jacket", "enfant"),
                  (D + "4897-chaussures-hommes", "shoes", "homme"), (D + "3695-chaussures-femmes", "shoes", "femme"),
                  (D + "5039-chaussures-enfants", "shoes", "enfant"),
                  (D + "5227-sac-a-dos-et-sac-de-sport", "backpack", None),
                  (D + "4318-chaussures-running-homme", "shoes", "homme"),
                  (D + "4319-chaussures-running-femme", "shoes", "femme"),
                  (D + "6493-chaussures-randonnee-hommes", "shoes", "homme"),
                  (D + "6495-chaussures-randonnee-femmes", "shoes", "femme"),
                  (D + "6494-chaussures-randonnee-enfants", "shoes", "enfant"),
                  (D + "6513-doudounes-randonnee-hommes", "jacket", "homme"),
                  (D + "4911-sweats-pulls-hommes", "sweater", "homme"),
                  (D + "3723-sweats-pulls-femmes", "sweater", "femme"),
                  (D + "5025-pulls-sweats-polaires-enfants", "sweater", "enfant"),
                  (D + "6469-polaires-randonnee-hommes", "sweater", "homme"),
                  (D + "6470-polaires-randonnee-femmes", "sweater", "femme"),
                  (D + "3713-leggings-femmes", "pants", "femme"),
                  (D + "5026-leggins-pantalons-enfants", "pants", "enfant"),
                  (D + "4922-bonnets-hommes", "hat", "homme"),
                  (D + "6711-bonnets-femmes", "hat", "femme"),
                  (D + "4920-casquettes-chapeaux-hommes", "hat", "homme"),
                  (D + "6707-casquettes-femmes", "hat", "femme"),
                  (D + "5212-casquettes-et-chapeaux-enfants", "hat", "enfant"),
                  (D + "6529-sacs-a-dos-5-a-20-litres", "backpack", None),
                  (D + "6530-sacs-a-dos-21-a-40-litres", "backpack", None),
                  (D + "6528-sac-a-dos-41-litres-et-plus", "backpack", None),
                  (D + "5935-velos", "bike", None),
                  (D + "3787-velos-enfant", "bike", "enfant"),
                  (D + "4203-trottinettes", "scooter", None),
                  (D + "6532-tente-abri", "tent", None),
                  (D + "6565-dormir", "sleeping", None),
                  (D + "5575-materiel-musculation-et-crosstraining", "fitness", None),
                  (D + "4681-tapis-roulant", "fitness", None),
                  (D + "4688-velos-d-appartement", "fitness", None),
                  (D + "5216-ballons", "ball", None),
                  (D + "4813-montres-et-chronometres", "watch", None),
                  (D + "4812-ecouteurs", "headphones", None),
                  (D + "4817-lunettes-de-soleil", "sunglasses", None),
                  (D + "4826-gourdes-et-shakers", "bottle", None)],
    "nextlevelpc": [(N + "237-pc-portables", "laptop", None), (N + "237-pc-portables?page=2", "laptop", None)],
}


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def first(pattern, text):
    m = re.search(pattern, text, re.S)
    return m.group(1) if m else None


def parse_decathlon(card):
    link = first(r'href="?(https://www\.decathlon\.ma/p/[^"\s>]+)', card)
    return {
        "offer_id": first(r"/p/(\d+-\d+)", link or ""), "url": link,
        "name": clean(first(r"<h2[^>]*>(.*?)</h2>", card) or ""),
        "brand": clean(first(r'data-testid="product-card-brand"[^>]*>(.*?)</p>', card) or ""),
        "price": first(r'data-testid="current-price"\s+data-value="([\d.]+)"', card),
        "rating": first(r'data-testid="rating-value">([\d.]+)', card),
        "reviews": first(r"from (\d+) reviews", card), "in_stock": None}


def parse_nextlevelpc(card):
    # The longest image text is the full product name; the first one is cut short.
    names = [clean(x) for x in re.findall(r'\balt="([^"]*)"', card)] + [clean(first(r"<h\d[^>]*>(.*?)</h\d>", card) or "")]
    link = first(r'href="(https://nextlevelpc\.ma/[^"/]+/\d+-[^"]+\.html)"', card)
    price = first(r'class="price"[^>]*>(.*?)</', card)
    text = clean(card).upper()
    return {
        "offer_id": first(r'data-id-product="(\d+)"', card), "url": link, "name": max(names, key=len), "brand": "",
        "price": re.sub(r"[^\d,]", "", clean(price)).replace(",", ".") if price and "MAD" in clean(price) else None,
        "in_stock": True if "EN STOCK" in text else False if "RUPTURE" in text else None}


PARSERS = {"decathlon": parse_decathlon, "nextlevelpc": parse_nextlevelpc}


def parse_page(shop, page, category, audience, day):
    rows, skipped = [], 0
    # The page also lists clean titles for search engines, better than image texts.
    titles = {k: clean(v) for v, k in re.findall(r'"name":\s*"((?:[^"\\]|\\.)*)",\s*"url":\s*"https://nextlevelpc\.ma/[^"/]+/(\d+)-', page)}
    for card in re.findall(r"<article\b.*?</article>", page, re.S):
        r = PARSERS[shop](card)
        r["name"] = titles.get(r["offer_id"], r["name"]).replace('\\"', '"').replace("\\/", "/")
        if not (r["offer_id"] and r["name"] and r["price"] and r["url"]):
            skipped += 1
            continue
        extra = {"audience": audience, "rating": r.pop("rating", None), "reviews": r.pop("reviews", None)}
        rows.append({"shop": shop, "sku": "", "category": category, "currency": "MAD", "day": day,
                     "specs": {k: v for k, v in extra.items() if v}, **r})
    return rows, skipped


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    offline, day = "--offline" in sys.argv, dt.date.today().isoformat()
    for shop in [a for a in sys.argv[1:] if a in PAGES] or list(PAGES):
        raw = pathlib.Path("data/raw") / shop
        raw.mkdir(parents=True, exist_ok=True)
        rows, skipped = {}, 0
        for n, (url, category, audience) in enumerate(PAGES[shop], 1):
            saved = raw / f"{day}_{n}.html"
            if not offline and not saved.exists():  # stopped half-way: only ask for the missing pages
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=25) as r:
                    saved.write_text(r.read().decode("utf-8", "replace"), encoding="utf-8")
                time.sleep(DELAY)
            found, bad = parse_page(shop, saved.read_text(encoding="utf-8"), category, audience, day)
            skipped += bad
            print(f"  {shop} {category} {audience or ''}: {len(found)}")
            for r in found:
                known = rows.setdefault(r["offer_id"], r)
                # Adult gloves are on both the men's and women's shelves: keep the two.
                groups = known["specs"].get("audience", "")
                if audience and audience not in groups.split(","):
                    known["specs"]["audience"] = f"{groups},{audience}".strip(",")
        out = pathlib.Path("data") / f"{shop}_{day}.jsonl"
        out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows.values()), encoding="utf-8")
        print(f"{len(rows)} products saved to {out}, {skipped} cards skipped")


if __name__ == "__main__":
    main()

"""Collect small batches of facts from listing pages (Decathlon, IKEA, Next Level PC).

Only name, brand, price, stock, rating and link: no image, no description.
One request every 2 seconds. Terms read on 2026-12-24:
- Decathlon: nothing against collection in its terms of use.
- IKEA Morocco (read on 2026-12-30): its terms only cover sales, and robots.txt allows the shelves.
- Techspace (read on 2026-12-30): its terms only cover sales, and robots.txt allows /collections/ and /products/.
- King Jouet Maroc (read on 2026-12-30): its terms only cover sales, and robots.txt allows the shelves.
- Next Level PC: forbids "massive" automated extraction, so 2 pages only.
Excluded by their terms: Setup Game, Tera, Mediazone, Micromagma, Iris, Electrosalam, Electro Bousfiha, Livremoi,
Kitea, Mobilia, Marwa, Orchestra, Marjane Mall, Phone Access.

Usage: python collector/listings.py [decathlon] [ikea] [techspace] [kingjouet] [nextlevelpc] [2026-12-30 --offline]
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

from classify import shelf_of

UA, DELAY = "student-price-research-bot/0.1", 2
DEPTH = {"decathlon": 40, "ikea": 1, "techspace": 40, "kingjouet": 460, "nextlevelpc": 1}  # most pages to read in a shelf; the shop answers 404 after the last one
D, N, I = "https://www.decathlon.ma/", "https://nextlevelpc.ma/", "https://www.ikea.com/ma/fr/cat/"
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
                  (D + "4826-gourdes-et-shakers", "bottle", None),
                  (D + "6579-gourdes-isotherme", "bottle", None),
                  (D + "4901-chaussettes-hommes", "socks", "homme"),
                  (D + "3698-chaussettes-femmes", "socks", "femme"),
                  (D + "5213-chaussettes-enfants", "socks", "enfant"),
                  (D + "6484-chaussettes-randonnee-et-trek", "socks", None),
                  (D + "3998-chaussures-de-football", "shoes", None),
                  (D + "4241-chaussures-de-tennis", "shoes", None),
                  (D + "6488-bottes-impermeables", "shoes", None),
                  (D + "6651-chaussures-de-marche", "shoes", None),
                  (D + "6650-chaussures-running-enfant", "shoes", "enfant"),
                  (D + "4841-chaussures-bebe", "shoes", "enfant"),
                  (D + "4823-sac-de-sport", "backpack", None),
                  (D + "6526-sacoches-bananes-randonnee", "backpack", None),
                  (D + "4684-velos-elliptiques", "fitness", None),
                  (D + "3940-yoga", "fitness", None),
                  (D + "4289-pilates-gym-douce", "fitness", None),
                  # Mixed shelves: the type of product is read in its name.
                  (D + "4905-vetements-hommes", None, "homme"),
                  (D + "6703-vetements-femmes", None, "femme"),
                  (D + "5230-vetements-enfants", None, "enfant"),
                  (D + "6171-vetements-running-homme", None, "homme"),
                  (D + "6162-vetements-running-femme", None, "femme"),
                  (D + "4007-vetements-football", None, None),
                  (D + "6466-vetements-randonnee-et-trekking", None, None),
                  (D + "3816-ski", None, None),
                  (D + "4443-maillots-de-bain-natation", None, None),
                  (D + "4450-equipements-natation", None, None),
                  (D + "6772-sports-de-raquette", None, None),
                  (D + "4667-padel", None, None),
                  (D + "3933-rollers", None, None),
                  (D + "3832-skateboard-longboards-waveboards", None, None),
                  (D + "3951-trampolines", None, None),
                  (D + "5095-velos-et-materiels", None, None),
                  (D + "6537-equipements-randonnee-et-trekking", None, None),
                  (D + "6562-meubles-de-camping", None, None),
                  (D + "4809-lampes-et-chargeurs", None, None),
                  (D + "4824-nutrition-et-soin", None, None),
                  (D + "6776-sports-collectifs", None, None),
                  (D + "5223-bebe", None, "enfant")],
    "ikea": [(I + slug + "/", category, None) for category, slug in
             (line.split() for line in (pathlib.Path(__file__).parent / "ikea_shelves.txt").read_text(encoding="utf-8").splitlines()[1:])],
    "techspace": [("https://techspace.ma/collections/" + slug, category, None) for category, slugs in {
        "laptop": ("pc-portable", "pc-portable-gamer", "pc-portable-multimedia"), "desktop": ("pc-gamer", "workstation", "setup-complet"),
        "monitor": ("ecran",), "headphones": ("casque",), "speaker": ("enceinte",), "chair": ("chaise-gamer", "chaise-bureau"),
        "table": ("bureau-gaming",), "games": ("consoles", "playstation-5", "manettes", "volant-pc"),
        "keyboard": ("clavier", "pack-claviers-souris"), "mouse": ("souris",), "mousepad": ("tapis-de-souris",), "camera": ("webcam", "microphone"),
        "peripheral": ("tablette-graphique", "supports-pc-portable", "station-daccueil-et-hub-usb", "carte-son"),
        "graphics": ("carte-graphique",), "processor": ("processeurs",), "motherboard": ("carte-mere",), "memory": ("memoire-vive",), "psu": ("alimentation",),
        "case": ("boitier-pc",), "cooling": ("refroidissement",),
        "disk": ("disque-ssd", "disques-dur", "stockage-externe", "cle-usb"), "backpack": ("sac-ordinateur-portable",),
    }.items() for slug in slugs],
    "kingjouet": [("https://king-jouet.ma/categorie-produit/" + slug + "/", "toy", None) for slug in ("categorie", "plein-air")],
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


def parse_ikea(card):
    text = clean(card)
    link = first(r'href="(https://www\.ikea\.com/ma/fr/p/[^"]+)"', card)
    review = re.search(r"Avis: ([\d.,]+) sur 5 étoiles\. Nombre total d.avis: \((\d+)\)", text)
    return {
        "offer_id": first(r'data-product-number="(\w+)"', card), "url": link,
        "name": clean(first(r'<img class="plp-image plp-product__image" alt="([^"]*)"', card) or ""), "brand": "IKEA",
        "price": first(r'data-price="([\d.]+)" data-currency="MAD"', card),
        "rating": review and review[1].replace(",", "."), "reviews": review and review[2], "in_stock": None}


def parse_techspace(card):
    link = first(r'href="(?:/collections/[^"/]+)?(/products/[^"?]+)', card)
    price = clean(first(r'product-item__price-list.*?</span>([\d.,\s]+dh)', card) or first(r'product-item__price-list[^>]*>.*?<span class="price[^>]*>([\d.,\s]+dh)', card) or "")
    # The shop cuts long titles; the text of the image has the full name, followed by a slogan.
    name = clean(first(r'class="product-item__title [^>]*>(.*?)</a>', card) or "")
    if name.endswith("..."):
        name = re.sub(r"\s+Prix Maroc$|\s+Casablanca$", "", clean(first(r'alt="([^"]*)"', card) or "")) or name
    stock = clean(first(r'product-item__inventory[^>]*>([^<]*)', card) or "").lower()
    return {
        "offer_id": first(r'name="product-id" value="(\d+)"', card), "url": link and "https://techspace.ma" + link,
        "name": name, "brand": clean(first(r'class="product-item__vendor[^>]*>(.*?)</a>', card) or ""),
        "price": re.sub(r"[^\d.]", "", price), "in_stock": True if "en stock" in stock else False if "rupture" in stock else None}


def parse_kingjouet(card):
    prices = re.findall(r"<bdi>([\d\s.,\u202f\xa0]+)(?:&nbsp;|\s)*<span", card)  # the last one is the price after the discount
    price = re.sub(r"[^\d,.]", "", prices[-1]) if prices else ""
    return {
        "offer_id": first(r"\bpost-(\d+)", card), "url": first(r'<a href="(https://king-jouet\.ma/[^"]+)"', card),
        "name": clean(first(r'aria-label="([^"]*)"', card) or ""), "brand": "",
        "price": re.sub(r"[.,](?=\d{3})", "", price).replace(",", "."), "in_stock": "outofstock" not in card.split(">", 1)[0]}


# How to cut a page into product cards, and to recognise a product in it.
ARTICLE = r"<article\b.*?</article>"
CARDS = {"kingjouet": r'<li class="[^"]*\btype-product\b.*?</li>',
         "techspace": r'<div class="product-item product-item--vertical.*?</form>',
         "ikea": r'<div class="plp-mastercard plp-fragment-wrapper.*?(?=<div class="plp-mastercard plp-fragment-wrapper|<footer|\Z)'}
IDS = {"kingjouet": r'<li class="[^"]*\bpost-(\d+)', "techspace": r'name="product-id" value="(\d+)"', "decathlon": r"/p/(\d+-\d+)", "ikea": r'data-product-number="(\w+)"'}
PARSERS = {"kingjouet": parse_kingjouet, "techspace": parse_techspace, "ikea": parse_ikea, "decathlon": parse_decathlon, "nextlevelpc": parse_nextlevelpc}


def parse_page(shop, page, category, audience, day):
    rows, skipped = [], 0
    # The page also lists clean titles for search engines, better than image texts.
    titles = {k: clean(v) for v, k in re.findall(r'"name":\s*"((?:[^"\\]|\\.)*)",\s*"url":\s*"https://nextlevelpc\.ma/[^"/]+/(\d+)-', page)}
    for card in re.findall(CARDS.get(shop, ARTICLE), page, re.S):
        r = PARSERS[shop](card)
        r["name"] = titles.get(r["offer_id"], r["name"]).replace('\\"', '"').replace("\\/", "/")
        if not (r["offer_id"] and r["name"] and r["price"] and r["url"]):
            skipped += 1
            continue
        extra = {"audience": audience, "rating": r.pop("rating", None), "reviews": r.pop("reviews", None)}
        rows.append({"shop": shop, "sku": "", "category": shelf_of(shop, r["name"], category), "currency": "MAD", "day": day,
                     "specs": {k: v for k, v in extra.items() if v}, **r})
    return rows, skipped


def ask(url):
    """The page, or None after the end of the shelf."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    for pause in (20, 60, None):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                body = r.read()
                return (gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise  # refused or overloaded: stop here, a second run asks only for the missing pages
        except OSError:  # slow shop or lost network: wait longer each time, then stop
            if pause is None:
                raise
            time.sleep(pause)


def shelf_pages(shop, url, n, raw, day, offline):
    """The pages of a shelf, one by one, until nothing new appears."""
    seen = set()
    for page in range(1, DEPTH[shop] + 1):
        saved = raw / (f"{day}_{n}.html" if shop == "nextlevelpc" else f"{day}_{url.rstrip('/').rsplit('/', 1)[1]}_{page}.html")
        if not saved.exists():
            if offline:
                return
            text = ask(url if page == 1 else f"{url}page/{page}/" if shop == "kingjouet" else f"{url}?page={page}")
            time.sleep(DELAY)
            if shop in IDS:  # keep only the product cards: the rest of the page is 20 times bigger
                text = "\n".join(re.findall(CARDS.get(shop, ARTICLE), text or "", re.S))
            saved.write_text(text or "", encoding="utf-8")
        text = saved.read_text(encoding="utf-8")
        ids = set(re.findall(IDS[shop], text)) if shop in IDS else set()
        if not text or (shop in IDS and not ids - seen):
            return
        seen |= ids
        yield text


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    offline = "--offline" in sys.argv
    day = next((a for a in sys.argv[1:] if a[:2] == "20"), dt.date.today().isoformat())
    for shop in [a for a in sys.argv[1:] if a in PAGES] or list(PAGES):
        raw = pathlib.Path("data/raw") / shop
        raw.mkdir(parents=True, exist_ok=True)
        rows, skipped = {}, 0
        for n, (url, category, audience) in enumerate(sorted(PAGES[shop], key=lambda p: p[1] is None), 1):  # precise shelves first: they know the kind better than the name does
            found = []
            for text in shelf_pages(shop, url, n, raw, day, offline):
                more, bad = parse_page(shop, text, category, audience, day)
                found, skipped = found + more, skipped + bad
            print(f"  {n}/{len(PAGES[shop])} {url.rstrip('/').rsplit('/', 1)[1]}: {len(found)}", flush=True)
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

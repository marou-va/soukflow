"""Collect names and prices from a few Jumia listing pages (one request per page).

Jumia's robots.txt allows bots that identify themselves with a contact.
The contact is read from the JUMIA_CONTACT variable and is never stored.

PowerShell:
    $env:JUMIA_CONTACT = "you@example.com"
    .venv\\Scripts\\python collector\\jumia.py
"""
import datetime as dt
import html
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

DELAY = 3
# listing -> pages to read. The category comes from each card, not from the page.
J = "https://www.jumia.ma/"
LISTINGS = {J + "pc-portables/": 20, J + "telephone-tablette/": 20, J + "ordinateurs-accessoires-informatique/": 10,
            J + "electronique/": 15, J + "jeux-videos-consoles/": 10, J + "maison-cuisine-jardin/": 15,
            J + "fashion-mode/": 15, J + "beaute-hygiene-sante/": 10, J + "sports-loisirs/": 10, J + "bebe-puericulture/": 10}
# Pattern in Jumia's own category path -> our category. The first match wins, so the precise ones come first.
CATEGORIES = (
    (r"/Laptops\b", "laptop"), (r"Mobile Phones|Smartphones", "phone"), (r"/Tablets\b(?!/Laptops|.*/Laptops)", "tablet"),
    (r"Smart Watch(es)?$|Watches", "watch"), (r"Head(sets|phones)|Earbuds|Earphones", "headphones"),
    (r"Speakers", "speaker"), (r"Power Banks", "powerbank"), (r"Televisions|\bTVs?\b", "tv"),
    (r"^(Video Games|Gaming)", "games"), (r"^(Home|Garden)", "home"), (r"^(Health|Beauty)", "beauty"),
    (r"^Baby", "baby"), (r"^(Fashion|Clothing)", "fashion"), (r"^Sport", "sport"))
IGNORED = r"Accessories/(Cases|Smart Watch Accessories)|Tablet Accessories|Virtual Reality|Mobile Phone Accessories"


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def parse_price(text):
    """'3,999.00 Dhs' -> '3999.00'. A price range has two numbers: refused."""
    found = re.findall(r"\d[\d,]*(?:\.\d+)?", text)
    return found[0].replace(",", "") if len(found) == 1 else None


def parse_listing(page, day):
    rows, skipped = [], []
    for card in re.findall(r"<article\b.*?</article>", page, re.S):
        # The first link of a card may be the login page: only "core" is the product.
        tag = next((t for t in re.findall(r"<a\b[^>]*>", card) if re.search(r'class="core"', t)), "")
        attr = lambda k: html.unescape((re.search(rf'\b{k}="([^"]*)"', tag) or ["", ""])[1])
        name = re.search(r'<(h3|div)[^>]*class="name[^"]*"[^>]*>(.*?)</\1>', card, re.S)
        price = re.search(r'<div[^>]*class="prc[^"]*"[^>]*>(.*?)</div>', card, re.S)
        # Use the displayed price: data-gtm-price is NOT in dirhams.
        shown = clean(price.group(1)) if price else ""
        value = parse_price(shown) if "Dhs" in shown else None
        if not (attr("data-gtm-id") and attr("href") and name and value):
            skipped.append(clean(card)[:100])
            continue
        path = attr("data-gtm-category")
        category = None if re.search(IGNORED, path) else next((c for p, c in CATEGORIES if re.search(p, path)), None)
        if not category:
            skipped.append(f"other category ({path}): " + clean(name.group(2))[:60])
            continue
        rows.append({
            "shop": "jumia", "offer_id": attr("data-gtm-id"), "sku": "", "category": category,
            "name": clean(name.group(2)), "brand": attr("data-gtm-brand"), "price": value, "currency": "MAD",
            "in_stock": None, "specs": {}, "url": "https://www.jumia.ma" + attr("href"), "day": day,
        })
    return rows, skipped


def main():
    offline = "--offline" in sys.argv  # re-read saved pages, without contacting Jumia
    contact = os.environ.get("JUMIA_CONTACT", "").strip()
    if not contact and not offline and sys.stdin.isatty():
        contact = input("Ton e-mail (envoye seulement a Jumia, jamais enregistre) : ").strip()
    if not contact and not offline:
        sys.exit("Set JUMIA_CONTACT first: Jumia requires a contact in each request.")
    agent = f"student-price-research-bot/0.1 (contact: {contact})"
    raw = pathlib.Path("data/raw/jumia")
    raw.mkdir(parents=True, exist_ok=True)
    if offline:
        files = sorted(raw.glob("*_*.html"), key=lambda f: (f.name[:10], int(f.stem.split("_")[1])))
        if not files:
            sys.exit("No saved page.")
        day = files[-1].name.split("_")[0]
        pages = [f.read_text(encoding="utf-8") for f in files if f.name.startswith(day)]
    else:
        day, pages, n = dt.date.today().isoformat(), [], 0
        for shelf, last in LISTINGS.items():
            for number in range(1, last + 1):
                n += 1
                # Kept locally: a parsing bug can be fixed, or a cut collection finished, without asking Jumia again.
                saved = raw / f"{day}_{n}.html"
                if not saved.exists():
                    req = urllib.request.Request(shelf if number == 1 else f"{shelf}?page={number}", headers={"User-Agent": agent})
                    try:
                        with urllib.request.urlopen(req, timeout=40) as r:
                            saved.write_text(r.read().decode("utf-8", "replace"), encoding="utf-8")
                    except urllib.error.HTTPError as e:
                        if e.code != 404:  # refused or overloaded: never insist
                            sys.exit(f"Jumia answers {e.code}. Stopped; run again later to continue.")
                        saved.write_text("", encoding="utf-8")
                    except OSError as e:
                        sys.exit(f"Connection lost ({e}). Run again: it continues where it stopped.")
                    print(f"{shelf.split('/')[3]} page {number}/{last}", flush=True)
                    time.sleep(DELAY)
                pages.append(saved.read_text(encoding="utf-8"))
                if "<article" not in pages[-1]:  # end of the shelf
                    n += last - number  # keep the same file numbers at each run
                    break
    rows, skipped = {}, []
    for n, page in enumerate(pages, 1):
        found, bad = parse_listing(page, day)
        skipped += bad
        rows.update({r["offer_id"]: r for r in found})
    if not rows:
        sys.exit(f"0 products, {len(skipped)} cards skipped: nothing saved. First: {skipped[:3]}")
    out = pathlib.Path("data") / f"jumia_{day}.jsonl"
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows.values()), encoding="utf-8")
    print(f"{len(rows)} products saved to {out}, {len(skipped)} cards skipped")
    for x in skipped[:5]:
        print("  skipped:", x)


if __name__ == "__main__":
    main()

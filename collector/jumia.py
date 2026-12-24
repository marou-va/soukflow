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
LISTINGS = {J + "pc-portables/": 6, J + "telephone-tablette/": 4, J + "ordinateurs-accessoires-informatique/": 3,
            J + "electronique/": 4, J + "jeux-videos-consoles/": 3, J + "maison-cuisine-jardin/": 4,
            J + "fashion-mode/": 4, J + "beaute-hygiene-sante/": 3, J + "sports-loisirs/": 3, J + "bebe-puericulture/": 3}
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
        day, pages = dt.date.today().isoformat(), []
        urls = [u if n == 1 else f"{u}?page={n}" for u, last in LISTINGS.items() for n in range(1, last + 1)]
        for n, url in enumerate(urls, 1):
            req = urllib.request.Request(url, headers={"User-Agent": agent})
            try:
                with urllib.request.urlopen(req, timeout=25) as r:
                    pages.append(r.read().decode("utf-8", "replace"))
            except urllib.error.HTTPError as e:  # one missing page must not lose the others
                print(f"{url}: HTTP {e.code}")
                pages.append("")
            # Kept locally, so a parsing bug can be fixed without asking Jumia again.
            (raw / f"{day}_{n}.html").write_text(pages[-1], encoding="utf-8")
            time.sleep(DELAY)
    rows, skipped = {}, []
    for n, page in enumerate(pages, 1):
        found, bad = parse_listing(page, day)
        skipped += bad
        rows.update({r["offer_id"]: r for r in found})
        print(f"page {n}: {len(found)} products")
    if not rows:
        sys.exit(f"0 products, {len(skipped)} cards skipped: nothing saved. First: {skipped[:3]}")
    out = pathlib.Path("data") / f"jumia_{day}.jsonl"
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows.values()), encoding="utf-8")
    print(f"{len(rows)} products saved to {out}, {len(skipped)} cards skipped")
    for x in skipped[:5]:
        print("  skipped:", x)


if __name__ == "__main__":
    main()

"""Add a shop from a file it gives you (Excel: "Enregistrer sous", CSV).

Usage: python collector/import_csv.py <shop> <file.csv>        example: kiabi catalogue.csv
Columns: nom, prix, categorie are required; marque, stock, lien, pour, note, avis are optional.
See data/modele_boutique.csv. Every wrong line is listed; nothing is saved if a line is wrong.
"""
import csv
import datetime as dt
import hashlib
import io
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "search"), str(ROOT / "matching")]
from catalog import CATEGORIES  # noqa: E402
from match import normalise  # noqa: E402

NAMES = {"pc portable": "laptop", "telephone": "phone", "tablette": "tablet", "ecouteurs": "headphones", "montre": "watch", "veste": "jacket",
         "pull": "sweater", "pantalon": "pants", "bonnet": "hat", "gants": "gloves", "chaussettes": "socks", "vetement": "fashion",
         "chaussures": "shoes", "sac": "backpack", "lunettes": "sunglasses", "velo": "bike", "trottinette": "scooter", "maison": "home",
         "beaute": "beauty", "bebe": "baby", "jeux": "games", "sport": "sport", "television": "tv", "enceinte": "speaker"}
STOCK = {"oui": True, "en stock": True, "1": True, "non": False, "rupture": False, "0": False, "": None}


def read(text, shop, day):
    """Return (rows, errors)."""
    head = text.lstrip("\ufeff").splitlines()[0] if text.strip() else ""
    table = csv.DictReader(io.StringIO(text.lstrip("\ufeff")), delimiter=";" if head.count(";") >= head.count(",") else ",")
    table.fieldnames = [normalise(c).strip() for c in table.fieldnames or []]
    missing = {"nom", "prix", "categorie"} - set(table.fieldnames)
    if missing:
        return [], [f"colonnes absentes : {', '.join(sorted(missing))}"]
    rows, errors, seen = [], [], set()
    for n, line in enumerate(table, 2):
        v = {k: (x or "").strip() for k, x in line.items() if isinstance(k, str) and not isinstance(x, list)}
        kind = normalise(v["categorie"]).strip()
        kind = NAMES.get(kind, kind)
        price = re.sub(r"(?i)\s|dhs?|mad", "", v["prix"]).replace(",", ".")
        bad = []
        if not v["nom"]:
            bad.append("nom vide")
        if not re.fullmatch(r"\d+(\.\d{1,2})?", price) or float(price) <= 0:
            bad.append(f"prix incorrect « {v['prix']} »")
        if kind not in CATEGORIES:
            bad.append(f"catégorie inconnue « {v['categorie']} »")
        if v.get("stock", "").lower() not in STOCK:
            bad.append(f"stock incorrect « {v['stock']} »")
        if v.get("lien") and not v["lien"].startswith("https://"):
            bad.append("le lien doit commencer par https://")
        if v.get("pour") and not set(v["pour"].lower().split(",")) <= {"homme", "femme", "enfant"}:
            bad.append("pour : homme, femme ou enfant")
        if v.get("note") and not re.fullmatch(r"[0-5]([.,]\d+)?", v["note"]):
            bad.append("note entre 0 et 5")
        if v.get("avis") and not v["avis"].isdigit():
            bad.append("avis : un nombre entier")
        # Same product, same number at each import: the price history stays linked.
        number = hashlib.sha1((v.get("lien") or v["nom"]).encode()).hexdigest()[:12]
        if number in seen:
            bad.append("produit en double")
        seen.add(number)
        if bad:
            errors.append(f"ligne {n} : {' ; '.join(bad)}")
            continue
        specs = {"audience": v.get("pour", "").lower(), "rating": v.get("note", "").replace(",", "."), "reviews": v.get("avis")}
        rows.append({"shop": shop, "offer_id": number, "sku": "", "category": kind, "name": v["nom"], "brand": v.get("marque", ""),
                     "price": price, "currency": "MAD", "in_stock": STOCK[v.get("stock", "").lower()],
                     "specs": {k: x for k, x in specs.items() if x}, "url": v.get("lien", ""), "day": day})
    return rows, errors


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 3 or not re.fullmatch(r"[a-z0-9]+", sys.argv[1]):
        sys.exit(__doc__)
    raw = pathlib.Path(sys.argv[2]).read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:  # Excel's usual "CSV" on Windows
        text = raw.decode("cp1252")
    day = dt.date.today().isoformat()
    rows, errors = read(text, sys.argv[1], day)
    if errors or not rows:
        sys.exit("Rien n'est enregistré.\n" + "\n".join(errors[:20] or ["fichier vide"]))
    out = ROOT / "data" / f"{sys.argv[1]}_{day}.jsonl"
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"{len(rows)} produits enregistrés dans {out.name}. Relance l'application pour les voir.")


if __name__ == "__main__":
    main()
